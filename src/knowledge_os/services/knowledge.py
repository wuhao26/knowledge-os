"""知识库服务：直接读写磁盘文件夹，不经过数据库。

约定：
- 只把常见文本后缀当作可编辑文件，其它一律只列出来不打开；
- 跳过 .git / .idea / __pycache__ 这类目录，避免把工程目录搅进来；
- 编码优先 UTF-8，失败再试 GB18030，最后用 UTF-8 容错读取。
"""

from __future__ import annotations

import os
import time
from pathlib import Path

TEXT_EXTS = {
    ".md",
    ".markdown",
    ".mdx",
    ".txt",
    ".rst",
    ".log",
    ".csv",
    # 代码：与 knowledge_os.syntax 的语言表保持一致，tree 与搜索都按文本处理
    ".py",
    ".pyw",
    ".pyi",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".mts",
    ".cts",
    ".ets",
    ".java",
    ".kt",
    ".kts",
    ".swift",
    ".php",
    ".phtml",
    ".rb",
    ".lua",
    ".go",
    ".rs",
    ".c",
    ".h",
    ".m",
    ".cpp",
    ".cc",
    ".cxx",
    ".hpp",
    ".hh",
    ".hxx",
    ".cs",
    ".html",
    ".htm",
    ".vue",
    ".svelte",
    ".css",
    ".scss",
    ".less",
    ".json",
    ".jsonc",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".properties",
    ".env",
    ".xml",
    ".xhtml",
    ".plist",
    ".sql",
    ".sh",
    ".bash",
    ".zsh",
    ".fish",
    ".bat",
    ".cmd",
    ".ps1",
    ".psm1",
    ".psd1",
    ".gradle",
}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".svg", ".ico", ".tif", ".tiff"}

SKIP_DIRS = {
    ".git",
    ".idea",
    ".vscode",
    ".vs",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".obsidian",
    ".trash",
    "build",
    "dist",
    ".pytest_cache",
}

# 系统自动生成、不代表知识库内容的文件：macOS 的资源分支与索引，Windows 的缩略图缓存
SYSTEM_FILES = {
    ".ds_store",
    "thumbs.db",
    "desktop.ini",
    ".localized",
    ".spotlight-v100",
    ".trashes",
    ".fseventsd",
}

MAX_SEARCH_BYTES = 5 * 1024 * 1024
MAX_DEPTH = 8

# 已知二进制：兜底「当文本打开」时先按后缀否掉，避免把可执行文件读成乱码
BINARY_EXTS = {
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".bin",
    ".class",
    ".jar",
    ".o",
    ".a",
    ".lib",
    ".obj",
    ".pdb",
    ".pyc",
    ".pyo",
    ".zip",
    ".7z",
    ".rar",
    ".gz",
    ".bz2",
    ".xz",
    ".tar",
    ".mp3",
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".wav",
    ".flac",
    ".psd",
    ".db",
    ".sqlite",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".ico",
}


def is_text_file(path: Path) -> bool:
    return path.suffix.lower() in TEXT_EXTS


def looks_textual(path: Path, head: int = 4096) -> bool:
    """没登记后缀时的兜底判定：不是已知二进制类型，且头部能按文本读。"""
    if path.suffix.lower() in BINARY_EXTS:
        return False
    try:
        data = path.read_bytes()[:head]
    except OSError:
        return False
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            data.decode("gb18030")
        except UnicodeDecodeError:
            return False
    return True


