"""配置加载：优先读取项目根目录的 config.toml，缺项用默认值兜底。"""

from __future__ import annotations

import os
import re
import sys

# Python 3.11+ 用标准库 tomllib，3.9 / 3.10 走 tomli（requirements.txt 按版本声明）。
# about_page.py 也 import 这里的 tomllib，避免两处各写一套兼容逻辑。
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib
from dataclasses import dataclass
from pathlib import Path

# 开发态：src/knowledge_os/config.py -> [0]=包, [1]=src, [2]=项目根
# 打包后（PyInstaller）源码在 _internal 里，parents[2] 会指到 _internal，
# 所以冻结时取 exe 所在目录：config.toml 与 data/ 都跟着 exe 走，做成绿色版。
if getattr(sys, "frozen", False):
    APP_ROOT = Path(sys.executable).resolve().parent
else:
    APP_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = APP_ROOT / "data"


@dataclass(frozen=True)
class Config:
    # 界面状态与搜索缓存的落盘目录（默认程序根目录下的 data/）
    data_dir: Path
    window_title: str
    knowledge_root: Path | None = None
    # 搜索：默认在后台线程跑；关掉就退回同步实现（保留一个版本周期，出问题好回退）
    search_async: bool = True
    # 一次搜索最多扫多少 MB 正文，超了停下并在表头提示「结果可能不完整」
    search_max_scan_mb: int = 128
    # 单个文件超过这个大小就跳过（与改造前的 5MB 行为一致）
    search_max_file_mb: int = 5
    # 一次搜索最多扫多少个文件：大库里单文件 open 成本高，给个硬上限
    search_max_files: int = 20000
    # 缓存容量：文件条数 / 总字节数；0 表示不缓存
    search_cache_files: int = 2000
    search_cache_mb: int = 100
    # 正文落盘缓存：关掉应用后正文还在，下次启动首搜只需 stat 校验
    search_disk_cache: bool = True
    search_disk_cache_mb: int = 64
    # 首帧后在空闲里预建最近用过的格式视图（0 关闭）：视图是首次用才建的，
    # 预热把「第一次点图片 / PDF」的那一下顿挫挪到启动后的空闲期
    ui_warm_views: int = 3


def _to_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (APP_ROOT / path)


def config_path() -> Path:
    """当前项目根目录下的 config.toml。

    `KNOWLEDGE_OS_CONFIG` 指到别处时用那一份：测试不该被开发机上的个性化配置影响
    （比如本机把知识库根目录指到了私有目录，界面测试就会莫名其妙地失败）。
    """
    override = os.environ.get("KNOWLEDGE_OS_CONFIG")
    if override:
        return Path(override)
    return APP_ROOT / "config.toml"


def _as_bool(value, default: bool) -> bool:
    """配置里的开关：手写 toml 可能是 true / "true" / "1"，缺省全按传进来的默认值。"""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _clamp_int(value, default: int, low: int, high: int) -> int:
    """配置里的数字一律夹到安全区间，坏值用默认值兜底。"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


# 解析结果缓存：键是 (配置文件, mtime_ns, size)。
# 同一个进程里 config.toml 会被问很多次（每次存界面状态、打开一个文件都问它），
# 而文件内容几乎不变，重复解析纯属浪费。键带 mtime，手改配置仍即时生效。
_cache_key: tuple | None = None
_cache_value: "Config | None" = None


def clear_cache() -> None:
    """丢掉解析缓存。自己刚写过配置文件、或测试要强制重读时用。"""
    global _cache_key, _cache_value
    _cache_key = None
    _cache_value = None


def _file_stamp(cfg_file: Path) -> tuple:
    """(路径, mtime_ns, size)；文件不存在时后两项为 None。"""
    try:
        stat = cfg_file.stat()
    except OSError:
        return (cfg_file, None, None)
    return (cfg_file, stat.st_mtime_ns, stat.st_size)


def load() -> Config:
    global _cache_key, _cache_value
    cached_stamp = _file_stamp(config_path())
    if _cache_key is not None and _cache_key == cached_stamp and _cache_value is not None:
        return _cache_value

    data_dir = DEFAULT_DATA_DIR
    window_title = "个人知识库"
    knowledge_root: Path | None = None
    search_async = True
    search_max_scan_mb = 128
    search_max_file_mb = 5
    search_max_files = 20000
    search_cache_files = 2000
    search_cache_mb = 100
    search_disk_cache = True
    search_disk_cache_mb = 64
    ui_warm_views = 3

    cfg_file = config_path()
    if cfg_file.exists():
        with cfg_file.open("rb") as fh:
            raw = tomllib.load(fh)
        storage = raw.get("storage", {})
        ui = raw.get("ui", {})
        knowledge = raw.get("knowledge", {})
        if storage.get("data_dir"):
            data_dir = _to_path(storage["data_dir"])
        window_title = ui.get("window_title", window_title)
        if knowledge.get("root"):
            knowledge_root = _to_path(knowledge["root"])
        search = raw.get("search", {})
        search_async = str(search.get("async", "1")).strip().lower() in ("1", "true", "yes", "on")
        search_max_scan_mb = _clamp_int(search.get("max_scan_mb"), 128, 1, 4096)
        search_max_file_mb = _clamp_int(search.get("max_file_mb"), 5, 1, 64)
        search_max_files = _clamp_int(search.get("max_files"), 20000, 1, 200000)
        search_cache_files = _clamp_int(search.get("cache_files"), 2000, 0, 20000)
        search_cache_mb = _clamp_int(search.get("cache_mb"), 100, 0, 2048)
        search_disk_cache = str(search.get("disk_cache", "1")).strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        search_disk_cache_mb = _clamp_int(search.get("disk_cache_mb"), 64, 0, 1024)
        ui_warm_views = _clamp_int(ui.get("warm_views"), 3, 0, 11)

    result = Config(
        data_dir=data_dir,
        window_title=window_title,
        knowledge_root=knowledge_root,
        search_async=search_async,
        search_max_scan_mb=search_max_scan_mb,
        search_max_file_mb=search_max_file_mb,
        search_max_files=search_max_files,
        search_cache_files=search_cache_files,
        search_cache_mb=search_cache_mb,
        search_disk_cache=search_disk_cache,
        search_disk_cache_mb=search_disk_cache_mb,
        ui_warm_views=ui_warm_views,
    )
    _cache_key = cached_stamp
    _cache_value = result
    return result


def save_knowledge_root(path: Path | str) -> None:
    """把知识库根目录写进 config.toml 的 [knowledge] 段，尽量不动其他内容。"""
    target = str(Path(path).expanduser().resolve())
    cfg_file = config_path()
    line = f'root = "{target.replace(chr(92), "/")}"'

    text = cfg_file.read_text(encoding="utf-8") if cfg_file.exists() else ""
    if "[knowledge]" in text:
        if re.search(r"^root\s*=", text, flags=re.MULTILINE):
            text = re.sub(r"^root\s*=.*$", line, text, count=1, flags=re.MULTILINE)
        else:
            text = text.replace("[knowledge]", f"[knowledge]\n{line}", 1)
    else:
        if not text.endswith("\n"):
            text += "\n"
        text += f"\n[knowledge]\n{line}\n"
    cfg_file.write_text(text, encoding="utf-8")
    clear_cache()
