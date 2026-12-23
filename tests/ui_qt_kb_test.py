"""Qt 界面：知识库页与编辑。

文件树 / 打开文件 / 最近与收藏 / 文档头动作 / 右键菜单 / Markdown 分屏预览 /
粘贴图片 / 阅读位置与大纲 / 外部改动 / 大目录分页。

    python tests/ui_qt_kb_test.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import check_font_stack, finish, mkdtemp, ui_kb, wait_until  # noqa: E402

import knowledge_os.config as config  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-qt-kb-"))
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

print("窗口尺寸:", window.width(), "x", window.height())

# 外壳：系统标题栏 + 一条工具条，「知识库」入口贴工具条左侧
assert not hasattr(window, "titleBar")
assert window.doc_bar.geometry().top() == 0
assert window.title_nav_knowledge.x() <= 8, window.title_nav_knowledge.x()  # 工具条自带小幅内缩
assert window.title_nav_knowledge.width() < window.width() // 2

# 知识库：文件树 + 打开文件 + 编辑保存
kp = window.knowledge_page
print("知识库根:", kp.root, "顶层条目:", kp.tree.topLevelItemCount())
assert kp.tree.topLevelItemCount() == 5, kp.tree.topLevelItemCount()
from knowledge_os.ui_qt.knowledge.sidebar import ROLE_KIND, ROLE_PATH

folded = next(
    item
    for item in (kp.tree.topLevelItem(index) for index in range(kp.tree.topLevelItemCount()))
    if item.text(0) == "项目"
)
assert folded.childCount() == 1, folded.childCount()
assert folded.child(0).data(0, ROLE_KIND) == "placeholder"
assert "展开以加载" in folded.child(0).text(0)
print("目录懒加载占位: ok")
assert kp.root_label.text() == "kb", kp.root_label.text()
assert "双击切换知识库" in kp.root_label.toolTip()
from unittest.mock import patch

from PySide6.QtCore import QPoint as CoreQtPoint, Qt as CoreQt
from PySide6.QtTest import QTest

with patch.object(kp, "choose_root") as choose_root:
    QTest.mouseDClick(kp.root_label, CoreQt.LeftButton, pos=kp.root_label.rect().center())
    app.processEvents()
    assert choose_root.called
print("知识库名双击切换: ok")
kp.open_file(KB / "项目" / "知识管理.md")
app.processEvents()
print(
    "打开文件:", window.file_card.name_label.text(), "| 编辑器字符:", len(kp.editor.toPlainText())
)
assert "原子笔记" in kp.editor.toPlainText()
current = KB / "项目" / "知识管理.md"
# 最近打开是异步落盘的：慢机器上 processEvents 一次还不够，等它进场。
# 只断言「被记住了」，不锁第一条——同一秒里连续打开多个文件时排序本就无定论
assert wait_until(app, lambda: current in kp.state.recent_paths(), 10.0), (
    kp.state.recent_paths()[:3],
    current,
)
kp.sidebar.set_mode("recent", emit=True)
app.processEvents()
assert kp.sidebar.mode == "recent"
assert kp.tree.topLevelItemCount() >= 1
assert any(
    kp.tree.topLevelItem(index).data(0, ROLE_PATH) == str(current)
    for index in range(kp.tree.topLevelItemCount())
)
kp.sidebar.set_mode("favorites", emit=True)
app.processEvents()
assert kp.tree.topLevelItem(0).data(0, ROLE_KIND) == "empty"
kp._on_favorite_requested(current)
app.processEvents()
assert kp.state.is_favorite(current)
assert kp.favorite_btn.toolTip() == "取消收藏"
assert any(
    kp.tree.topLevelItem(index).data(0, ROLE_PATH) == str(current)
    for index in range(kp.tree.topLevelItemCount())
)
kp.sidebar.set_mode("files", emit=True)
app.processEvents()
assert kp.sidebar.mode == "files"
print("最近 / 收藏视图: ok")

# 最近视图点击：列表把点过的文件提到最上面，选中项也要跟过去（088 回归）
kp.sidebar.set_mode("recent", emit=True)
app.processEvents()
for path in (KB / "读书笔记.md", KB / "想法碎片.txt", current):
    kp.open_file(path)
    for _ in range(3):
        app.processEvents()
rows = [kp.tree.topLevelItem(i) for i in range(kp.tree.topLevelItemCount())]
assert rows[0].data(0, ROLE_PATH) == str(current), [row.text(0) for row in rows]
victim = Path(rows[-1].data(0, ROLE_PATH))
QTest.mouseClick(
    kp.tree.viewport(), CoreQt.LeftButton, pos=kp.tree.visualItemRect(rows[-1]).center()
)
for _ in range(6):
    app.processEvents()
rows = [kp.tree.topLevelItem(i) for i in range(kp.tree.topLevelItemCount())]
assert rows[0].data(0, ROLE_PATH) == str(victim), [row.text(0) for row in rows]
assert rows[0].isSelected()
assert sum(1 for row in rows if row.isSelected()) == 1
kp.open_file(current)
for _ in range(4):
    app.processEvents()
kp.sidebar.set_mode("files", emit=True)
app.processEvents()
print("最近视图点击后选中跟随: ok")
# 文档头：删除按钮移除；分屏预览按钮由文档头持有（088 恢复），当前是 md 所以可见
assert not hasattr(kp, "delete_btn")
assert not hasattr(kp, "more_btn")
assert not hasattr(kp, "preview_btn")
assert hasattr(kp.document, "preview_btn")
assert kp.document.preview_btn.isVisibleTo(window)
assert kp.document.preview_btn.toolTip() == "分屏预览"
# 页头不再有大标题与改名输入框，也没有「隐藏目录栏」图标
assert not hasattr(kp.document, "file_label")
assert not hasattr(kp.document, "name_edit")
assert not hasattr(kp.document, "expand_btn")
# 三个动作按钮从左往右：收藏 → 预览 → 大纲
xs = [
    button.mapTo(kp.document, CoreQtPoint(0, 0)).x()
    for button in (kp.document.favorite_btn, kp.document.preview_btn, kp.document.outline_btn)
]
assert xs == sorted(xs), xs
# 页头整行已取消：文档页只有视图栈，三枚动作都在标题栏最右侧
box = kp.document.editor_page.layout()
assert box.count() == 1 and box.itemAt(0).widget() is kp.document.inner
assert kp.document.dirty_dot.parent() is kp.document.file_card
for button in (kp.document.favorite_btn, kp.document.preview_btn, kp.document.outline_btn):
    assert button.parent() is kp.document.actions, button
assert kp.document.actions.parent() is window.doc_bar
bar_right = window.doc_bar.width()
for button in (kp.document.favorite_btn, kp.document.preview_btn, kp.document.outline_btn):
    right = button.mapTo(window.doc_bar, CoreQtPoint(button.width(), 0)).x()
    assert right <= bar_right, (right, bar_right)
print("文档头控件: ok")

# 右键菜单：文件夹与文件都能重命名 / 删除，悬停「⋯」已移除
# 菜单内容由 build_menu 单独给出，不必真的弹出菜单（QMenu.exec 在 PySide6 里换不掉）
from PySide6.QtWidgets import QMenu


def menu_rows(path):
    menu = kp.actions.build_menu(path)
    subs = {id(sub.menuAction()): sub for sub in menu.findChildren(QMenu)}
    rows = []
    for action in menu.actions():
        sub = subs.get(id(action))
        if sub is not None:
            rows.append((action.text(), [item.text() for item in sub.actions()]))
        elif not action.isSeparator():
            rows.append((action.text(), []))
    return rows


kp.tree.expandAll()
folder_rows = menu_rows(KB / "项目")
assert any(row[0] == "重命名" for row in folder_rows), folder_rows
assert any(row[0] == "删除" for row in folder_rows), folder_rows
assert any(row[0] == "新建" and row[1] for row in folder_rows), folder_rows
sub_items = next(row[1] for row in folder_rows if row[0] == "新建")
assert any("新建笔记" in text for text in sub_items), sub_items
file_rows = menu_rows(KB / "项目" / "知识管理.md")
texts = [row[0] for row in file_rows]
assert "打开" in texts and "重命名" in texts and "删除" in texts, texts
blank_rows = menu_rows(None)
assert [row[0] for row in blank_rows] == ["刷新"], blank_rows
print("右键菜单合并: ok")

# Markdown 图片：原文编辑不渲染图片，`![](...)` 原样留在正文里；
# 渲染只发生在右侧只读预览里（088），默认关闭
image_block = kp.editor.document().begin()
while image_block.isValid() and "示意图.png" not in image_block.text():
    image_block = image_block.next()
assert image_block.isValid()
assert image_block.text().lstrip().startswith("!["), image_block.text()
assert not hasattr(kp, "preview")
assert hasattr(kp.document._view, "preview")
assert kp.document._view.preview_visible() is False
# 三态循环：编辑 → 分屏 → 全屏 → 编辑，按钮提示与图标随下一站变
assert kp.document._view.preview_mode() == "off"
kp.document.toggle_preview()
app.processEvents()
assert kp.document._view.preview_mode() == "split"
assert kp.document.preview_btn.toolTip() == "全屏预览"
kp.document.toggle_preview()
app.processEvents()
assert kp.document._view.preview_mode() == "full"
assert kp.document.preview_btn.toolTip() == "回到编辑"
assert kp.document._view.editor.isHidden()
kp.document.toggle_preview()
app.processEvents()
assert kp.document._view.preview_mode() == "off"
assert kp.document.preview_btn.toolTip() == "分屏预览"
assert not kp.document._view.preview_visible()
print("Markdown 预览三态循环: ok")
print("Markdown 图片: ok 原文保留", image_block.text())

kp.editor.setPlainText(kp.editor.toPlainText() + "\n追加一行\n")
app.processEvents()
assert kp.dirty
assert kp.dirty_dot.isVisibleTo(kp.document.file_card)
kp.save()
app.processEvents()
assert not kp.dirty_dot.isVisibleTo(kp.document.file_card)
assert "追加一行" in (KB / "项目" / "知识管理.md").read_text(encoding="utf-8")
print("编辑保存 / 未保存圆点: ok")

# 粘贴图片：落盘到 知识库根/src，正文插入相对路径的 ![](…)
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QColor, QImage

from knowledge_os.ui_qt.source_edit import task_box_at

shot = QImage(16, 12, QImage.Format_RGB32)
shot.fill(QColor("#4c8dff"))
mime = QMimeData()
mime.setImageData(shot)
kp.editor.insertFromMimeData(mime)
app.processEvents()
pasted = [line for line in kp.editor.toPlainText().splitlines() if line.startswith("![截图](")]
assert pasted, kp.editor.toPlainText()[-80:]
# 笔记在 项目/ 下，相对路径是 ../src/...；只要求指到根目录的 src/
assert "src/" in pasted[-1] and pasted[-1].startswith("![截图]("), pasted[-1]
assert (KB / "src").is_dir()
assert len(list((KB / "src").glob("*.png"))) == 1
# 同一张图再粘一次：复用同一个文件，不产生第二份
kp.editor.insertFromMimeData(mime)
app.processEvents()
assert len(list((KB / "src").glob("*.png"))) == 1
kp.save()
app.processEvents()
print("粘贴图片落盘 src/: ok", pasted[-1])

# 复选框：`- [ ]` 可点击切换，纯文本逻辑先在这里锁死
assert task_box_at("- [ ] 待办", 3) == 3
assert task_box_at("- [x] 待办", 2) == 3
assert task_box_at("1. [ ] 编号", 4) == 4
assert task_box_at("- [ ] 待办", 12) is None
assert task_box_at("- 普通列表", 3) is None
print("复选框命中判定: ok")

# 阅读位置：切走再切回，光标回到离开时的位置
outline_file = KB / "项目" / "大纲.md"
outline_file.write_text(
    "# 总览\n\n开场段落。\n\n## 方法\n\n方法正文。\n\n### 细节\n\n细节正文。\n",
    encoding="utf-8",
)
kp.open_file(outline_file)
app.processEvents()
assert kp.outline_btn.isVisibleTo(window)
kp.document.toggle_outline()
app.processEvents()
assert kp.text_view.outline_visible()
assert kp.text_view.outline.count() == 3, kp.text_view.outline.count()
third = kp.text_view.outline.item(2)
kp.text_view._jump_to_heading(third)
assert "细节" in kp.editor.textCursor().block().text()
cursor = kp.editor.textCursor()
cursor.setPosition(kp.editor.toPlainText().index("方法正文"))
kp.editor.setTextCursor(cursor)
kp.document.capture_current_position()
saved_cursor = kp.editor.textCursor().position()
kp.open_file(KB / "读书笔记.md")
app.processEvents()
# 文字类视图保留一点上边距，正文不贴着标题栏
assert kp.document.editor_page.layout().contentsMargins().top() > 0
kp.open_file(outline_file)
app.processEvents()
assert kp.editor.textCursor().position() == saved_cursor
print("阅读位置 / Markdown 大纲: ok")

# 非 Markdown：预览 / 大纲在标题栏上各自收起，只留收藏，动作区随之收窄
wide = kp.document.actions.sizeHint().width()
kp.open_file(KB / "想法碎片.txt")
app.processEvents()
assert kp.document.favorite_btn.isVisibleTo(window)
assert kp.document.preview_btn.isHidden()
assert kp.document.outline_btn.isHidden()
assert kp.document.actions.sizeHint().width() < wide
print("非 Markdown 动作区: ok", wide, "->", kp.document.actions.sizeHint().width())

# 外部变化：干净文档自动重读，有改动时暂停保存并标记冲突
external = KB / "外部.md"
external.write_text("# 外部\n\n版本 A\n", encoding="utf-8")
kp.open_file(external)
app.processEvents()
external.write_text("# 外部\n\n版本 B\n", encoding="utf-8")
kp._on_external_file(external)
app.processEvents()
assert "版本 B" in kp.editor.toPlainText()
kp.editor.setPlainText(kp.editor.toPlainText() + "\n本地改动\n")
app.processEvents()
assert kp.dirty
external.write_text("# 外部\n\n版本 C\n", encoding="utf-8")
kp._on_external_file(external)
assert kp.document.external_conflict
assert "版本 C" not in kp.editor.toPlainText()
# 丢弃本地改动，避免后续打开文件时触发覆盖确认
kp.document._external_conflict = False
kp.text_view._saved_text = kp.editor.toPlainText()
kp.text_view._dirty = False
kp.document.dirty = False

new_note = KB / "项目" / "外部新增.md"
new_note.write_text("# 新增\n", encoding="utf-8")
kp._on_external_directory(KB / "项目")
app.processEvents()
folder = kp.sidebar._find_loaded(KB / "项目")
assert folder is not None
assert any(folder.child(index).text(0) == "外部新增.md" for index in range(folder.childCount()))
print("外部文件 / 目录变化: ok")

# 大目录分页：先 250 项 + 加载更多，点击后补齐
big_root = tmp / "big"
big_root.mkdir()
for index in range(260):
    (big_root / f"文档{index:03d}.md").write_text("# x\n", encoding="utf-8")
probe = type(kp.sidebar)()
probe.reload(big_root)
assert probe.tree.topLevelItemCount() == 251, probe.tree.topLevelItemCount()
more = probe.tree.topLevelItem(250)
assert more.data(0, ROLE_KIND) == "load_more"
assert "加载更多" in more.text(0)
probe._on_item_clicked(more, 0)
assert probe.tree.topLevelItemCount() == 260
probe.deleteLater()
print("大目录懒加载 / 加载更多: ok")

window.close()
finish("知识库页与编辑通过: " + str(tmp))
