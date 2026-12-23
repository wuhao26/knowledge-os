"""搜索不再逐篇 stat：目录枚举顺带 mtime/size，结果与失效语义都不能变。

对应需求 170「搜索枚举带元数据」，把方案里的 T2 / T3 / T4 落成断言，另外加一条
「一次搜索里对正文文件零 stat」的红线（那正是 5 秒的来源）。
"""

from __future__ import annotations

import pathlib
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import mkdtemp  # noqa: E402

from knowledge_os.services import knowledge  # noqa: E402
from knowledge_os.services.search_index import SearchCache  # noqa: E402

KB = Path(mkdtemp(prefix="knowledge_os-170-"))
SUB = KB / "子目录"
SUB.mkdir()
for i in range(4):
    (SUB / f"甲{i}.md").write_text(f"# 甲 {i}\n\n正文里有 关键词甲 和 乙 {i}\n", encoding="utf-8")
(SUB / "乙单独.md").write_text("# 只有乙\n\n这里有一个 关键词乙\n", encoding="utf-8")
(SUB / "图.png").write_bytes(
    bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
        "1f15c4890000000a49444154789c6300010000050001 0d0a2db4".replace(" ", "")
    )
)


class NoMetaCache(SearchCache):
    """模拟改造前：不管调用方给不给 meta，都自己 stat 一遍。"""

    def text_for(self, path, read=None, meta=None):
        return super().text_for(path, read)


def hits_of(cache) -> list[dict]:
    found = knowledge.search(KB, "关键词甲", limit=40, cache=cache)
    return [
        {"path": str(h["path"]), "rel": h["rel"], "line": h["line"], "snippet": h["snippet"]}
        for h in found
    ]


def md_search(keyword: str, cache) -> list[str]:
    return [h["rel"] for h in knowledge.search(KB, keyword, limit=40, cache=cache)]


def main() -> None:
    # T2：结果与改造前逐条相同（正文命中、文件名命中各来一次）
    new = hits_of(SearchCache())
    old = hits_of(NoMetaCache())
    assert new == old, f"结果不一致:\n新 {new}\n旧 {old}"
    assert len(new) == 4, f"关键词甲 应该 4 条，实际 {len(new)}"

    for keyword in ("甲1", "乙单独"):
        a = md_search(keyword, SearchCache())
        b = md_search(keyword, NoMetaCache())
        assert a == b, f"「{keyword}」结果不一致: 新 {a} 旧 {b}"

    # T3：外部改动仍然能感知——同一个缓存实例，改内容 / 删文件 / 加文件
    cache = SearchCache()
    assert md_search("关键词乙", cache) == ["子目录/乙单独.md"]
    target = SUB / "乙单独.md"
    target.write_text("# 只有丙\n\n这里换成了 关键词丙\n", encoding="utf-8")
    assert "子目录/乙单独.md" not in md_search("关键词乙", cache), (
        "改了内容还命中旧词：meta 校验没起到作用"
    )
    assert md_search("关键词丙", cache) == ["子目录/乙单独.md"], "改后的内容读不到"
    target.unlink()
    assert md_search("关键词丙", cache) == [], "删掉的文件还在命中"
    fresh = SUB / "新增.md"
    fresh.write_text("# 新增\n\n关键词新的\n", encoding="utf-8")
    assert md_search("关键词新的", cache) == ["子目录/新增.md"], "新增文件搜不到"

    # T4：目录形态（排序、三类识别）与改造前一致
    entries = knowledge.list_entries(SUB)
    names = [e["name"] for e in entries]
    dirs_first = [e["is_dir"] for e in entries]
    assert dirs_first == sorted(dirs_first, reverse=True), f"文件夹没有排在最前: {names}"
    files = [e for e in entries if not e["is_dir"]]
    assert [e["name"] for e in files] == sorted((e["name"] for e in files), key=str.lower), (
        "文件没有按名字排序"
    )
    by_name = {e["name"]: e for e in entries}
    assert by_name["甲0.md"]["is_text"] and not by_name["甲0.md"]["is_image"]
    assert by_name["图.png"]["is_image"] and not by_name["图.png"]["is_text"]
    for entry in files:
        assert entry["size"] is not None and entry["size"] >= 0, f"{entry['name']} 没带上 size"
        assert entry["mtime_ns"] and entry["mtime_ns"] > 0, f"{entry['name']} 没带上 mtime_ns"
    for entry in entries:
        if entry["is_dir"]:
            assert entry["size"] is None and entry["mtime_ns"] is None, "文件夹不该带 size"

    # 红线：缓存全命中时，一次搜索对正文文件零 stat
    warm = SearchCache()
    md_search("不存在的词", warm)  # 先把缓存灌满
    counted = {"n": 0}
    real_stat = pathlib.Path.stat

    def counting_stat(self, *args, **kwargs):
        if self.suffix.lower() == ".md":
            counted["n"] += 1
        return real_stat(self, *args, **kwargs)

    pathlib.Path.stat = counting_stat
    try:
        md_search("不存在的词", warm)
    finally:
        pathlib.Path.stat = real_stat
    assert counted["n"] == 0, f"缓存命中时还对 {counted['n']} 篇做了 stat"

    shutil.rmtree(KB, ignore_errors=True)
    print("search_walk_meta_test: T2/T3/T4 全过，缓存命中时对正文零 stat")


if __name__ == "__main__":
    main()