def is_image_file(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTS


def is_skipped(name: str) -> bool:
    return name in SKIP_DIRS or name.endswith(".pyc")


def is_system_file(name: str) -> bool:
    """macOS / Windows 自己写的缓存文件，不属于知识库内容。"""
    lowered = name.casefold()
    return lowered in SYSTEM_FILES or lowered.startswith("._")


def list_entries(directory: Path) -> list[dict]:
    """列一层：文件夹在前、文件在后，各自按名字排序。

    用一次 `os.scandir` 而不是 `iterdir()` + 逐个 `is_dir()/is_file()`：Windows 的目录枚举
    本来就把每个子项的 mtime 与 size 带回来了，`DirEntry.is_dir()/stat()` 读的就是这份缓存，
    不再逐个开文件（杀毒扫描下每次约 1.6ms）。顺带把 `mtime_ns` / `size` 存进条目，搜索
    校验正文缓存时直接用，整条路径上一篇文本从 4 次元数据调用降到 0 次。
    """
    entries: list[dict] = []
    try:
        with os.scandir(directory) as it:
            children = list(it)
    except OSError:
        return entries
    for child in children:
        name = child.name
        if is_skipped(name) or is_system_file(name):
            continue
        try:
            is_dir = child.is_dir()
            info = None if is_dir else child.stat()
        except OSError:
            # 取不到元数据的条目照样列出：以前会被 is_dir()/is_file() 静默判成「两者皆非」
            # 而从树里消失，现在留给搜索侧按 size=None 跳过，文件不会凭空不见。
            is_dir, info = False, None
        path = Path(child.path)
        is_file = not is_dir
        entries.append(
            {
                "path": path,
                "name": name,
                "is_dir": is_dir,
                "is_text": is_file and is_text_file(path),
                "is_image": is_file and is_image_file(path),
                "mtime_ns": int(info.st_mtime_ns) if info is not None else None,
                "size": int(info.st_size) if info is not None else None,
            }
        )
    entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
    return entries


def detect_newline(text: str) -> str:
    """原文用过 CRLF 就认为它是 CRLF 文件，否则按 LF。"""
    return "\r\n" if "\r\n" in text else "\n"


def read_text_info(path: Path) -> tuple[str, str]:
    """读文本，同时带出原文件的换行风格，保存时按原样写回。

    编辑器内部统一用 LF：QTextEdit 会把 CRLF 归一，不统一的话刚打开就被判脏。
    换行风格单独记着，写回时还原，避免只改一行却整篇 diff。
    """
    data = path.read_bytes()
    text: str | None = None
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = data.decode("utf-8", errors="replace")
    newline = detect_newline(text)
    return text.replace("\r\n", "\n").replace("\r", "\n"), newline


def read_text(path: Path) -> str:
    return read_text_info(path)[0]


def _replace_with_retry(tmp: Path, path: Path) -> None:
    """Windows 上杀毒/索引可能短暂占用目标文件，replace 拒绝访问时退避重试。"""
    for attempt in range(5):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05 * (attempt + 1))


def directory_signature(directory: Path) -> tuple:
    """目录内容快照：只看条目名、是否目录与文件大小。

    macOS 展开目录会写 `.DS_Store`、改目录 mtime，这些都不改变快照，
    可用于丢弃无意义的目录变化事件，避免整棵文件树反复重建。
    """
    items: list[tuple] = []
    for entry in list_entries(directory):
        size = 0
        if not entry["is_dir"]:
            try:
                size = entry["path"].stat().st_size
            except OSError:
                size = -1
        items.append((entry["name"], bool(entry["is_dir"]), size))
    return tuple(items)


