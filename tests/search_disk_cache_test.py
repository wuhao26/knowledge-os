"""搜索正文的落盘缓存：二次启动首搜不重开文件，改过的文件绝不返回旧正文。

覆盖：二次启动复用落盘缓存、改过的文件不返回旧正文、容量与条目上限、
缓存损坏时自愈（D1–D7）。
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import mkdtemp  # noqa: E402

from knowledge_os.services import knowledge  # noqa: E402
from knowledge_os.services.search_disk_cache import DiskTextCache  # noqa: E402
from knowledge_os.services.search_index import SearchCache  # noqa: E402


def corpus(root: Path, count: int = 30, keyword: str = "配置") -> None:
    root.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        (root / f"note-{index:03d}.md").write_text(
            f"# 笔记 {index}\n\n这里提到{keyword}以及别的词。\n", encoding="utf-8"
        )


def new_cache(path: Path, max_bytes: int = 8 * 1024 * 1024) -> "tuple[SearchCache, DiskTextCache]":
    disk = DiskTextCache(path, max_bytes=max_bytes)
    return SearchCache(disk=disk), disk


def search(root: Path, cache: SearchCache, keyword: str = "配置") -> list:
    return knowledge.search(root, keyword, limit=40, cache=cache)


# ---------------------------------------------------------------- D1 / D2
def test_cold_then_warm(tmp: Path) -> None:
    root = tmp / "d12"
    corpus(root)
    cache_file = tmp / "cache-d12.json"

    plain = knowledge.search(root, "配置", limit=40)
    cache, disk = new_cache(cache_file)
    cold = search(root, cache)
    assert cold == plain, "启用落盘缓存后冷启动结果不一致"
    assert cold, "没搜到结果"
    disk.flush()
    assert cache_file.exists(), "缓存文件没写出来"

    # 新进程视角：新实例、只有落盘缓存
    warm_cache, warm_disk = new_cache(cache_file)
    warm = search(root, warm_cache)
    stats = warm_cache.stats()
    assert warm == plain, "二次启动结果不一致"
    assert stats["disk_reads"] == 0, f"二次启动仍读了源文件：{stats}"
    assert stats["disk"]["hits"] >= len(plain), f"落盘没命中：{stats['disk']}"
    print("D1/D2 冷启动与二次启动: ok")


# ---------------------------------------------------------------- D3 / D4
def test_changed_file_not_stale(tmp: Path) -> None:
    root = tmp / "d34"
    corpus(root, count=5)
    cache_file = tmp / "cache-d34.json"
    cache, disk = new_cache(cache_file)
    first = search(root, cache)
    assert first
    disk.flush()

    target = root / "note-000.md"
    target.write_text("# 笔记 0\n\n改写过了，这里没有那个词，只有新词紫藤。\n", encoding="utf-8")

    cache2, _disk2 = new_cache(cache_file)
    hits = search(root, cache2)
    rels = {hit["rel"] for hit in hits}
    assert "note-000.md" not in rels, "改过的文件仍返回旧正文"
    assert cache2.stats()["disk_reads"] >= 1, "改过的文件应该重读"
    assert knowledge.search(root, "紫藤", limit=10, cache=cache2), "新内容搜不到"

    # D4：mtime 变了、内容与大小都没变，也算未命中
    entry = disk._entries[str(target)]  # noqa: SLF001 - 验收用
    stale = DiskTextCache(cache_file)
    assert stale.get(target, entry[0] - 1, entry[1]) is None, "mtime 不符仍命中"
    assert stale.get(target, entry[0], entry[1]) is not None, "mtime 与 size 相符应命中"
    print("D3/D4 改文件即失效: ok")


# ---------------------------------------------------------------- D5
def test_capacity(tmp: Path) -> None:
    path = tmp / "cap.json"
    disk = DiskTextCache(path, max_bytes=1000)
    for index in range(10):
        disk.put(Path(f"/n/{index}.md"), 1, 1, "x" * 200)
    stats = disk.stats()
    assert stats["bytes"] <= 1000, f"超容量：{stats}"
    assert stats["entries"] <= 5, f"没淘汰：{stats}"
    disk.flush()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved["entries"]) == stats["entries"]
    print("D5 容量上限: ok")


# ---------------------------------------------------------------- D6 / D7
def test_broken_and_disabled(tmp: Path) -> None:
    path = tmp / "broken.json"
    path.write_text("{不是 json", encoding="utf-8")
    disk = DiskTextCache(path, max_bytes=1024 * 1024)
    assert disk.get(Path("/n/a.md"), 1, 1) is None
    disk.put(Path("/n/a.md"), 1, 1, "正文")
    disk.flush()
    rebuilt = json.loads(path.read_text(encoding="utf-8"))
    assert rebuilt["version"] == 1 and str(Path("/n/a.md")) in rebuilt["entries"], "坏文件没被重建"

    off_path = tmp / "off.json"
    off = DiskTextCache(off_path, max_bytes=0)
    off.put(Path("/n/b.md"), 1, 1, "正文")
    off.flush()
    assert not off_path.exists(), "关掉时不该创建文件"
    assert off.get(Path("/n/b.md"), 1, 1) is None
    print("D6/D7 坏文件与关闭开关: ok")


def main() -> int:
    base = Path(mkdtemp(prefix="knowledge_os-disk-cache-"))
    cases = [
        test_cold_then_warm,
        test_changed_file_not_stale,
        test_capacity,
        test_broken_and_disabled,
    ]
    failed = 0
    try:
        for case in cases:
            try:
                case(base)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print(f"  FAIL  {case.__name__}: {exc}")
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print(f"落盘缓存测试：{len(cases) - failed}/{len(cases)} 通过")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
