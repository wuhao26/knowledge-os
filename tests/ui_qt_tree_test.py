"""Qt 界面：侧栏 / 格式 / 文件树交互。

侧栏开关 / 格式注册表 / 代码视图 / Markdown 原文编辑 / 单击展开与右键、
目录事件后保持展开。

    python tests/ui_qt_tree_test.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import check_font_stack, finish, mkdtemp, ui_kb  # noqa: E402

import knowledge_os.config as config  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-qt-tree-"))
config.APP_ROOT = tmp
# 侧栏展开状态落到临时文件，别污染真实 data/knowledge_ui.json
config.DEFAULT_DATA_DIR = tmp / "data"
KB = ui_kb(tmp)

from PySide6.QtWidgets import QApplication  # noqa: E402

from knowledge_os.ui_qt import theme  # noqa: E402
from knowledge_os.ui_qt.main_window import MainQtWindow  # noqa: E402

app = QApplication(sys.argv[:1])
theme.setup(app)
check_font_stack()
window = MainQtWindow(config.load())
window.show()
app.processEvents()
kp = window.knowledge_page

# 格式注册表：新增的格式都要有 handler，未知后缀仍不打开
from knowledge_os.formats import handler_for

expected = {
    ".pdf": "pdf",
    ".epub": "epub",
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".odt": "odt",
    ".ods": "ods",
    ".odp": "odp",
    ".webp": "image",
    ".eml": "eml",
}
for ext, key in expected.items():
    assert handler_for("x" + ext).key == key, ext
assert handler_for("x.exe") is None
print("格式注册表: ok", len(expected), "种")

# 代码文件：独立 CodeView，带语法高亮信息，可编辑可保存
kp.open_file(KB / "样例.py")
app.processEvents()
assert kp.inner.currentWidget() is kp.code_view
assert kp.code_view.lang == "Python"
assert "Python" in kp.code_view.info.text(), kp.code_view.info.text()
kp.code_view.editor.appendPlainText('print("追加")\n')
app.processEvents()
assert kp.dirty
kp.save()
assert "追加" in (KB / "样例.py").read_text(encoding="utf-8")
print("代码视图: ok", kp.code_view.info.text())

# Markdown 原文编辑：语法符号原样显示，字号统一，不再有排版与悬停态
styled = KB / "项目" / "格式示例.md"
styled.write_text(
    "# 标题\n\n> 引用一行\n\n```python\nprint(1)\n```\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n",
    encoding="utf-8",
)
kp.open_file(styled)
app.processEvents()
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from knowledge_os.design.tokens import MONO_FONT_FAMILIES
from knowledge_os.ui_qt.source_edit import BODY_PT, DOC_MARGIN

doc = kp.editor.document()
heading = doc.firstBlock()
assert heading.text() == "# 标题", heading.text()
sizes = {r.format.fontPointSize() for r in heading.layout().formats() if r.format.fontPointSize()}
assert not sizes or abs(max(sizes) - BODY_PT) < 0.1, sizes
assert heading.blockFormat().background().style() == Qt.NoBrush
quote = doc.findBlockByNumber(2)
assert quote.text() == "> 引用一行", quote.text()
code = doc.findBlockByNumber(4)
assert code.blockFormat().background().style() == Qt.NoBrush
assert doc.findBlockByNumber(9).text().startswith("| ---")
assert abs(doc.documentMargin() - DOC_MARGIN) < 0.1, doc.documentMargin()
assert kp.editor.font().families() == list(MONO_FONT_FAMILIES), kp.editor.font().families()
assert not hasattr(kp.editor, "_hover_block")
# 源码里点进去直接改：光标落在该行，键入字符进入正文
rect = doc.documentLayout().blockBoundingRect(heading)
QTest.mouseClick(kp.editor.viewport(), Qt.LeftButton, pos=QPoint(120, int(rect.center().y())))
app.processEvents()
assert kp.editor.hasFocus()
assert kp.editor.textCursor().blockNumber() == 0
QTest.keyClicks(kp.editor, "X")
app.processEvents()
assert "X" in doc.firstBlock().text()
assert kp.dirty
kp.save()
assert "X" in styled.read_text(encoding="utf-8")
from knowledge_os.design.tokens import IS_MACOS, UI_FONT_FAMILIES

if IS_MACOS:
    assert not any("Segoe UI" in family for family in UI_FONT_FAMILIES)
text_view = kp.inner.currentWidget()
assert text_view.search.bar.objectName() == "textSearchBar"
# 搜索条底色走调色板、不写样式表：整份应用都没有全局样式表
assert text_view.search.bar.autoFillBackground()
assert not QApplication.instance().styleSheet()
print("平台字体栈 / 搜索条样式: ok")
print("Markdown 原文编辑: ok")

# 单击文件夹行应展开
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

folder = None
for index in range(kp.tree.topLevelItemCount()):
    candidate = kp.tree.topLevelItem(index)
    if candidate.data(0, Qt.UserRole + 1):
        folder = candidate
        break
assert folder is not None
folder.setExpanded(False)
app.processEvents()
kp.tree.scrollToItem(folder)
rect = kp.tree.visualItemRect(folder)
QTest.mouseClick(kp.tree.viewport(), Qt.LeftButton, pos=rect.center() + QPoint(40, 0))
app.processEvents()
assert folder.isExpanded()
print("单击文件夹展开: ok")

# 右键文件夹不应改变展开状态（直接走 sidebar 的事件过滤，不弹菜单）
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QMouseEvent


def _click(button):
    kp.tree.scrollToItem(folder)
    current = kp.tree.visualItemRect(folder)
    pos = QPointF(current.center() + QPoint(40, 0))
    sidebar = kp.sidebar
    sidebar.eventFilter(
        kp.tree.viewport(), QMouseEvent(QEvent.MouseButtonPress, pos, button, button, Qt.NoModifier)
    )
    sidebar.eventFilter(
        kp.tree.viewport(),
        QMouseEvent(QEvent.MouseButtonRelease, pos, button, Qt.NoButton, Qt.NoModifier),
    )


folder.setExpanded(True)
app.processEvents()
_click(Qt.RightButton)
assert folder.isExpanded()
folder.setExpanded(False)
app.processEvents()
_click(Qt.RightButton)
assert not folder.isExpanded()

# 模拟 macOS：release 处理后平台自己会切换展开状态，不能二次切回
_click(Qt.LeftButton)
folder.setExpanded(True)
app.processEvents()
assert folder.isExpanded()
_click(Qt.LeftButton)
folder.setExpanded(False)
app.processEvents()
assert not folder.isExpanded()
print("单击展开不立即合上: ok")

# macOS 可能连续切换两次（按下展开、释放又合上），目标状态仍必须确定
folder.setExpanded(False)
app.processEvents()
_click(Qt.LeftButton)
folder.setExpanded(True)
folder.setExpanded(False)
app.processEvents()
assert folder.isExpanded()

folder.setExpanded(True)
app.processEvents()
_click(Qt.LeftButton)
folder.setExpanded(False)
folder.setExpanded(True)
app.processEvents()
assert not folder.isExpanded()
print("平台连续切换后仍保持目标状态: ok")
_click(Qt.LeftButton)
app.processEvents()
assert folder.isExpanded()
print("右键不改变文件夹展开状态: ok")

# 延迟展开回调不能在树重建后访问已删除的 item（macOS 重复弹窗回归）
folder_path = Path(folder.data(0, Qt.UserRole))
_click(Qt.LeftButton)
kp.reload_tree()
errors = []
old_hook = sys.excepthook
sys.excepthook = lambda exc_type, exc, _tb: errors.append((exc_type, exc))
try:
    app.processEvents()
finally:
    sys.excepthook = old_hook
assert not errors, errors
assert kp._find_item(folder_path) is not None
print("展开回调遇树重建不异常: ok")

# 目录事件（macOS 展开时写 .DS_Store、改目录 mtime）不能把已展开的文件夹合上
item = kp._find_item(folder_path)
item.setExpanded(True)
app.processEvents()
kp._on_external_directory(kp.root)
app.processEvents()
item = kp._find_item(folder_path)
assert item is not None and item.isExpanded()
print("根目录事件后仍保持展开: ok")

noise = Path(kp.root) / ".DS_Store"
noise.write_bytes(b"\x00" * 8)
kp.watcher.reset(kp.root, kp.sidebar.loaded_dirs(), kp.current_path)
kp.watcher._ignore_dirs_until.clear()
kp.watcher._on_directory_changed(str(kp.root))
assert not kp.watcher._pending
assert kp._find_item(noise) is None
noise.unlink()
print("系统文件不触发重建: ok")

added = Path(kp.root) / "新增笔记.md"
added.write_text("x", encoding="utf-8")
kp.watcher._ignore_dirs_until.clear()
kp.watcher._on_directory_changed(str(kp.root))
assert kp.watcher._pending
kp.watcher._flush_directories()
app.processEvents()
item = kp._find_item(folder_path)
assert item is not None and item.isExpanded()
added.unlink()
print("真实新增文件刷新后仍保持展开: ok")

window.close()
finish("侧栏与文件树交互通过: " + str(tmp))
