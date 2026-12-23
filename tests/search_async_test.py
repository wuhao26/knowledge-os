"""搜索异步化与缓存的行为测试。

覆盖：前后台结果功能等价、过期结果按代号丢弃、缓存命中与失效、
容量上限、扫描预算、编码容错。

跑法：`python tests/search_async_test.py`（`run_all.py` 会自动带上）。
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from _support import mkdtemp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# 不要让开发机上的 config.toml 影响这里：测试全走默认值
os.environ.setdefault(
    "KNOWLEDGE_OS_CONFIG", str(Path(tempfile.gettempdir()) / "knowledge_os-search-test.toml")
)

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from knowledge_os.services import knowledge  # noqa: E402
from knowledge_os.services.search_index import SearchCache  # noqa: E402
from knowledge_os.ui_qt.knowledge.search_view import SearchResults  # noqa: E402
from knowledge_os.ui_qt.knowledge.search_worker import SearchTask, WorkerSignals  # noqa: E402

APP = QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- 工具
def pump(seconds: float = 0.2) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        APP.processEvents()
        time.sleep(0.001)


def wait_until(cond, timeout: float = 15.0) -> bool:
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    return bool(cond())


def corpus(root: Path, count: int = 600) -> None:
    """造一批笔记：每篇都有「配置」，另有一篇独有词用于定向断言。"""
    (root / "子目录").mkdir(parents=True, exist_ok=True)
    for i in range(count):
        folder = root / "子目录" if i % 2 else root
        (folder / f"笔记{i}.md").write_text(
            f"# 笔记 {i}\n\n这里提到配置与服务层。\n", encoding="utf-8"
        )
    (root / "唯一.md").write_text("只有这里有 独角兽 这个词。\n", encoding="utf-8")


class FakePage(QWidget):
    """只给 SearchResults 用的最小宿主：一个缓存 + 一个打开回调。"""

    def __init__(self, cache=None):
        super().__init__()
        self.search_cache = cache
        self.opened = []

    def open_search(self, path, keyword="", line=0, sheet=0):
        self.opened.append((path, keyword, line, sheet))


def new_view(cache=None) -> SearchResults:
    view = SearchResults(FakePage(cache))
    return view


def card_count(view: SearchResults) -> int:
    return view.result_box.count() - 1  # 末尾有一个 stretch


# ---------------------------------------------------------------- 用例
def test_sync_equals_cache(tmp: Path) -> None:
    """A1：同步、带缓存两次，结果逐条一致。"""
    root = tmp / "a1"
    root.mkdir()
    corpus(root, 200)
    sync = knowledge.search(root, "配置", limit=40)
    cache = SearchCache()
    first = knowledge.search(root, "配置", limit=40, cache=cache)
    second = knowledge.search(root, "配置", limit=40, cache=cache)
    assert sync == first, "带缓存首搜与同步结果不一致"
    assert sync == second, "缓存命中后结果不一致"
    assert cache.stats()["memo_hits"] > 0, "第二次没有命中 memo"


def test_filename_hits(tmp: Path) -> None:
    """A2：文件名命中 line=0，且不进正文片段。"""
    root = tmp / "a2"
    root.mkdir()
    (root / "配置说明.md").write_text("正文没有关键词。\n", encoding="utf-8")
    hits = knowledge.search(root, "配置", limit=40)
    by_name = [h for h in hits if h["snippet"] == "文件名命中"]
    assert by_name and by_name[0]["line"] == 0, "文件名命中不对"


def test_filename_hits_rank_first(tmp: Path) -> None:
    """A8：文件名命中排最前，即使它在遍历顺序里排在正文命中之后。"""
    root = tmp / "a8"
    root.mkdir()
    # 遍历按名字排序：a_ 在前、z_ 在后；正文命中先被扫到
    (root / "a_正文.md").write_text("这里有关键词，但文件名不含。\n", encoding="utf-8")
    (root / "z_关键词笔记.md").write_text("正文没有命中的词。\n", encoding="utf-8")
    hits = knowledge.search(root, "关键词", limit=40)
    assert hits, "没搜到结果"
    assert hits[0]["snippet"] == "文件名命中", f"首条不是文件名命中：{hits[0]}"
    assert hits[0]["rel"].endswith("z_关键词笔记.md")
    body = [h for h in hits if h.get("snippet") != "文件名命中"]
    assert body, "正文命中丢了"
    # limit 限的是总条数：文件名命中与正文命中一起算
    assert len(knowledge.search(root, "关键词", limit=1)) == 1


def test_async_render_matches_and_responsive(tmp: Path) -> None:
    """B1 / A6：后台搜索期间主线程不被卡住，结果条数与同步一致。"""
    root = tmp / "b1"
    root.mkdir()
    corpus(root, 800)
    expected = len(knowledge.search(root, "配置", limit=40))

    view = new_view(SearchCache())
    _patch_root(root)
    stamps = []
    from PySide6.QtCore import QTimer

    timer = QTimer()
    timer.setInterval(16)
    timer.timeout.connect(lambda: stamps.append(time.perf_counter()))
    timer.start()

    view.search("配置")
    assert wait_until(lambda: "共" in view.head.text() or "没有匹配" in view.head.text())
    timer.stop()

    assert card_count(view) == expected, f"卡片 {card_count(view)} != 同步 {expected}"
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    worst = max(gaps) if gaps else 0.0
    # 这条量的是「主线程有没有被同步扫盘卡住」，同步扫 800 篇要数秒，
    # 所以真正的回归是秒级停顿。并行跑时主线程还要跟别的 Qt 进程抢核，
    # 16ms 的定时器抖动会放大到几百毫秒——预算按并行度放宽，串行仍是 200ms。
    jobs = int(os.environ.get("KNOWLEDGE_OS_TEST_JOBS", "1") or 1)
    budget = 0.2 * max(1, jobs)
    assert worst < budget, (
        f"主线程最长停顿 {worst * 1000:.0f}ms，超过预算 {budget * 1000:.0f}ms（并行度 {jobs}）"
    )


def test_cache_hit_is_fast(tmp: Path) -> None:
    """C1 / C3：同词二次搜索走结果缓存，既不扫盘也不再读文件。"""
    root = tmp / "c1"
    root.mkdir()
    corpus(root, 300)
    cache = SearchCache()
    _patch_root(root)

    view = new_view(cache)
    view.search("配置")
    assert wait_until(lambda: "共" in view.head.text())
    reads = cache.stats()["disk_reads"]

    lookup_started = time.perf_counter()
    cached = cache.get(root, "配置")
    lookup = time.perf_counter() - lookup_started
    assert cached is not None and lookup < 0.01, f"结果缓存查询 {lookup * 1000:.1f}ms"

    started = time.perf_counter()
    view.search("配置")
    elapsed = time.perf_counter() - started
    assert "共" in view.head.text(), "缓存命中后没有直接渲染"
    assert cache.stats()["disk_reads"] == reads, "缓存命中后又读盘了"
    # 真正的保证是上面「没有读盘」；渲染 40 张卡片在 offscreen Qt + 并行跑时会被拖慢，
    # 这里只留一个很松的上限当死循环探测器，不作性能门槛
    assert elapsed < 2.0, f"缓存命中渲染用了 {elapsed * 1000:.0f}ms"


def test_stale_result_dropped(tmp: Path) -> None:
    """B3 / B4：连发两个关键词只认最后一个；clear 后迟到结果不渲染。"""
    root = tmp / "b3"
    root.mkdir()
    corpus(root, 400)
    _patch_root(root)
    view = new_view(SearchCache())

    view.search("配置")
    view.search("独角兽")
    assert wait_until(lambda: "条结果" in view.head.text())
    pump(0.3)
    assert "独角兽" in view.head.text(), "最后一个关键词的结果被前一个覆盖了"
    assert card_count(view) == 1, "只应剩下独角兽那一条"

    view.search("配置")
    view.clear()
    pump(0.5)
    assert view.head.text() == "" and card_count(view) == 0, "clear 后仍渲染了迟到结果"


def test_modified_file_visible(tmp: Path) -> None:
    """C2：改文件后（watcher 失效 + mtime 变化）再搜能拿到新内容。"""
    root = tmp / "c2"
    root.mkdir()
    note = root / "笔记.md"
    note.write_text("还没有那个词。\n", encoding="utf-8")
    cache = SearchCache()
    assert knowledge.search(root, "新词", cache=cache) == []

    time.sleep(0.01)
    note.write_text("现在有 新词 了。\n", encoding="utf-8")
    cache.invalidate(path=note)  # watcher 的 fileChanged 会走到这里
    hits = knowledge.search(root, "新词", cache=cache)
    assert hits and hits[0]["rel"] == "笔记.md", "改完文件仍搜不到新内容"


def test_roots_do_not_mix(tmp: Path) -> None:
    """C5：两个根目录的结果互不串味。"""
    a, b = tmp / "c5a", tmp / "c5b"
    a.mkdir()
    b.mkdir()
    (a / "甲.md").write_text("甲库独有词 苹果\n", encoding="utf-8")
    (b / "乙.md").write_text("乙库独有词 香蕉\n", encoding="utf-8")
    cache = SearchCache()
    assert [h["rel"] for h in knowledge.search(a, "香蕉", cache=cache)] == []
    assert [h["rel"] for h in knowledge.search(b, "香蕉", cache=cache)] == ["乙.md"]
    cache.put(a, "香蕉", [{"fake": True}])
    assert cache.get(b, "香蕉") is None, "结果缓存键没有带根目录"


def test_capacity_caps(tmp: Path) -> None:
    """C6：缓存不超上限。"""
    root = tmp / "c6"
    root.mkdir()
    corpus(root, 60)
    cache = SearchCache(max_files=10, max_bytes=64 * 1024, max_results=5)
    for i in range(40):
        knowledge.search(root, f"配置{i}", cache=cache)
        cache.put(root, f"配置{i}", [])
    stats = cache.stats()
    assert stats["texts"] <= 10, f"正文 memo 超上限：{stats['texts']}"
    assert stats["text_bytes"] <= 64 * 1024, "字节数超上限"
    assert stats["results"] <= 5, f"结果缓存超上限：{stats['results']}"


def test_scan_budget_truncates(tmp: Path) -> None:
    """E2：预算用完即停，并置 truncated。"""
    root = tmp / "e2"
    root.mkdir()
    corpus(root, 200)
    budget = {"limit_bytes": 1024}
    knowledge.search(root, "独角兽", budget=budget)
    assert budget["truncated"] is True, "预算用尽没有标记 truncated"
    assert budget["bytes"] >= 1024


def test_file_count_budget(tmp: Path) -> None:
    """E2 补充：文件数上限也能截断（大库里单文件 open 才是瓶颈）。"""
    root = tmp / "e2b"
    root.mkdir()
    corpus(root, 300)
    budget = {"limit_files": 50}
    knowledge.search(root, "独角兽", budget=budget)
    assert budget["truncated"] is True, "文件数用尽没有标记 truncated"
    assert budget["files"] <= 50, f"扫了 {budget['files']} 个文件，超上限"


def test_big_file_skipped(tmp: Path) -> None:
    """E3：超过 max_file_bytes 的文件跳过；放宽后能搜到。"""
    root = tmp / "e3"
    root.mkdir()
    big = root / "大文件.md"
    big.write_text("开头\n" + ("填充行\n" * 600000) + "目标词 在这里\n", encoding="utf-8")
    assert big.stat().st_size > knowledge.MAX_SEARCH_BYTES
    assert knowledge.search(root, "目标词") == [], "超大文件没有被跳过"
    assert knowledge.search(root, "目标词", max_file_bytes=8 * 1024 * 1024), "放宽上限后仍搜不到"


def test_encodings(tmp: Path) -> None:
    """D2：GB18030 与 UTF-8 BOM 都能搜到。"""
    root = tmp / "d2"
    root.mkdir()
    (root / "gb.md").write_bytes("这是 GB18030 编码的 汉字词\n".encode("gb18030"))
    (root / "bom.md").write_bytes(b"\xef\xbb\xbf" + "BOM 文件里的 汉字词\n".encode("utf-8"))
    hits = knowledge.search(root, "汉字词", cache=SearchCache())
    assert len(hits) == 2, f"编码容错失败，命中 {len(hits)} 条"


def test_cancel_and_progress(tmp: Path) -> None:
    """取消能立刻退出；进度回调按 200 个文件报一次。"""
    root = tmp / "cancel"
    root.mkdir()
    corpus(root, 500)
    seen = []
    try:
        knowledge.search(root, "独角兽", cancel=lambda: True, on_progress=lambda n: seen.append(n))
    except knowledge.SearchCancelled:
        pass
    else:
        raise AssertionError("取消没有生效")

    seen.clear()
    knowledge.search(root, "独角兽", on_progress=lambda n: seen.append(n))
    assert seen and all(n % 200 == 0 for n in seen), f"进度回调不对：{seen}"


def test_worker_emits_truncated(tmp: Path) -> None:
    """B2 / E2：任务层能把 truncated 传到信号上。"""
    root = tmp / "worker"
    root.mkdir()
    corpus(root, 400)
    got = {}
    signals = WorkerSignals()
    signals.done.connect(lambda gen, hits, ms, trunc: got.update(hits=hits, trunc=trunc, ms=ms))
    task = SearchTask(1, root, "独角兽", signals, max_scan_bytes=1024)
    task.run()  # 直接在测试线程里跑，省掉线程调度
    pump(0.2)
    assert got.get("trunc") is True, f"没有透传 truncated：{got}"
    assert isinstance(got.get("ms"), int)


def _patch_root(root: Path) -> None:
    """把 config.load() 的知识库根目录临时指到 root（不动磁盘上的配置）。"""
    _ROOT["value"] = root


_ROOT = {"value": None}


def _install_root_patch() -> None:
    from dataclasses import replace

    from knowledge_os import config as cfg

    original = cfg.load

    def patched():
        base = original()
        if _ROOT["value"] is None:
            return base
        return replace(base, knowledge_root=_ROOT["value"])

    cfg.load = patched


_install_root_patch()


def main() -> int:
    tmp = Path(mkdtemp(prefix="knowledge_os_search_test_"))
    cases = [
        test_sync_equals_cache,
        test_filename_hits,
        test_filename_hits_rank_first,
        test_async_render_matches_and_responsive,
        test_cache_hit_is_fast,
        test_stale_result_dropped,
        test_modified_file_visible,
        test_roots_do_not_mix,
        test_capacity_caps,
        test_scan_budget_truncates,
        test_file_count_budget,
        test_big_file_skipped,
        test_encodings,
        test_cancel_and_progress,
        test_worker_emits_truncated,
    ]
    failed = 0
    try:
        for case in cases:
            try:
                case(tmp)
                print(f"  ok    {case.__name__}")
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print(f"  FAIL  {case.__name__}: {exc}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"搜索异步测试：{len(cases) - failed}/{len(cases)} 通过")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
