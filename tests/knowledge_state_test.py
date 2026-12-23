"""知识库界面状态与 Markdown 大纲服务测试。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import mkdtemp  # noqa: E402

from knowledge_os.services.knowledge_state import MAX_RECENT, KnowledgeState  # noqa: E402
from knowledge_os.viewers.markdown_outline import headings  # noqa: E402


def main() -> None:
    root = Path(mkdtemp(prefix="knowledge_os-state-"))
    kb = root / "kb"
    kb.mkdir()
    for name in ("a.md", "b.md", "c.md"):
        (kb / name).write_text(f"# {name}\n", encoding="utf-8")
    folder = kb / "资料"
    folder.mkdir()
    nested = folder / "d.md"
    nested.write_text("# d\n", encoding="utf-8")
    store = root / "data" / "knowledge_ui.json"

    state = KnowledgeState(store, kb)
    state.touch_recent(kb / "a.md")
    state.touch_recent(kb / "b.md")
    state.touch_recent(kb / "a.md")
    assert [path.name for path in state.recent_paths()] == ["a.md", "b.md"]
    assert state.toggle_favorite(nested) is True
    assert state.is_favorite(nested)
    assert [path.name for path in state.favorite_paths()] == ["d.md"]
    state.save_position(kb / "a.md", cursor=42, scroll=9)
    assert state.position(kb / "a.md") == {"cursor": 42, "scroll": 9}
    assert state.flush()

    reloaded = KnowledgeState(store, kb)
    assert [path.name for path in reloaded.recent_paths()] == ["a.md", "b.md"]
    assert [path.name for path in reloaded.favorite_paths()] == ["d.md"]
    assert reloaded.position(kb / "a.md")["cursor"] == 42

    # 最近记录有上限，重复打开会置顶
    for index in range(MAX_RECENT + 3):
        path = kb / f"n{index}.md"
        path.write_text("# n\n", encoding="utf-8")
        reloaded.touch_recent(path)
    assert len(reloaded.recent_paths()) == MAX_RECENT
    assert reloaded.recent_paths()[0].name == f"n{MAX_RECENT + 2}.md"

    # 文件 / 文件夹改名后，收藏、最近和位置一起迁移
    new_folder = kb / "资料2"
    folder.rename(new_folder)
    reloaded.move_path(folder, new_folder)
    assert [path.name for path in reloaded.favorite_paths()] == ["d.md"]
    assert reloaded.position(kb / "a.md")["cursor"] == 42

    # 失效路径清理
    (kb / "b.md").unlink()
    recent = reloaded.recent_paths()
    assert len(recent) == MAX_RECENT
    assert recent[0].name == f"n{MAX_RECENT + 2}.md"
    assert recent[-1].name == "n3.md"
    (new_folder / "d.md").unlink()
    assert reloaded.favorite_paths() == []
    reloaded.flush()

    payload = json.loads(store.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert str(kb.resolve()) in payload["roots"]

    # 分栏宽度：没记过返回 None，记过就落盘并能读回来
    assert reloaded.side_width() is None
    reloaded.save_side_width(328)
    assert reloaded.side_width() == 328
    assert KnowledgeState(store, kb).side_width() == 328
    reloaded.save_side_width(0)
    assert reloaded.side_width() == 328

    # Markdown 预览已改为不跨文件记忆，状态里不再有预览开关
    assert not hasattr(reloaded, "preview_on")
    assert not hasattr(reloaded, "save_preview_on")

    # Markdown 标题解析：跳过代码块，保留层级和行号
    text = "# 标题\n\n```python\n# 不是标题\n```\n\n## 二级\n### 三级\n"
    parsed = headings(text)
    assert parsed == [(1, "标题", 0), (2, "二级", 6), (3, "三级", 7)], parsed
    print("知识库状态与大纲测试通过")


if __name__ == "__main__":
    main()
