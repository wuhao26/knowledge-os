"""Markdown 只读预览：富文本渲染 + 主题配色 + 按标题定位。

渲染交给 `knowledge_os.parsers.markdown_html`（纯 Python，零依赖），这里只负责把 HTML
塞进 `QTextBrowser`、套上当前主题的字体与配色，并提供「滚到第 N 个标题」的接口
供编辑区调用。
"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QFont, QImageReader, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import QTextBrowser

from ..design.tokens import DOC_READ_PT, UI_FONT_FAMILIES, palette
from ..parsers.markdown_html import heading_anchor, to_html

PREVIEW_PT = DOC_READ_PT
PREVIEW_MARGIN = 28.0
LINE_HEIGHT = 1.3
# 正文栏最大宽度：窗口再宽也不让一行拉过 860px，长段落读起来不横跳
READ_MAX_WIDTH = 860


class MarkdownPreview(QTextBrowser):
    """只读预览窗格，内容随编辑区变化刷新。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("markdownPreview")
        self.setReadOnly(True)
        self.setOpenExternalLinks(True)
        self.setFrameShape(QTextBrowser.NoFrame)
        self.setLineWrapMode(QTextBrowser.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(PREVIEW_MARGIN)
        self._text = ""
        self._read_pad = PREVIEW_MARGIN
        self._base: Path | None = None
        self._pending_anchor: int | None = None
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(180)
        self._resize_timer.timeout.connect(lambda: self._render(keep_scroll=True))
        self.apply_theme()

    # ---------- 内容 ----------
    def set_source(self, text: str, base_dir: Path | None = None) -> None:
        self._text = text or ""
        self._base = base_dir
        if base_dir is not None:
            self.document().setBaseUrl(QUrl.fromLocalFile(str(base_dir)))
        self._render(keep_scroll=False)

    def text(self) -> str:
        return self._text

    def _colors(self) -> dict:
        p = palette()
        return {
            "code_bg": p["code_bg"],
            "code_fg": p["text"],
            "quote": p["muted"],
            "link": p["link"],
            "wiki": p["accent"],
            "border": p["border"],
            "muted": p["muted"],
        }

    def _render(self, keep_scroll: bool = True) -> None:
        bar = self.verticalScrollBar()
        ratio = 0.0
        if keep_scroll and bar.maximum() > 0:
            ratio = bar.value() / bar.maximum()
        p = palette()
        body = self._fit_images(to_html(self._text, self._colors(), self._base, base_pt=PREVIEW_PT))
        self.setHtml(f'<body style="color:{p["text"]};">{body}</body>')
        self._apply_line_height()
        if keep_scroll and bar.maximum() > 0:
            bar.setValue(round(ratio * bar.maximum()))

    def _apply_line_height(self, ratio: float = LINE_HEIGHT) -> None:
        """Qt 富文本的 line-height 只作用于自己那一段，逐块合并才全篇生效。"""
        fmt = QTextBlockFormat()
        fmt.setLineHeight(ratio * 100, QTextBlockFormat.ProportionalHeight.value)
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        cursor.select(QTextCursor.Document)
        cursor.mergeBlockFormat(fmt)
        cursor.endEditBlock()

    def _fit_images(self, body: str) -> str:
        """宽图按预览宽度等比缩小，避免只看到左上角一块。"""
        avail = max(200, self.viewport().width() - int(PREVIEW_MARGIN * 2))

        def fit(match: re.Match) -> str:
            src, rest = match.group(1), match.group(2)
            url = QUrl(src)
            if not url.isLocalFile():
                return match.group(0)
            reader = QImageReader(url.toLocalFile())
            size = reader.size()
            if not size.isValid() or size.width() <= avail:
                return match.group(0)
            height = max(1, round(size.height() * avail / size.width()))
            return f'<img src="{src}" width="{avail}" height="{height}"{rest}>'

        return re.sub(r'<img src="([^"]+)"([^>]*)>', fit, body)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        super().resizeEvent(event)
        self._apply_read_width()
        if self._text:
            self._resize_timer.start()

    def _apply_read_width(self) -> None:
        """宽窗口把正文收进中间一栏：左右留白随宽度变，正文不超过 READ_MAX_WIDTH。"""
        pad = max(PREVIEW_MARGIN, (self.width() - READ_MAX_WIDTH) // 2)
        if abs(pad - self._read_pad) < 1:
            return
        self._read_pad = pad
        self.setViewportMargins(int(pad), 0, int(pad), 0)

    def apply_theme(self) -> None:
        font = QFont()
        font.setFamilies(UI_FONT_FAMILIES)
        font.setPointSizeF(PREVIEW_PT)
        self.document().setDefaultFont(font)
        self._render(keep_scroll=True)

    # ---------- 定位 ----------
    def scroll_to_heading(self, index: int) -> None:
        """滚到第 index 个标题（从 1 开始，与源码标题顺序一致）。

        刚 setHtml 完文档还没排完版，此时 scrollToAnchor 找不到锚点位置会直接落到
        文末，所以统一延后一帧，等布局稳定再滚；连续调用只保留最后一次。
        """
        self._pending_anchor = index
        QTimer.singleShot(0, self._flush_anchor)

    def _flush_anchor(self) -> None:
        index = self._pending_anchor
        self._pending_anchor = None
        if index is None:
            return
        if index <= 0:
            self.verticalScrollBar().setValue(0)
            return
        self.scrollToAnchor(heading_anchor(index))

    def scroll_ratio(self, current: int, total: int) -> None:
        """没有标题可用时按比例粗定位。"""
        bar = self.verticalScrollBar()
        if total <= 0 or bar.maximum() <= 0:
            return
        bar.setValue(round(max(0, current) / total * bar.maximum()))


__all__ = ["MarkdownPreview", "PREVIEW_PT"]
