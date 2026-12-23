"""文本视图的搜索定位条：全文高亮、上一处/下一处与行号起始。"""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QPalette, QTextCursor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTextEdit

from ..design.tokens import palette
from ..design.widgets import tool_button

MAX_HITS = 2000


class SearchController:
    def __init__(self, view):
        self.view = view
        self.keyword = ""
        self.matches: list[tuple[int, int]] = []
        self.index = -1
        self._timer = QTimer(view)
        self._timer.setSingleShot(True)
        self._timer.setInterval(220)
        self._timer.timeout.connect(self.refresh)

        self.bar = QFrame(view)
        self.bar.setObjectName("searchBar")
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(6, 2, 6, 2)
        row.setSpacing(4)
        self.label = QLabel(self.bar)
        self.label.setObjectName("textSearchLabel")
        row.addWidget(self.label, 1)
        self.prev_btn = self._button("▲", "上一处", self.prev)
        self.next_btn = self._button("▼", "下一处", self.next)
        self.close_btn = self._button("×", "关闭搜索", self.close)
        for button in (self.prev_btn, self.next_btn, self.close_btn):
            row.addWidget(button)
        self.bar.hide()
        # 底色用调色板的「输入区」色（深浅色跟随系统），不写样式表
        self.bar.setAutoFillBackground(True)
        pal = self.bar.palette()
        pal.setColor(QPalette.Window, pal.color(QPalette.Base))
        self.bar.setPalette(pal)
        self.bar.setObjectName("textSearchBar")
        view.layout().insertWidget(0, self.bar)
        view.editor.textChanged.connect(self._schedule)

    def _button(self, text: str, tip: str, slot):
        button = tool_button(self.bar, text, tip)
        button.setFixedSize(26, 26)
        button.clicked.connect(slot)
        return button

    def active(self) -> bool:
        return not self.bar.isHidden() and bool(self.keyword)

    def start(self, keyword: str, line: int = 0) -> None:
        keyword = (keyword or "").strip()
        if not keyword:
            self.close()
            return
        self.keyword = keyword
        self.bar.show()
        self.refresh(line)

    def close(self) -> None:
        self.keyword = ""
        self.matches = []
        self.index = -1
        self.bar.hide()
        self._clear_highlights()

    def _schedule(self) -> None:
        if self.active():
            self._timer.start()

    def _target(self):
        return self.view.editor

    def _collect(self) -> list[tuple[int, int]]:
        if not self.keyword:
            return []
        document = self._target().document()
        found: list[tuple[int, int]] = []
        cursor = QTextCursor(document)
        cursor.movePosition(QTextCursor.Start)
        while len(found) < MAX_HITS:
            match = document.find(self.keyword, cursor)
            if match.isNull():
                break
            found.append((match.selectionStart(), match.selectionEnd()))
            cursor = match
            cursor.setPosition(match.selectionEnd())
        return found

    def refresh(self, line: int = 0) -> None:
        if not self.keyword:
            return
        self.matches = self._collect()
        self.index = 0
        if not self.matches:
            self.label.setText(f"搜索：{self.keyword} · 没有命中")
        else:
            self._show(self._nearest_line(line))
        self._update_label()
        self._highlight()

    def _nearest_line(self, line: int) -> int:
        if line <= 0 or not self.matches:
            return 0
        document = self.view.editor.document()
        block = document.findBlockByNumber(max(0, line - 1))
        if not block.isValid():
            return 0
        start = block.position()
        for index, (begin, _end) in enumerate(self.matches):
            if begin >= start:
                return index
        return 0

    def _show(self, index: int) -> None:
        if not self.matches:
            return
        self.index = max(0, min(index, len(self.matches) - 1))
        target = self._target()
        document = target.document()
        cursor = QTextCursor(document)
        begin, end = self.matches[self.index]
        cursor.setPosition(begin)
        cursor.setPosition(end, QTextCursor.KeepAnchor)
        target.setTextCursor(cursor)
        target.ensureCursorVisible()
        self._update_label()
        self._highlight()

    def _update_label(self) -> None:
        if not self.matches:
            return
        shown = self.keyword if len(self.keyword) <= 24 else self.keyword[:23] + "…"
        self.label.setText(f"搜索：{shown} · {self.index + 1}/{len(self.matches)}")

    def _highlight(self) -> None:
        target = self._target()
        colors = palette()
        normal = QColor("#FFE58F")
        current = QColor("#FFB300")
        if colors["text"].lower() < "#777777":
            normal = QColor("#66521A")
            current = QColor("#9C6B00")
        selections: list[QTextEdit.ExtraSelection] = []
        for index, (begin, end) in enumerate(self.matches):
            selection = QTextEdit.ExtraSelection()
            cursor = QTextCursor(target.document())
            cursor.setPosition(begin)
            cursor.setPosition(end, QTextCursor.KeepAnchor)
            selection.cursor = cursor
            selection.format.setBackground(current if index == self.index else normal)
            selections.append(selection)
        _apply_extra(target, selections)

    def _clear_highlights(self) -> None:
        _apply_extra(self.view.editor, [])

    def prev(self) -> None:
        if self.matches:
            self._show((self.index - 1) % len(self.matches))

    def next(self) -> None:
        if self.matches:
            self._show((self.index + 1) % len(self.matches))


def _apply_extra(target, selections: list) -> None:
    """编辑器自己还有当前行底色要画，优先让它合并；普通 QTextEdit 退回原样。"""
    merge = getattr(target, "set_search_selections", None)
    if callable(merge):
        merge(selections)
    else:
        target.setExtraSelections(selections)


__all__ = ["SearchController"]
