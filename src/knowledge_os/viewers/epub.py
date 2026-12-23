"""EPUB 阅读视图：章节下拉 + 正文，章节列表来自 parsers.epub。"""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PySide6.QtCore import QTemporaryDir, QUrl, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..design.tokens import SPACE_S, SPACE_XS
from ..design.widgets import hint_label
from ..parsers.epub import parse_epub
from .base import FormatView


class EpubView(FormatView, QWidget):
    modified = Signal()

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName("epubView")
        self.path: Path | None = None
        self._temp: QTemporaryDir | None = None
        self._chapters: list[tuple[str, Path]] = []

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)

        # 左侧章节目录 + 右侧正文，接近 Apple Books / Calibre 的阅读布局
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(SPACE_S)
        self.chapter_list = QListWidget(self)
        self.chapter_list.setObjectName("epubChapters")
        self.chapter_list.setFixedWidth(210)
        self.chapter_list.currentRowChanged.connect(self._load_chapter)
        body.addWidget(self.chapter_list)

        self.browser = QTextBrowser(self)
        self.browser.setObjectName("epubBrowser")
        self.browser.setOpenExternalLinks(True)
        self.browser.setFrameShape(QTextBrowser.NoFrame)
        body.addWidget(self.browser, 1)
        box.addLayout(body, 1)

        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(SPACE_XS)
        self.info = hint_label(self)
        bar.addWidget(self.info, 1)
        box.addLayout(bar)
        self._apply_style()

    def _apply_style(self) -> None:
        """底色、章节列表与正文纸张的规则见全局表的 `epub*` 三条。"""

    def open_path(self, path: Path) -> tuple[bool, str]:
        self.path = path
        temp = QTemporaryDir()
        if not temp.isValid():
            return False, "无法创建临时目录"
        self._temp = temp
        try:
            self._chapters = parse_epub(path, Path(temp.path()))
        except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError) as exc:
            if isinstance(exc, zipfile.BadZipFile):
                return False, "EPUB 文件已损坏，或不是有效的 .epub 文档"
            return False, f"EPUB 解析失败：{exc}"
        self.chapter_list.blockSignals(True)
        self.chapter_list.clear()
        for title, _file in self._chapters:
            self.chapter_list.addItem(QListWidgetItem(title))
        self.chapter_list.blockSignals(False)
        self.chapter_list.setCurrentRow(0)
        self._load_chapter(0)
        return True, ""

    def _load_chapter(self, index: int) -> None:
        if not (0 <= index < len(self._chapters)):
            return
        title, file = self._chapters[index]
        self.browser.setSource(QUrl.fromLocalFile(str(file)))
        self.info.setText(f"EPUB · {index + 1}/{len(self._chapters)} · {title}")

    def save(self) -> tuple[bool, str]:
        return False, "只读阅读，不支持保存"

    def is_dirty(self) -> bool:
        return False

    def apply_theme(self) -> None:
        self._apply_style()
        index = self.chapter_list.currentRow()
        if index >= 0:
            self._load_chapter(index)
