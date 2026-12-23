"""Markdown 原文编辑器：等宽字体直接显示源码，只给语法符号上一层轻色。

不做所见即所得：标题不放大、语法符号不隐藏、列表不打圆点、表格不画框、
图片不渲染，屏幕上就是文件里的原文。着色只改前景色/字重，不改字号与间距。
着色规则在兄弟模块 `source_highlight.py`，这里只管交互。
"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QTextEdit

from ..design.tokens import DOC_PT, MONO_FONT_FAMILIES
from . import attachments, source_edit_actions as actions
from .source_highlight import SourceHighlighter
from .theme import palette

BODY_PT = DOC_PT
DOC_MARGIN = 24.0
TAB_SPACES = 4

_TASK_BOX = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)(\[([ xX])\])")
_BARE_URL = re.compile(r"^https?://\S{4,}$")
_WIKI = re.compile(r"\[\[([^\]]+)\]\]")


def wiki_target_at(text: str, offset: int) -> str | None:
    """行内偏移落在 `[[...]]` 上时返回目标名，`[[目标|显示]]` 取竖线前那段。"""
    for match in _WIKI.finditer(text):
        if match.start() <= offset <= match.end():
            target = match.group(1).split("|", 1)[0].strip()
            return target or None
    return None


def task_box_at(text: str, offset: int) -> int | None:
    """点在 `- [ ]` 的方括号上时，返回内层那个字符的 offset；否则 None。

    左右各放宽一个字符，点边框也能切；但不会误伤同一行的正文。
    """
    match = _TASK_BOX.match(text)
    if not match:
        return None
    inner = match.start(3)
    if inner - 1 <= offset <= inner + 1:
        return inner
    return None


class SourceEdit(QTextEdit):
    """纯文本编辑器：内容就是磁盘上的原文，顶多多几笔颜色。"""

    wikiRequested = Signal(str)
    attachmentSaved = Signal(str)
    attachmentFailed = Signal(str)
    # (行, 列, 总字数, 选中字数)，都从 1 开始数行/列
    cursorMoved = Signal(int, int, int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setLineWrapMode(QTextEdit.WidgetWidth)
        self.setTabChangesFocus(False)
        # 粘贴图片的落点：note_path 用来算相对路径，attachment_root 是知识库根
        self.note_path: Path | None = None
        self.attachment_root: Path | None = None
        self.highlighter = SourceHighlighter(self.document())
        # 当前行底色 + 搜索高亮共存：搜索高亮由 SearchController 塞进来，这里合并后一起设
        self._search_sels: list = []
        self._line_color: QColor | None = None
        self.cursorPositionChanged.connect(self._apply_selections)
        self.cursorPositionChanged.connect(self._emit_cursor)
        self.refresh()

    def setPlainText(self, text: str) -> None:
        super().setPlainText(text)
        self._sync_tab_stop()

    def _sync_tab_stop(self) -> None:
        metrics = self.fontMetrics()
        self.setTabStopDistance(metrics.horizontalAdvance(" ") * TAB_SPACES)

    def _wiki_at(self, pos: QPoint) -> str | None:
        cursor = self.cursorForPosition(pos)
        if not cursor.block().isValid():
            return None
        return wiki_target_at(cursor.block().text(), cursor.positionInBlock())

    def mouseReleaseEvent(self, event) -> None:
        if event.modifiers() & Qt.ControlModifier:
            target = self._wiki_at(event.position().toPoint())
            if target:
                self.wikiRequested.emit(target)
                return
        super().mouseReleaseEvent(event)

    # ---------- 粘贴 / 拖放 ----------
    def insertFromMimeData(self, source) -> None:
        if self._paste_image(source):
            return
        if self._paste_link(source):
            return
        super().insertFromMimeData(source)

    def dropEvent(self, event) -> None:
        """拖进来的图片走和粘贴同一条路，别落成一串本地路径文本。"""
        if self._paste_image(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def _attachment_root(self) -> Path | None:
        """图片落点：知识库根优先；笔记不在库内就跟着笔记走，最后才是笔记同级。"""
        root = Path(self.attachment_root) if self.attachment_root else None
        note = Path(self.note_path) if self.note_path else None
        if root is not None and note is not None:
            try:
                note.resolve().relative_to(root.resolve())
            except (ValueError, OSError):
                # 库外笔记不往知识库里塞图，否则会生成 ../ 绕出去的路径
                return note.parent
            return root
        if root is not None:
            return root
        if note is not None:
            return note.parent
        return None

    def _dropped_images(self, source) -> list[Path]:
        if not source.hasUrls():
            return []
        found: list[Path] = []
        for url in source.urls():
            local = url.toLocalFile()
            if not local:
                continue
            path = Path(local)
            if path.suffix.lower() in attachments.IMAGE_SUFFIXES:
                found.append(path)
        return found

    def _paste_image(self, source) -> bool:
        """剪贴板或拖放进来的图片落盘到 src/，正文插入 `![截图](…)`。"""
        image = source.imageData() if source.hasImage() else None
        bitmap = image if isinstance(image, QImage) and not image.isNull() else None
        files = self._dropped_images(source)
        if bitmap is None and not files:
            return False
        root = self._attachment_root()
        if root is None:
            self.attachmentFailed.emit("图片没有保存：这份笔记不在知识库里，旁边也建不了 src/")
            return True
        inserted = False
        if bitmap is not None:
            saved = attachments.save_image(bitmap, root)
            if saved is not None:
                self._insert_image(saved)
                inserted = True
        for path in files:
            saved = attachments.save_file(path, root)
            if saved is None:
                continue
            self._insert_image(saved)
            inserted = True
        if not inserted:
            self.attachmentFailed.emit("图片没有保存：读取失败，换一张试试")
        return True

    def _paste_link(self, source) -> bool:
        """有选区时把剪贴板里的裸 URL 包成 `[选区](url)`。"""
        cursor = self.textCursor()
        if not cursor.hasSelection() or not source.hasText():
            return False
        raw = source.text().strip()
        if len(raw) > 2000 or not _BARE_URL.match(raw):
            return False
        label = cursor.selectedText().replace("\u2029", " ").strip()
        if not label:
            return False
        cursor.insertText(f"[{label}]({raw})")
        self.setTextCursor(cursor)
        return True

    def _insert_image(self, image_path: Path) -> None:
        text = self.toPlainText()
        cursor = self.textCursor()
        prefix = ""
        if cursor.position() and not text[: cursor.position()].endswith("\n"):
            prefix = "\n"
        cursor.insertText(prefix + attachments.markdown_for(self.note_path, image_path) + "\n")
        self.setTextCursor(cursor)
        self.attachmentSaved.emit(str(image_path))

    # ---------- 复选框 ----------
    def _task_box_cursor(self, point: QPoint) -> QTextCursor | None:
        cursor = self.cursorForPosition(point)
        block = cursor.block()
        if not block.isValid():
            return None
        inner = task_box_at(block.text(), cursor.positionInBlock())
        if inner is None:
            return None
        target = QTextCursor(block)
        target.setPosition(block.position() + inner)
        return target

    def _toggle_task_box(self, event) -> bool:
        if event.button() != Qt.LeftButton or event.modifiers():
            return False
        point = event.position().toPoint()
        cursor = self._task_box_cursor(point)
        if cursor is None:
            return False
        checked = cursor.block().text()[cursor.positionInBlock()].lower() == "x"
        target = QTextCursor(cursor)
        target.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, 1)
        target.insertText(" " if checked else "x")
        # 光标留在点击处，而不是跳到被改的字符后面
        self.setTextCursor(self.cursorForPosition(point))
        return True

    def mousePressEvent(self, event) -> None:
        if self._toggle_task_box(event):
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        over_box = self._task_box_cursor(event.position().toPoint()) is not None
        self.viewport().setCursor(Qt.PointingHandCursor if over_box else Qt.IBeamCursor)
        super().mouseMoveEvent(event)

    # ---------- 键盘：包裹、链接、列表续行、缩进 ----------
    def keyPressEvent(self, event) -> None:
        if self._handle_key(event):
            return
        super().keyPressEvent(event)

    def _handle_key(self, event) -> bool:
        key, mods = event.key(), event.modifiers()
        if mods == Qt.ControlModifier:
            marker = {Qt.Key_B: "**", Qt.Key_I: "*", Qt.Key_E: "`"}.get(key)
            if marker is not None:
                self._wrap(marker)
                return True
            if key == Qt.Key_K:
                self._link()
                return True
            return False
        if mods == Qt.NoModifier and key in (Qt.Key_Return, Qt.Key_Enter):
            return self._continue_line()
        if mods == Qt.NoModifier and key == Qt.Key_Tab:
            return self._change_indent(False)
        if mods == Qt.ShiftModifier and key == Qt.Key_Tab:
            return self._change_indent(True)
        return False

    def _replace_range(self, start: int, end: int, text: str, sel_start: int, sel_end: int) -> None:
        limit = self.document().characterCount()
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.KeepAnchor)
        cursor.insertText(text)
        cursor.endEditBlock()
        cursor.setPosition(max(0, min(sel_start, limit)))
        cursor.setPosition(max(0, min(sel_end, limit)), QTextCursor.KeepAnchor)
        self.setTextCursor(cursor)

    def _wrap(self, marker: str) -> None:
        cursor = self.textCursor()
        plan = actions.wrap_selection(
            self.toPlainText(), cursor.selectionStart(), cursor.selectionEnd(), marker
        )
        self._replace_range(*plan)

    def _link(self) -> None:
        cursor = self.textCursor()
        clipboard = QApplication.clipboard()
        url = clipboard.text().strip() if clipboard is not None else ""
        if not _BARE_URL.match(url):
            url = ""
        plan = actions.link_selection(
            self.toPlainText(), cursor.selectionStart(), cursor.selectionEnd(), url
        )
        self._replace_range(*plan)

    def _continue_line(self) -> bool:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False
        text = cursor.block().text()
        if cursor.positionInBlock() != len(text):
            return False
        prefix = actions.continue_list(text)
        if prefix is not None:
            # 换行和前缀放进同一个编辑块，撤销时一起回退
            cursor.beginEditBlock()
            cursor.insertText("\n" + prefix)
            cursor.endEditBlock()
            return True
        if not actions.is_list_item(text):
            return False
        # 空列表项再回车：清掉这行的符号，退出列表
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.StartOfBlock)
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        cursor.removeSelectedText()
        cursor.endEditBlock()
        return True

    def _change_indent(self, outdent: bool) -> bool:
        cursor = self.textCursor()
        doc = self.document()
        first_block = doc.findBlock(cursor.selectionStart())
        if not first_block.isValid():
            return False
        last_block = doc.findBlock(max(first_block.position(), cursor.selectionEnd() - 1))
        if not last_block.isValid():
            return False
        first = first_block.position()
        last = last_block.position() + last_block.length() - 1
        span = self.toPlainText()[first:last]
        changed = actions.indent_block(span, outdent)
        if changed == span:
            return False
        sel_start = cursor.selectionStart() - first
        sel_end = cursor.selectionEnd() - first
        shift_first = len(changed.split("\n")[0]) - len(span.split("\n")[0])
        shift_total = len(changed) - len(span)
        self._replace_range(
            first, last, changed, first + sel_start + shift_first, first + sel_end + shift_total
        )
        return True

    # ---------- 光标位置 ----------
    def _emit_cursor(self) -> None:
        cursor = self.textCursor()
        selected = (
            len(cursor.selectedText().replace("\u2029", "\n")) if cursor.hasSelection() else 0
        )
        # characterCount 含块分隔符，减 1 才是正文字数；比 toPlainText() 便宜得多
        chars = max(0, self.document().characterCount() - 1)
        self.cursorMoved.emit(
            cursor.blockNumber() + 1, cursor.positionInBlock() + 1, chars, selected
        )

    def refresh_status(self) -> None:
        self._emit_cursor()

    # ---------- 当前行底色（与搜索高亮共存） ----------
    def set_search_selections(self, selections) -> None:
        self._search_sels = list(selections)
        self._apply_selections()

    def _apply_selections(self) -> None:
        sels = []
        block = self.textCursor().block()
        if block.isValid() and self._line_color is not None:
            line = QTextEdit.ExtraSelection()
            line.cursor = QTextCursor(block)
            fmt = QTextCharFormat()
            fmt.setBackground(self._line_color)
            line.format = fmt
            sels.append(line)
        sels.extend(self._search_sels)
        super().setExtraSelections(sels)

    def refresh(self) -> None:
        p = palette()
        font = QFont()
        font.setFamilies(MONO_FONT_FAMILIES)
        font.setPointSizeF(BODY_PT)
        self.setFont(font)
        self.document().setDocumentMargin(DOC_MARGIN)
        self.setObjectName("sourceEditor")
        self._line_color = QColor(p["hover"])
        self.highlighter.refresh()
        self._sync_tab_stop()
        cursor = self.textCursor()
        if cursor.hasSelection():
            self.setTextCursor(cursor)
        self._apply_selections()
        self.viewport().update()


__all__ = [
    "BODY_PT",
    "DOC_MARGIN",
    "SourceEdit",
    "SourceHighlighter",
    "task_box_at",
    "wiki_target_at",
]
