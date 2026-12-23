"""Qt 界面：外壳 / 关于页 / 编辑规则。

邮件阅读 / 标题栏与关于页 / 侧栏搜索 / 改名与标题栏卡片 / 拖放与链接 /
编码与换行 / 编辑规则纯函数 / 多语言高亮 / 大文件只读。

    python tests/ui_qt_shell_test.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import check_font_stack, finish, mkdtemp, tree_dump, ui_kb  # noqa: E402

import knowledge_os.config as config  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-qt-shell-"))
config.APP_ROOT = tmp
# 侧栏展开状态落到临时文件，别污染真实 data/knowledge_ui.json
config.DEFAULT_DATA_DIR = tmp / "data"
KB = ui_kb(tmp)

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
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

# 邮件：Outlook 式阅读视图，主题/发件人/收件人/正文各自成形
eml = KB / "项目" / "邮件示例.eml"
kp.open_file(eml)
app.processEvents()
from knowledge_os.viewers.eml import EmlView

eml_view = kp.document.current_view
assert isinstance(eml_view, EmlView)
assert "周报邮件" in eml_view.subject.text()
assert eml_view.recipients.text().startswith("收件人")
print("邮件阅读布局: ok")

# 外壳：系统标题栏 + 一条工具条，不再有 qfw 的自绘标题栏与侧边导航
assert not hasattr(window, "titleBar")
assert not hasattr(window, "navigationInterface")
assert not hasattr(window, "widgetLayout")
assert window.doc_bar.height() > 0
assert window.doc_bar.contentsMargins().left() == 0
assert not hasattr(window, "top_search")
assert not hasattr(window, "nav_search")
assert not hasattr(window, "search_page")
# 搜索框搬到侧栏：在「知识库」那行之下、文件 / 最近 / 收藏之上
assert kp.sidebar.search_box.width() > 0
box_y = kp.sidebar.search_box.mapTo(kp.sidebar, QPoint(0, 0)).y()
tabs_y = kp.sidebar.segments.mapTo(kp.sidebar, QPoint(0, 0)).y()
tree_y = kp.tree.mapTo(kp.sidebar, QPoint(0, 0)).y()
assert box_y < tabs_y < tree_y, (box_y, tabs_y, tree_y)
# B 档：标题栏只留「知识库」，关于页入口下沉到侧栏底部
buttons = [window.title_nav_knowledge]
assert not hasattr(window, "title_nav_about")
texts = [button.text() for button in buttons]
assert texts == ["知识库"], texts
xs = [button.mapTo(window, QPoint(0, 0)).x() for button in buttons]
assert xs == sorted(xs), xs
assert xs[0] < window.width() // 2
assert all(button.mapTo(window, QPoint(0, 0)).y() < window.doc_bar.height() for button in buttons)
# 「知识库」入口没有选中背景块，也没有搜索框
assert window.title_nav_knowledge.width() < window.width() // 2
# 底栏「设置」只留文字：带图标会和文字挤在一起
settings_btn = window.knowledge_page.sidebar.settings_btn
assert settings_btn.icon().isNull(), "设置按钮不该再带图标"
assert settings_btn.text() == "设置"
assert settings_btn.width() >= (settings_btn.fontMetrics().horizontalAdvance("设置") + 12), (
    settings_btn.width()
)
window.knowledge_page.sidebar.settings_btn.click()
app.processEvents()
assert window.stack.currentWidget() is window.about_page
assert not window.title_nav_knowledge.isChecked()
# 标题栏属于文档页的东西不能跟着跑到设置 / 关于页
assert not window.doc_actions.isVisibleTo(window)
assert not window.file_card.isVisibleTo(window)
window.about_page.show_section(0)
app.processEvents()
assert window.about_page.stack.currentWidget() is window.about_page.settings_panel
cfg_text = window.about_page.settings_panel.editor.toPlainText()
assert "[knowledge]" in cfg_text, cfg_text
window.about_page.settings_panel.editor.appendPlainText("# smoke-edit")
window.about_page.settings_panel.save()
app.processEvents()
assert "# smoke-edit" in config.config_path().read_text(encoding="utf-8")
window.about_page.show_section(1)
app.processEvents()
assert window.about_page.stack.currentWidget() is window.about_page.help_panel
assert "知识库" in window.about_page.help_panel.view.toPlainText()
print("关于页: ok")
QTest.mouseClick(window.title_nav_knowledge, Qt.LeftButton)
app.processEvents()
assert window.stack.currentWidget() is window.knowledge_page
assert window.title_nav_knowledge.isChecked()
# 回到知识库页，打开着的文档那套动作要回来
assert window.doc_actions.isVisibleTo(window)
print("标题栏导航: ok")
window.switch_to(window.knowledge_page)
app.processEvents()
assert window.title_nav_knowledge.isChecked()
kp = window.knowledge_page
kp.open_file(KB / "项目" / "知识管理.md") if (KB / "项目" / "知识管理.md").exists() else None
kp.sidebar.search_box.setText("原子笔记")
app.processEvents()
assert kp.search_view.keyword == ""
assert kp.document.currentWidget() is not kp.search_view
kp.sidebar.search_box.searchButton.click()
app.processEvents()
assert kp.document.currentWidget() is kp.search_view
assert "原子笔记" in kp.search_view.head.text()
print("侧栏搜索: ok", kp.search_view.head.text())

# 未知格式仍然只列出不打开
kp._show_notice(KB / "安装包.exe")
app.processEvents()
assert kp.stack.currentWidget() is kp.empty_page
print("其他格式: 仍只列出，未打开")

# 搜索结果里的文件卡片点击后回到知识库并打开那个文件
kp.search_view.search("原子笔记")
app.processEvents()
print("搜索文件:", kp.search_view.head.text())

# 第二栏显隐 + 树内改名 + 第三栏标题行改名
kp = window.knowledge_page
kp.set_side_visible(False)
app.processEvents()
assert kp.side.isHidden()
kp.set_side_visible(True)
app.processEvents()
assert not kp.side.isHidden()
print("第二栏显隐: ok")
margins = kp.layout().contentsMargins()
assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (0, 0, 0, 0)
assert kp.splitter.geometry().left() == 0 and kp.splitter.geometry().top() == 0
print("知识库贴边: ok")
target = KB / "想法碎片.txt"
# 按路径取节点会顺手把目录加载出来；取不到就把树与目录都打出来
item = kp.sidebar.ensure_path(target)
assert item is not None, (
    "树里没找到 想法碎片.txt",
    tree_dump(kp.sidebar),
    sorted(p.name for p in KB.iterdir()),
)
item.setText(0, "想法碎片2")
for _ in range(6):
    app.processEvents()
renamed = KB / "想法碎片2.txt"
assert renamed.exists(), sorted(p.name for p in KB.iterdir())
print("树内双击改名: ok", renamed.name)
kp.open_file(renamed)
app.processEvents()
assert not hasattr(kp, "_begin_header_rename")
# 页头不再有路径面包屑，文件名改由标题栏卡片显示
assert not hasattr(kp.document, "path_label")
assert not hasattr(kp.document, "open_crumb")
assert window.file_card.name_label.text() == "想法碎片2.txt"
assert window.file_action.isVisible()
# 卡片没有自绘底色（外观交给系统）；关闭按钮平时藏着，悬停才出现，且藏起来也不改变卡片宽度
assert not window.file_card.styleSheet()
assert not window.file_card.autoFillBackground()
window.file_card._set_hover(False)
assert window.file_card.close_btn.isHidden()
width_plain = window.file_card.width()
window.file_card._set_hover(True)
app.processEvents()
assert not window.file_card.close_btn.isHidden()
assert window.file_card.width() == width_plain
window.file_card._set_hover(False)
print("页头无面包屑 + 标题栏卡片: ok", window.file_card.name_label.text())

# 卡片上的关闭：回到空状态，卡片隐藏
window.file_card.close_btn.click()
for _ in range(4):
    app.processEvents()
assert kp.document.currentWidget() is kp.empty_page
assert not window.file_action.isVisible()
kp.open_file(renamed)
app.processEvents()
assert window.file_action.isVisible()
window.file_card._set_hover(False)
assert window.file_card.close_btn.isHidden()
print("标题栏卡片关闭: ok")

# 拖放图片：和粘贴走同一条路，落到 知识库根/src
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDropEvent, QTextCursor

before = len(list((KB / "src").glob("*.png")))
dropped = tmp / "拖进来的图.png"
drag_img = QImage(20, 14, QImage.Format_RGB32)
drag_img.fill(QColor("#ff8a3d"))
drag_img.save(str(dropped), "PNG")
drop_mime = QMimeData()
drop_mime.setUrls([QUrl.fromLocalFile(str(dropped))])
kp.editor.dropEvent(
    QDropEvent(QPointF(8, 8), Qt.CopyAction, drop_mime, Qt.LeftButton, Qt.NoModifier)
)
app.processEvents()
after = len(list((KB / "src").glob("*.png")))
assert after == before + 1, (before, after)
print("拖放图片落盘: ok")

# 有选区时粘贴裸链接 → [选区](url)
cursor = kp.editor.textCursor()
cursor.movePosition(QTextCursor.Start)
cursor.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, 2)
kp.editor.setTextCursor(cursor)
link_mime = QMimeData()
link_mime.setText("https://example.com/a?b=1")
kp.editor.insertFromMimeData(link_mime)
app.processEvents()
assert "](https://example.com/a?b=1)" in kp.editor.toPlainText()
print("选区 + 链接粘贴: ok")

# 笔记不在知识库里：图片落到笔记同级的 src/；连笔记都没有就提示、不静默吞
from knowledge_os.ui_qt.source_edit import SourceEdit

bits = QImage(10, 10, QImage.Format_RGB32)
bits.fill(QColor("#22aa66"))
pic = QMimeData()
pic.setImageData(bits)
lone_dir = tmp / "孤立笔记"
lone_dir.mkdir(parents=True, exist_ok=True)
lone_note = lone_dir / "孤立.md"
lone_note.write_text("# 孤立\n", encoding="utf-8")
lone = SourceEdit()
lone.note_path = lone_note
lone.setPlainText("# 孤立\n")
lone.insertFromMimeData(pic)
assert (lone_dir / "src").is_dir(), "没有知识库时应落到笔记同级的 src/"
assert "![截图](" in lone.toPlainText()
print("无知识库时落到同级 src/: ok")
orphan = SourceEdit()
warned: list[str] = []
orphan.attachmentFailed.connect(warned.append)
orphan.setPlainText("空\n")
orphan.insertFromMimeData(pic)
assert warned and "![截图](" not in orphan.toPlainText(), warned
print("无落点时不静默吞图: ok", warned[-1])

# 笔记在知识库外：即便有知识库根，图片也跟着笔记落在它自己的 src/
stray_dir = tmp / "库外"
stray_dir.mkdir(parents=True, exist_ok=True)
stray = SourceEdit()
stray.attachment_root = KB
stray.note_path = stray_dir / "库外.md"
stray.setPlainText("# 库外\n")
stray.insertFromMimeData(pic)
assert (stray_dir / "src").is_dir(), "库外笔记的图片应落在笔记同级 src/"
assert "![截图](src/" in stray.toPlainText(), stray.toPlainText()
print("库外笔记图片不绕回知识库: ok")

# CRLF 文件：打开再保存，换行风格按原样写回，不制造整篇 diff
crlf = tmp / "crlf.md"
crlf.write_bytes("# 标题\r\n\r\n第一段。\r\n".encode("utf-8"))
kp.open_file(crlf)
app.processEvents()
kp.editor.setPlainText(kp.editor.toPlainText() + "\n新的一行\n")
app.processEvents()
assert kp.dirty
kp.save()
app.processEvents()
raw = crlf.read_bytes()
assert b"\r\n" in raw, raw
assert raw.count(b"\n") == raw.count(b"\r\n"), raw
print("CRLF 保留: ok")

# 097：包裹 / 链接 / 列表续行 / 缩进 / 当前行底色，纯规则先锁死
from knowledge_os.ui_qt.source_edit_actions import (
    continue_list,
    indent_block,
    is_list_item,
    link_selection,
    wrap_selection,
)

assert wrap_selection("abcdef", 1, 3, "**") == (1, 3, "**bc**", 3, 5)
assert wrap_selection("a**b**c", 3, 4, "**") == (1, 6, "b", 1, 2)
assert wrap_selection("abc", 1, 1, "*") == (1, 1, "**", 2, 2)
assert link_selection("标题", 0, 2, "https://x.dev") == (0, 2, "[标题](https://x.dev)", 1, 3)
assert link_selection("标题", 0, 2, "")[2] == "[标题](https://)"
assert continue_list("- 待办") == "- "
assert continue_list("1. 第一") == "2. "
assert continue_list("- [ ] 任务") == "- [ ] "
assert continue_list("- ") is None and not is_list_item("正文")
assert indent_block("a\n\nb") == "    a\n\n    b"
assert indent_block("    a\n  b", outdent=True) == "a\nb"
print("编辑规则纯函数: ok")

from PySide6.QtTest import QTest

edit = SourceEdit()
edit.setPlainText("标题行\n第二行\n")
cur = edit.textCursor()
cur.setPosition(0)
cur.setPosition(2, QTextCursor.KeepAnchor)
edit.setTextCursor(cur)
QTest.keyClick(edit, Qt.Key_B, Qt.ControlModifier)
assert edit.toPlainText().startswith("**标题**"), edit.toPlainText()
QTest.keyClick(edit, Qt.Key_B, Qt.ControlModifier)
assert edit.toPlainText().startswith("标题行"), edit.toPlainText()
print("Ctrl+B 包裹/拆包: ok")

# 209：窗口级快捷键不许占用 Ctrl+B（编辑器加粗），否则按键先被窗口吞掉
from PySide6.QtGui import QShortcut

_side_keys = [s.key().toString() for s in window.findChildren(QShortcut)]
assert "Ctrl+B" not in _side_keys, _side_keys
print("窗口快捷键不占 Ctrl+B: ok")

edit.setPlainText("- [ ] 待办\n")
cur = QTextCursor(edit.document().begin())
cur.movePosition(QTextCursor.EndOfBlock)
edit.setTextCursor(cur)
QTest.keyClick(edit, Qt.Key_Return)
assert edit.toPlainText().split("\n")[1] == "- [ ] ", repr(edit.toPlainText())
# 换行 + 前缀是一次编辑，撤销要一起回退
QTest.keyClick(edit, Qt.Key_Z, Qt.ControlModifier)
assert "- [ ] 待办" in edit.toPlainText(), repr(edit.toPlainText())
print("列表续行 + 撤销粒度: ok")

edit.setPlainText("一\n二\n")
cur = edit.textCursor()
cur.setPosition(0)
cur.setPosition(2, QTextCursor.KeepAnchor)
edit.setTextCursor(cur)
QTest.keyClick(edit, Qt.Key_Tab)
assert edit.toPlainText().startswith("    一"), repr(edit.toPlainText())
QTest.keyClick(edit, Qt.Key_Tab, Qt.ShiftModifier)
assert edit.toPlainText().startswith("一"), repr(edit.toPlainText())
print("Tab / Shift+Tab 缩进: ok")

sels = edit.extraSelections()
assert len(sels) == 1, len(sels)
mark = edit.extraSelections()[0]
edit.set_search_selections([mark])
assert len(edit.extraSelections()) == 2, "当前行底色与搜索高亮应共存"
edit.set_search_selections([])
print("当前行底色 + 搜索高亮共存: ok")

# 098：行列号 / 字数；超长单行跳过着色
metric = SourceEdit()
metric.setPlainText("第一行\n第二行有点内容\n")
seen: list[tuple[int, int, int, int]] = []
metric.cursorMoved.connect(lambda r, c, n, s: seen.append((r, c, n, s)))
cur = metric.textCursor()
cur.setPosition(metric.document().findBlockByNumber(1).position() + 2)
metric.setTextCursor(cur)
app.processEvents()
assert seen and seen[-1][0] == 2 and seen[-1][1] == 3, seen
assert seen[-1][2] == len(metric.toPlainText()), (seen[-1], len(metric.toPlainText()))
print("行列号 / 字数: ok", seen[-1])

# 底部状态条已取消：文本视图不再挂行列 / 字数标签
assert not hasattr(kp.text_view, "status")
assert not hasattr(kp.text_view, "_show_cursor")
print("底部状态条: 已取消")

tall = SourceEdit()
tall.resize(640, 400)
tall.setPlainText("**粗体** 行\n" + "x" * 3000 + "\n")
tall.document().documentLayout().documentSize()
app.processEvents()
short_block = tall.document().findBlockByNumber(0)
long_block = tall.document().findBlockByNumber(1)
assert short_block.layout() is not None and short_block.layout().formats(), "短行应该有着色"
assert not long_block.layout().formats(), "超长单行应跳过着色"
print("超长单行跳过着色: ok")

# 099：多语言代码高亮 + 后缀兜底 + 代码编辑手感
from knowledge_os.formats import handler_for as _handler
from knowledge_os.syntax import language_for as _lang_for, tokenize_line as _tokens

assert _lang_for("a.ets") == "ArkTS" and _lang_for("a.py") == "Python"
for ext in (".ets", ".kt", ".go", ".rs", ".yml", ".sql", ".vue", ".scss", ".cs", ".swift"):
    found = _handler("x" + ext)
    assert found is not None and found.key == "code", ext
kinds = {kind for _s, _e, kind in _tokens("ArkTS", "@Entry struct Index { build() {} }")[0]}
assert {"annotation", "keyword"} <= kinds, kinds
kinds = {kind for _s, _e, kind in _tokens("SQL", "SELECT id FROM t -- 说明")[0]}
assert "keyword" in kinds and "comment" in kinds, kinds
print("多语言词法: ok")

# 没登记的后缀：文本兜底；二进制拒绝
odd = tmp / "笔记.weird"
odd.write_text("纯文本内容\n", encoding="utf-8")
assert _handler(odd) is not None and _handler(odd).key == "text"
blob = tmp / "数据.blobx"
blob.write_bytes(b"\x00\x01\x02\x03")
assert _handler(blob) is None
print("未知后缀兜底: ok")

# .ets 文件按 ArkTS 打开
ets = tmp / "页面.ets"
ets.write_text("@Entry\n@Component\nstruct Index {\n  build() {\n  }\n}\n", encoding="utf-8")
kp.open_file(ets)
app.processEvents()
assert kp.code_view.lang == "ArkTS", kp.code_view.lang
assert "ArkTS" in kp.code_view.info.text(), kp.code_view.info.text()
kp.code_view.reveal_search("build")
app.processEvents()
assert kp.code_view.search.matches, "代码视图应支持文档内搜索"
kp.code_view.search.close()
print(".ets 打开与代码搜索: ok", kp.code_view.info.text())

# 大文件只读
big_code = tmp / "big.py"
big_code.write_text("# " + "x" * (2 * 1024 * 1024 + 64) + "\n", encoding="utf-8")
kp.open_file(big_code)
app.processEvents()
assert kp.code_view.lang == "Python"
assert kp.code_view.read_only() and kp.code_view.editor.isReadOnly()
assert "只读" in kp.code_view.info.text(), kp.code_view.info.text()
print("大文件只读: ok")

# 自动缩进 + 括号配对 + 反缩进（先回到普通文件，只读状态要复位）
from PySide6.QtGui import QKeyEvent

small = tmp / "small.py"
small.write_text("def f():\n    pass\n", encoding="utf-8")
kp.open_file(small)
app.processEvents()
assert not kp.code_view.read_only()
ed = kp.code_view.editor
ed.setPlainText("def f():\n")
cur = QTextCursor(ed.document().findBlockByNumber(0))
cur.movePosition(QTextCursor.EndOfBlock)
ed.setTextCursor(cur)
QTest.keyClick(ed, Qt.Key_Return)
assert ed.document().findBlockByNumber(1).text() == "    ", repr(
    ed.document().findBlockByNumber(1).text()
)
ed.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_ParenLeft, Qt.NoModifier, "("))
assert ed.document().findBlockByNumber(1).text() == "    ()", repr(
    ed.document().findBlockByNumber(1).text()
)
QTest.keyClick(ed, Qt.Key_Backspace)
assert ed.document().findBlockByNumber(1).text() == "    ", "退格应把成对的括号一起删掉"
ed.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_BraceRight, Qt.NoModifier, "}"))
assert ed.document().findBlockByNumber(1).text() == "}", repr(
    ed.document().findBlockByNumber(1).text()
)
print("自动缩进 / 括号配对: ok")

# 代码文件的 CRLF 也要原样写回
crlf_py = tmp / "crlf.py"
crlf_py.write_bytes(b"print(1)\r\n")
kp.open_file(crlf_py)
app.processEvents()
kp.code_view.editor.appendPlainText("# 追加")
app.processEvents()
assert kp.dirty
kp.save()
app.processEvents()
raw = crlf_py.read_bytes()
assert raw.count(b"\n") == raw.count(b"\r\n"), raw
print("代码文件 CRLF 保留: ok")

window.close()
finish("外壳与编辑规则通过: " + str(tmp))
