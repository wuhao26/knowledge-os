"""知识库增强：搜索定位、面包屑、双链跳转与回收站依赖。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from _support import finish, mkdtemp, tree_dump, wait_until  # noqa: E402

import knowledge_os.config as config  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-073-"))
config.APP_ROOT = tmp
config.DEFAULT_DATA_DIR = tmp / "data"
KB = tmp / "KB"


def main() -> None:
    from send2trash import send2trash

    KB.mkdir()
    (KB / "a.md").write_text(
        "# 测试\n\n第一段 关键词 在这里\n\n[[b|乙笔记]]\n\n#工作\n",
        encoding="utf-8",
    )
    (KB / "b.md").write_text("# B\n\n回到 [[a]]\n", encoding="utf-8")
    (KB / "删我.txt").write_text("临时", encoding="utf-8")
    config.save_knowledge_root(KB)

    from PySide6.QtWidgets import QApplication

    from knowledge_os.ui_qt import theme
    from knowledge_os.ui_qt.main_window import MainQtWindow

    app = QApplication(sys.argv[:1])
    theme.setup(app)
    window = MainQtWindow(config.load())
    window.show()
    app.processEvents()
    kp = window.knowledge_page

    a_path = KB / "a.md"
    kp.open_search(a_path, "关键词", 3)
    app.processEvents()
    assert kp.text_view.search.active()
    assert kp.text_view.search.label.text().startswith("搜索：关键词"), (
        kp.text_view.search.label.text()
    )
    assert len(kp.text_view.search.matches) == 1
    # 路径面包屑已移除，文件名改由标题栏卡片显示
    assert not hasattr(kp.document, "path_label")
    assert not hasattr(kp.document, "open_crumb")
    assert window.file_card.name_label.text() == "a.md"
    assert not window.file_card.isHidden()
    assert kp.current_path == a_path

    from knowledge_os.ui_qt.source_edit import wiki_target_at

    assert wiki_target_at("看 [[b|乙]] 这里", 5) == "b"
    assert wiki_target_at("看 [[b]] 这里", 5) == "b"
    assert wiki_target_at("看 [[b]] 这里", 0) is None
    # 双链解析靠树里的条目：先按路径把节点拿出来，拿不到就把树与目录都打出来
    assert kp.sidebar.ensure_path(KB / "b.md") is not None, (
        "树里没有 b.md",
        tree_dump(kp.sidebar),
        sorted(p.name for p in KB.iterdir()),
    )
    kp.text_view.editor.wikiRequested.emit("b")
    # 双链跳转走的是排队打开：并行时事件晚到，等它落定再断言
    assert wait_until(app, lambda: kp.current_path == KB / "b.md", 15.0), (
        f"双链没跳过去：{kp.current_path}"
    )

    kp.sidebar.set_mode("tags")
    app.processEvents()
    assert kp.sidebar.mode == "files"
    assert not hasattr(kp.sidebar, "tag_panel")

    send2trash(str(KB / "删我.txt"))
    assert not (KB / "删我.txt").exists()
    folder = KB / "待删目录"
    folder.mkdir()
    (folder / "x.md").write_text("x", encoding="utf-8")
    send2trash(str(folder))
    assert not folder.exists()
    finish("知识库增强测试通过")


if __name__ == "__main__":
    main()
