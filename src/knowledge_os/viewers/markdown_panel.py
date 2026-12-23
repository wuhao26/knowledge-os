"""Markdown 右栏：当前文档的标题大纲。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QListWidget, QListWidgetItem, QVBoxLayout

ROLE_HEADING = Qt.UserRole + 1


class MarkdownPanel(QFrame):
    headingActivated = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("outlinePanel")
        self.setMinimumWidth(190)
        self.setMaximumWidth(240)
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 8, 10, 8)
        box.setSpacing(0)
        self.outline = QListWidget(self)
        self.outline.setObjectName("markdownOutline")
        self.outline.setFrameShape(QFrame.NoFrame)
        self.outline.itemClicked.connect(self._on_heading)
        box.addWidget(self.outline, 1)
        self.apply_theme()

    def apply_theme(self) -> None:
        """底色、描边与行状态见全局表的 `#outlinePanel` / `#markdownOutline`。"""

    def set_outline(self, headings: list[tuple[int, str, int]]) -> None:
        self.outline.clear()
        if not headings:
            self._empty("没有标题")
            return
        for index, (level, title, line) in enumerate(headings):
            item = QListWidgetItem("    " * min(max(level - 1, 0), 4) + title)
            item.setData(ROLE_HEADING, (index, line))
            item.setToolTip(f"H{level} · 第 {line + 1} 行")
            self.outline.addItem(item)

    def _empty(self, text: str) -> None:
        item = QListWidgetItem(text)
        item.setFlags(Qt.NoItemFlags)
        self.outline.addItem(item)

    def _on_heading(self, item) -> None:
        payload = item.data(ROLE_HEADING)
        if payload:
            self.headingActivated.emit(payload[0], payload[1])


__all__ = ["MarkdownPanel"]