def write_text(path: Path, text: str, newline: str = "\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    # Path.write_text 的 newline 参数从 Python 3.10 才有；用 open() 兼容 3.9。
    with tmp.open("w", encoding="utf-8", newline=newline) as fh:
        fh.write(text)
    _replace_with_retry(tmp, path)


def unique_path(parent: Path, stem: str, suffix: str = ".md") -> Path:
    candidate = parent / f"{stem}{suffix}"
    index = 2
    while candidate.exists():
        candidate = parent / f"{stem} {index}{suffix}"
        index += 1
    return candidate


def new_note(parent: Path, title: str) -> Path:
    title = (title or "").strip() or "未命名笔记"
    suffix = Path(title).suffix.lower()
    stem = Path(title).stem if suffix in TEXT_EXTS else title
    if suffix not in TEXT_EXTS:
        suffix = ".md"
    path = unique_path(parent, stem, suffix)
    write_text(path, f"# {stem}\n\n")
    return path


def new_folder(parent: Path, name: str) -> Path:
    path = unique_path(parent, (name or "").strip() or "新建文件夹", "")
    path.mkdir(parents=True, exist_ok=True)
    return path


def relative(root: Path, path: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path)


class SearchCancelled(Exception):
    """搜索被上层取消：只在线程里控制退出，不向界面抛出。"""


def search(
    root: Path,
    keyword: str,
    limit: int = 60,
    *,
    cancel=None,
    budget: "dict | None" = None,
    cache=None,
    max_file_bytes: "int | None" = None,
    on_progress=None,
) -> "list[dict]":
    """按文件名和正文逐行匹配，返回带命中的片段。

    三个可选参数都是给后台搜索用的，不传时行为与同步版完全一致：

    - `cancel`：无参可调用对象，每扫一个条目问一次，为真就抛 `SearchCancelled`；
    - `budget`：传入的字典会被实时更新 `files` / `bytes` / `truncated`，
      `limit_bytes` / `limit_files` 由调用方预先写入，用来给一次搜索设扫描上限；
    - `cache`：`SearchCache`，省掉重复读盘，键校验靠 mtime+size；
    - `on_progress`：每扫过 200 个文件回调一次，参数是已扫描文件数。
    """
    keyword = (keyword or "").strip()
    if not keyword or not root.exists():
        return []
    needle = keyword.lower()
    max_bytes = MAX_SEARCH_BYTES if max_file_bytes is None else int(max_file_bytes)
    limit_bytes = None if budget is None else budget.get("limit_bytes")
    limit_files = None if budget is None else budget.get("limit_files")
    # 文件名命中不读盘，单独攒；其余命中仍按 limit 截断，扫盘量与原来一致。
    name_hits: "list[dict]" = []
    hits: "list[dict]" = []
    files = 0
    spent = 0
    truncated = False

    def release() -> None:
        if budget is not None:
            budget["files"] = files
            budget["bytes"] = spent
            budget["truncated"] = truncated

    def check_cancel() -> None:
        if cancel is not None and cancel():
            raise SearchCancelled()

    def walk(directory: Path, depth: int) -> None:
        nonlocal files, spent, truncated
        if depth > MAX_DEPTH or len(hits) >= limit:
            return
        for entry in list_entries(directory):
            if len(hits) >= limit:
                return
            if cancel is not None:
                check_cancel()
            if limit_bytes is not None and spent >= limit_bytes:
                truncated = True
                return
            if limit_files is not None and files >= limit_files:
                truncated = True
                return

            path: Path = entry["path"]
            if entry["is_dir"]:
                walk(path, depth + 1)
                continue

            files += 1
            if on_progress is not None and files % 200 == 0:
                release()
                on_progress(files)
            if needle in entry["name"].lower():
                if len(name_hits) < limit:
                    name_hits.append(
                        {
                            "path": path,
                            "rel": relative(root, path),
                            "line": 0,
                            "snippet": "文件名命中",
                        }
                    )
                continue
            if not entry["is_text"]:
                continue
            size = entry["size"]
            if size is None:
                continue
            if size > max_bytes:
                continue
            spent += size
            if cache is not None:
                text = cache.text_for(path, meta=(entry["mtime_ns"], size))
                if text is None:
                    continue
            else:
                try:
                    text = read_text(path)
                except OSError:
                    continue
            for number, line in enumerate(text.splitlines(), start=1):
                if needle in line.lower():
                    hits.append(
                        {
                            "path": path,
                            "rel": relative(root, path),
                            "line": number,
                            "snippet": line.strip()[:120],
                        }
                    )
                    break

    try:
        walk(root, 0)
    finally:
        release()
    # 文件名命中排在最前（不读盘、最可能是想找的那篇），其余保持遍历顺序。
    return (name_hits + hits)[:limit]
