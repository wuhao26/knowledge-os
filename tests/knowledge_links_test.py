"""双向链接解析与预览渲染测试（标签 / 出链 / 反链已废弃）。"""

from __future__ import annotations

import sys
from pathlib import Path

from _support import mkdtemp  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from knowledge_os.services.knowledge_links import (  # noqa: E402
    KnowledgeIndex,
    preview_with_wiki_links,
    strip_frontmatter,
)


def main() -> None:
    root = Path(mkdtemp(prefix="knowledge_os-links-"))
    (root / "a.md").write_text(
        "---\ntags: [工作, 项目]\n---\n# 工作\n正文 [[b|乙]]\n",
        encoding="utf-8",
    )
    (root / "b.md").write_text("# B\n", encoding="utf-8")
    (root / "note.md").write_text("# 同名\n", encoding="utf-8")
    (root / "sub").mkdir()
    (root / "sub" / "note.md").write_text("# 同名\n", encoding="utf-8")

    index = KnowledgeIndex(root)
    assert [path.name for path in index.resolve("b", root / "a.md")] == ["b.md"]
    assert [path.name for path in index.resolve("a")] == ["a.md"]

    ambiguous = index.resolve("note", root / "b.md")
    assert len(ambiguous) == 2, ambiguous

    (root / "c.md").write_text("# C\n", encoding="utf-8")
    index.invalidate()
    assert [path.name for path in index.resolve("c")] == ["c.md"]

    text = (root / "a.md").read_text(encoding="utf-8")
    rendered = preview_with_wiki_links("看 [[b|乙]] 和 [[a]]")
    assert "[乙](wiki:b)" in rendered and "[a](wiki:a)" in rendered, rendered
    assert "tags" not in strip_frontmatter(text)
    assert strip_frontmatter(text).startswith("# 工作")

    print("双向链接解析测试通过")


if __name__ == "__main__":
    main()
