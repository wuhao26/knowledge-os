"""系统深浅色变化：只重算内容色，不重建文件树、不重开当前文档。

对应需求 158「切主题不再重建文件树」与方案 02 的 P6：界面改用 Qt 原生控件后，
程序内不再有「切主题」入口，深浅色只跟随系统（`QStyleHints.colorSchemeChanged`），
`app.main.apply_theme_switch` 就是那个回调。这里直接调它，验证四件事：

1. 树节点数与节点身份不变、展开状态保留；
2. 当前文档不被重开，未保存改动不被清掉；
3. 按色板画进内容里的东西（视图的 `apply_theme`）确实被叫醒；
4. 全程没有任何控件被塞入样式表——外观全交给系统。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from _support import finish, mkdtemp, pump, wait_stable, wait_until  # noqa: E402

import knowledge_os.config as config  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-158-"))
config.APP_ROOT = tmp
config.DEFAULT_DATA_DIR = tmp / "data"
KB = tmp / "KB"


def _nodes(tree) -> int:
    n = 0
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while stack:
        item = stack.pop()
        n += 1
        stack.extend(item.child(k) for k in range(item.childCount()))
    return n


def main() -> None:
    KB.mkdir()
    for i in range(6):
        folder = KB / f"目录{i:02d}"
        folder.mkdir()
        for j in range(4):
            (folder / f"笔记{j}.md").write_text(f"# 笔记 {i}-{j}\n\n正文 {j}\n", encoding="utf-8")
    config.save_knowledge_root(KB)

    from PySide6.QtWidgets import QApplication

    from knowledge_os.app import main as app_entry
    from knowledge_os.ui_qt import theme
    from knowledge_os.ui_qt.main_window import MainQtWindow

    app = QApplication(sys.argv[:1])
    theme.setup(app)
    window = MainQtWindow(config.load())
    window.show()
    app.processEvents()
    kp = window.knowledge_page
    tree = kp.sidebar.tree

    for i in range(tree.topLevelItemCount()):
        tree.topLevelItem(i).setExpanded(True)
    # 侧栏懒加载子目录是排队做的：等节点数稳定下来再取基线，
    # 否则并行时空闲的加载事件会落在「断言节点数不变」的那一刻
    count_before = wait_stable(app, lambda: _nodes(tree))
    assert count_before > 6, f"树没展开：{count_before} 个节点"

    from knowledge_os.ui_qt.knowledge.sidebar_build import ROLE_KIND

    first_folder = tree.topLevelItem(0)
    assert first_folder.data(0, ROLE_KIND) == "folder"
    folder_id = id(first_folder)

    # 打开一篇笔记，记下「切色前」的现场
    kp.open_search(KB / "目录00" / "笔记0.md")
    app.processEvents()
    view = kp.document.current_view
    editor_before = kp.document.editor
    path_before = kp.current_path
    assert path_before == KB / "目录00" / "笔记0.md", path_before
    assert view is not None

    # 计数：视图自己的 apply_theme 有没有被叫到
    refreshed = []
    original_apply = view.apply_theme

    def spy() -> None:
        refreshed.append(1)
        original_apply()

    view.apply_theme = spy

    app_entry.apply_theme_switch(window)
    wait_stable(app, lambda: _nodes(tree))

    # 1) 树没重建：节点数、节点身份、展开状态都在
    assert _nodes(tree) == count_before, f"节点数变了：{count_before} → {_nodes(tree)}"
    assert id(tree.topLevelItem(0)) == folder_id, "树被重建了：顶层节点换了对象"
    assert tree.topLevelItem(0).isExpanded(), "展开状态丢了"

    # 2) 文档没被重开
    assert kp.document.current_view is view, "当前视图被重建"
    assert kp.document.editor is editor_before, "当前文档被重开"
    assert kp.current_path == path_before, kp.current_path

    # 3) 内容渲染色确实重算过
    assert refreshed, "视图的 apply_theme 没被调到，切深浅色后内容色不会变"

    # 4) 没有控件被塞样式表：外观全交给系统
    for widget in (window, kp, kp.sidebar, kp.document, tree):
        assert not widget.styleSheet(), f"{widget.__class__.__name__} 上还有样式表"

    # 有未保存改动时再切一次：既不惊动编辑器，也不清脏标记
    kp.document.editor.setPlainText("改了一半，没有保存")
    kp.document.dirty = True
    app_entry.apply_theme_switch(window)
    app.processEvents()
    assert kp.document.dirty, "切色把脏标记清了"
    assert kp.document.editor.toPlainText() == "改了一半，没有保存"
    kp.document.dirty = False  # 别在退出时弹保存

    # 库目录没了，兜底要回到空态而不是停在死目录
    import shutil

    shutil.rmtree(KB)
    app_entry.apply_theme_switch(window)
    # watcher 的删除事件是合并后延迟投递的：等它到位，别在事件到达前断言
    assert wait_until(app, lambda: tree.topLevelItemCount() == 0, 15.0), "库被删后侧栏还挂着旧节点"

    # 再切一次不报错
    app_entry.apply_theme_switch(window)
    pump(app, 0.1)

    kp.shutdown()
    finish("深浅色随系统测试通过")


if __name__ == "__main__":
    main()
