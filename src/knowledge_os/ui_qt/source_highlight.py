"""Markdown 原文的语法着色：只改前景色 / 字重，不动字号、不藏符号。

从 `ui_qt/source_edit.py` 拆出来，编辑器只剩交互（粘贴、拖放、快捷键、光标），
着色规则与正则集中在这里。
"""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from .theme import palette

# 超长单行（压缩 JSON、一行的长表格）不做着色：正则在大段文本上容易退化成慢查询
MAX_HIGHLIGHT_CHARS = 2000

_FENCE = re.compile(r"^\s*(```|~~~)(.*)$")
_HEADING = re.compile(r"^(#{1,6})(\s+.*)$")
_QUOTE = re.compile(r"^(\s*(?:>\s*)+)")
_LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])(\s+)")
_TASK = re.compile(r"^(\s*[-*+]\s+)(\[[ xX]\])")
_CODE = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
_WIKI = re.compile(r"\[\[([^\]]+)\]\]")
_BOLD = re.compile(r"(\*\*|__)(.+?)\1")
_STRIKE = re.compile(r"(~~)(.+?)\1")


class SourceHighlighter(QSyntaxHighlighter):
    """只上色，不动字号、不藏符号。"""

    def __init__(self, document):
        super().__init__(document)
        self.p = palette()
        self._build()

    def _build(self) -> None:
        p = self.p
        self.heading = self._f(QColor(p["text"]), bold=True)
        self.marker = self._f(QColor(p["muted"]))
        self.code = self._f(QColor(p["accent"]))
        self.link = self._f(QColor(p["link"]))
        self.fence = self._f(QColor(p["muted"]))
        self.strong = self._f(QColor(p["text"]), bold=True)
        self.check = self._f(QColor(p["accent"]), bold=True)

    def _f(self, color: QColor, *, bold: bool = False) -> QTextCharFormat:
        fmt = QTextCharFormat()
        fmt.setForeground(color)
        if bold:
            fmt.setFontWeight(QFont.DemiBold)
        return fmt

    def refresh(self) -> None:
        self.p = palette()
        self._build()
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        in_code = self.previousBlockState() == 1
        if _FENCE.match(text):
            self.setCurrentBlockState(0 if in_code else 1)
            self.setFormat(0, len(text), self.fence)
            return
        if in_code:
            self.setCurrentBlockState(1)
            return
        self.setCurrentBlockState(0)
        if len(text) > MAX_HIGHLIGHT_CHARS:
            return

        heading = _HEADING.match(text)
        if heading:
            start = len(heading.group(1))
            self.setFormat(0, start, self.marker)
            self.setFormat(start, len(text) - start, self.heading)
            self._inline(text, start)
            return

        quote = _QUOTE.match(text)
        if quote:
            self.setFormat(0, quote.end(1), self.marker)
            self._inline(text, quote.end(1))
            return

        listing = _LIST.match(text)
        if listing:
            self.setFormat(listing.start(2), len(listing.group(2)), self.marker)
            task = _TASK.match(text)
            if task:
                # 可点击的复选框用强调色，和普通列表符号区分
                self.setFormat(task.start(2), len(task.group(2)), self.check)
            self._inline(text, listing.end())
            return

        self._inline(text, 0)

    def _inline(self, text: str, start: int) -> None:
        for pattern in (_CODE, _WIKI):
            for match in pattern.finditer(text, start):
                self.setFormat(match.start(), match.end() - match.start(), self.code)
        for match in _LINK.finditer(text, start):
            self.setFormat(match.start(), 1, self.marker)
            self.setFormat(match.start(1), len(match.group(1)), self.link)
            self.setFormat(match.end(1), match.end() - match.end(1), self.marker)
        for pattern in (_BOLD, _STRIKE):
            for match in pattern.finditer(text, start):
                self.setFormat(match.start(), len(match.group(1)), self.marker)
                self.setFormat(match.start(2), len(match.group(2)), self.strong)
                self.setFormat(match.end() - len(match.group(1)), len(match.group(1)), self.marker)


__all__ = ["MAX_HIGHLIGHT_CHARS", "SourceHighlighter"]
