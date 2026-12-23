"""代码文件视图：行号、语法高亮、自动缩进与括号配对。

语言表与词法在 `knowledge_os.syntax`（只依赖标准库，Markdown 预览以后也能复用）；这里只管 Qt：
浅色 / 深色两套配色见 `code_theme`。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QFont,
    QFontMetricsF,
    QPainter,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QPlainTextEdit,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..design.tokens import CODE_PT, MONO_FONT_FAMILIES, SPACE_XS
from ..design.widgets import hint_label
from ..services import knowledge
from ..syntax import KEYWORDS, LANGS, language_for, tokenize_line
from .base import FormatView
from .code_theme import code_colors
from .text_search import SearchController

# 超过这个体积 / 行数就只读打开，避免高亮和排版把界面拖死
MAX_EDIT_BYTES = 2 * 1024 * 1024
MAX_EDIT_LINES = 50000
INDENT = "    "


class CodeHighlighter(QSyntaxHighlighter):
    def __init__(self, document, lang: str):
        super().__init__(document)
        self.lang = lang
        self._refresh()

    def _refresh(self) -> None:
        colors = code_colors()
        self._formats: dict[str, QTextCharFormat] = {}

        def make(name: str, *, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            fmt = QTextCharFormat()
            fmt.setForeground(colors[name])
            if bold:
                fmt.setFontWeight(QFont.Bold)
            if italic:
                fmt.setFontItalic(True)
            return fmt

        self._formats["keyword"] = make("keyword")
        self._formats["string"] = make("string")
        self._formats["number"] = make("number")
        self._formats["annotation"] = make("annotation")
        self._formats["type"] = make("type", bold=True)
        self._formats["function"] = make("function")
        self._formats["comment"] = make("comment", italic=True)

    def refresh(self) -> None:
        self._refresh()
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        state = self.previousBlockState()
        if state is None or state < 0:
            state = 0
        spans, end_state = tokenize_line(self.lang, text, state)
        for start, end, kind in spans:
            fmt = self._formats.get(kind)
            if fmt is not None:
                self.setFormat(start, end - start, fmt)
        self.setCurrentBlockState(end_state)


class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.gutter_width(), 0)

    def paintEvent(self, event) -> None:
        self._editor.paint_gutter(event)


class CodeEditor(QPlainTextEdit):
    PAIRS = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
    CLOSERS = ")]}"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self._gutter = _LineNumberArea(self)
        self._search_sels: list = []
        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_gutter)
        self.cursorPositionChanged.connect(self._apply_selections)
        self._update_gutter_width()

    # ---------- 行号槽 ----------
    def gutter_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 18 + int(QFontMetricsF(self.font()).horizontalAdvance("9") * digits)

    def _update_gutter_width(self, *_args) -> None:
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def _update_gutter(self, rect: QRect, dy: int) -> None:
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_gutter_width()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def paint_gutter(self, event) -> None:
        colors = code_colors()
        painter = QPainter(self._gutter)
        painter.fillRect(event.rect(), colors["gutter_bg"])
        painter.setPen(colors["gutter_border"])
        painter.drawLine(
            self._gutter.width() - 1,
            event.rect().top(),
            self._gutter.width() - 1,
            event.rect().bottom(),
        )
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.setPen(colors["gutter_text"])
                painter.setFont(self.font())
                painter.drawText(
                    0,
                    int(top),
                    self._gutter.width() - 8,
                    int(bottom - top),
                    Qt.AlignRight | Qt.AlignVCenter,
                    str(number + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            number += 1

    # ---------- 当前行 / 搜索高亮 ----------
    def set_search_selections(self, selections) -> None:
        self._search_sels = list(selections)
        self._apply_selections()

    def _apply_selections(self) -> None:
        selections = []
        if not self.isReadOnly():
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(code_colors()["current_line"])
            selection.format.setProperty(QTextFormat.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            selections.append(selection)
        selections.extend(self._search_sels)
        self.setExtraSelections(selections)

    def refresh_colors(self) -> None:
        """深浅色切换后重刷：编辑区样式、行号槽、当前行块。"""
        self._gutter.update()
        self._apply_selections()
        self.viewport().update()

    # ---------- 键盘 ----------
    def keyPressEvent(self, event) -> None:
        if self._handle_key(event):
            return
        super().keyPressEvent(event)

    def _handle_key(self, event) -> bool:
        key, mods = event.key(), event.modifiers()
        if mods == Qt.ControlModifier and key == Qt.Key_G:
            self.goto_line()
            return True
        if self.isReadOnly() or mods not in (Qt.NoModifier, Qt.ShiftModifier):
            return False
        if key in (Qt.Key_Return, Qt.Key_Enter):
            return self._newline_with_indent()
        if key == Qt.Key_Backspace:
            return self._backspace_pair()
        text = event.text()
        if len(text) != 1:
            return False
        if text in self.PAIRS:
            return self._auto_pair(text)
        if text in self.CLOSERS:
            self._dedent_before_close()
            return False
        return False

    def _newline_with_indent(self) -> bool:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False
        line = cursor.block().text()
        indent = line[: len(line) - len(line.lstrip())]
        stripped = line.rstrip()
        extra = INDENT if stripped.endswith(("{", "(", "[", ":")) else ""
        cursor.beginEditBlock()
        cursor.insertText("\n" + indent + extra)
        cursor.endEditBlock()
        return True

    def _auto_pair(self, opener: str) -> bool:
        closer = self.PAIRS[opener]
        cursor = self.textCursor()
        if cursor.hasSelection():
            inner = cursor.selectedText()
            if "\u2029" in inner:
                return False
            cursor.insertText(opener + inner + closer)
            return True
        document = self.document()
        position = cursor.position()
        before = document.characterAt(position - 1) if position > 0 else ""
        after = document.characterAt(position)
        if after == closer:
            # 已经有配对的右半边，再敲一次就跨过去，不再补一层
            cursor.movePosition(QTextCursor.Right)
            self.setTextCursor(cursor)
            return True
        if opener in "\"'" and (after.isalnum() or before.isalnum()):
            return False
        cursor.beginEditBlock()
        cursor.insertText(opener + closer)
        cursor.endEditBlock()
        cursor.movePosition(QTextCursor.Left)
        self.setTextCursor(cursor)
        return True

    def _backspace_pair(self) -> bool:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False
        document = self.document()
        position = cursor.position()
        if position <= 0:
            return False
        before = document.characterAt(position - 1)
        after = document.characterAt(position)
        if before in self.PAIRS and self.PAIRS[before] == after:
            cursor.beginEditBlock()
            cursor.deletePreviousChar()
            cursor.deleteChar()
            cursor.endEditBlock()
            self.setTextCursor(cursor)
            return True
        return False

    def _dedent_before_close(self) -> None:
        """行首只剩缩进时敲右括号，先把缩进退一级。"""
        cursor = self.textCursor()
        if cursor.hasSelection():
            return
        line = cursor.block().text()
        if line.strip() or len(line) < len(INDENT):
            return
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.StartOfBlock)
        cursor.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, len(INDENT))
        cursor.removeSelectedText()
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def goto_line(self) -> None:
        total = max(1, self.blockCount())
        current = self.textCursor().blockNumber() + 1
        number, ok = QInputDialog.getInt(
            self, "跳转到行", f"行号（1–{total}）：", current, 1, total
        )
        if not ok:
            return
        block = self.document().findBlockByNumber(number - 1)
        if not block.isValid():
            return
        cursor = QTextCursor(block)
        self.setTextCursor(cursor)
        self.centerCursor()


class CodeView(FormatView, QWidget):
    modified = Signal()

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.path: Path | None = None
        self.lang = "Text"
        self._saved_text = ""
        self._newline = "\n"
        self._dirty = False
        self._read_only = False

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)

        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        self.editor = CodeEditor(self)
        line.addWidget(self.editor, 1)
        box.addLayout(line, 1)

        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(SPACE_XS)
        self.info = hint_label(self)
        bar.addWidget(self.info, 1)
        box.addLayout(bar)

        self.search = SearchController(self)
        self.highlighter = CodeHighlighter(self.editor.document(), self.lang)
        self.editor.textChanged.connect(self._on_changed)
        self.editor.cursorPositionChanged.connect(self._sync_info)
        self._apply_style()

    def _apply_style(self) -> None:
        colors = code_colors()
        font = QFont()
        font.setFamilies(MONO_FONT_FAMILIES)
        font.setPointSizeF(CODE_PT)
        font.setStyleHint(QFont.Monospace)
        self._font = font
        self.editor.setFont(font)
        self.editor.setTabStopDistance(QFontMetricsF(font).horizontalAdvance(" ") * 4)
        self.editor.setStyleSheet(
            f"QPlainTextEdit{{background:{colors['bg'].name()}; color:{colors['text'].name()};"
            f" border:none; selection-background-color:{colors['selection'].name()};"
            " padding:8px 12px 8px 0;}"
        )
        self.info.setStyleSheet(f"color:{colors['gutter_text'].name()};")
        self.editor._apply_selections()

    # ---------- 接口 ----------
    def open_path(self, path: Path) -> tuple[bool, str]:
        try:
            text, self._newline = knowledge.read_text_info(path)
        except OSError as exc:
            return False, str(exc)
        self.path = path
        self.lang = language_for(path)
        self._saved_text = text
        self._dirty = False
        self._read_only = self._too_big(path, text)
        self.editor.blockSignals(True)
        self.editor.setPlainText(text)
        self.editor.blockSignals(False)
        self.editor.setReadOnly(self._read_only)
        self.editor.moveCursor(QTextCursor.Start)
        self.highlighter.lang = self.lang
        self.highlighter.refresh()
        self.search.close()
        self._sync_info()
        return True, ""

    @staticmethod
    def _too_big(path: Path, text: str) -> bool:
        try:
            if path.stat().st_size > MAX_EDIT_BYTES:
                return True
        except OSError:
            pass
        return text.count("\n") + 1 > MAX_EDIT_LINES

    def read_only(self) -> bool:
        return self._read_only

    def save(self) -> tuple[bool, str]:
        if self.path is None:
            return False, "没有打开的文件"
        if self._read_only:
            return True, ""
        try:
            knowledge.write_text(self.path, self.editor.toPlainText(), self._newline)
        except OSError as exc:
            return False, str(exc)
        self._saved_text = self.editor.toPlainText()
        self._dirty = False
        return True, ""

    def is_dirty(self) -> bool:
        return self._dirty

    def reveal_search(self, keyword: str, line: int = 0) -> None:
        self.search.start(keyword, line)

    def _on_changed(self) -> None:
        changed = self.editor.toPlainText() != self._saved_text
        if changed != self._dirty:
            self._dirty = changed
        self._sync_info()
        self.modified.emit()

    def _sync_info(self) -> None:
        text = self.editor.toPlainText()
        lines = text.count("\n") + 1 if text else 1
        cursor = self.editor.textCursor()
        row = cursor.blockNumber() + 1
        col = cursor.positionInBlock() + 1
        suffix = " · 只读（文件较大）" if self._read_only else ""
        self.info.setText(f"{self.lang} · {lines} 行 · 光标 {row}:{col} · UTF-8{suffix}")

    def apply_theme(self) -> None:
        self._apply_style()
        self.highlighter.refresh()
        self.editor.refresh_colors()


__all__ = [
    "CodeView",
    "CodeEditor",
    "CodeHighlighter",
    "LANGS",
    "KEYWORDS",
    "MAX_EDIT_BYTES",
    "MAX_EDIT_LINES",
    "tokenize_line",
]
