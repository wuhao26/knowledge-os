"""PDF 阅读：QtPdf 渲染，单页模式 + 翻页 / 缩放 / 适应窗口。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Signal
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ..design.tokens import SPACE_XS
from ..design.widgets import hint_label, tool_button
from .base import FormatView

ERROR_TEXT = {
    QPdfDocument.Error.FileNotFound: "文件不存在",
    QPdfDocument.Error.InvalidFileFormat: "不是有效的 PDF，或文件已损坏",
    QPdfDocument.Error.IncorrectPassword: "PDF 有密码保护，暂不支持",
    QPdfDocument.Error.UnsupportedSecurityScheme: "PDF 的加密方式不受支持",
    QPdfDocument.Error.DataNotYetAvailable: "PDF 数据尚未就绪",
    QPdfDocument.Error.Unknown: "PDF 解析失败",
}


class PdfView(FormatView, QWidget):
    modified = Signal()

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.path: Path | None = None

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(SPACE_XS)

        # 顶部工具条，参考 Edge / Adobe Reader：左边页码，右边翻页与缩放
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(2)
        self.page_label = hint_label(self)
        bar.addWidget(self.page_label, 1)

        self.prev_btn = self._button("‹", "上一页", lambda: self._step(-1))
        self.next_btn = self._button("›", "下一页", lambda: self._step(1))
        self.zoom_out_btn = self._button("－", "缩小", lambda: self._zoom(1 / 1.15))
        self.zoom_in_btn = self._button("＋", "放大", lambda: self._zoom(1.15))
        self.fit_btn = self._button("适应", "适应窗口", self._fit)
        for btn in (
            self.prev_btn,
            self.next_btn,
            self.zoom_out_btn,
            self.zoom_in_btn,
            self.fit_btn,
        ):
            bar.addWidget(btn)
        box.addLayout(bar)

        self.doc = QPdfDocument(self)
        self.view = QPdfView(self)
        self.view.setDocument(self.doc)
        self.view.setPageMode(QPdfView.PageMode.SinglePage)
        self.view.setFrameShape(QFrame.NoFrame)
        self.view.setObjectName("pdfView")
        box.addWidget(self.view, 1)

        self.view.pageNavigator().currentPageChanged.connect(self._sync_label)

    def _button(self, text: str, tip: str, slot):
        btn = tool_button(self, text, tip)
        btn.setFixedSize(28, 28)
        btn.clicked.connect(slot)
        return btn

    def open_path(self, path: Path) -> tuple[bool, str]:
        self.path = path
        self.doc.close()
        error = self.doc.load(str(path))
        if error != QPdfDocument.Error.None_:
            return False, ERROR_TEXT.get(error, "PDF 无法打开")
        pages = self.doc.pageCount()
        if pages <= 0:
            return False, "PDF 没有可显示的页面"
        self.view.setDocument(self.doc)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self.view.pageNavigator().jump(0, QPointF())
        self._sync_label(0)
        return True, ""

    def _sync_label(self, page: int) -> None:
        pages = max(1, self.doc.pageCount())
        self.page_label.setText(f"PDF · 第 {page + 1} / {pages} 页")
        self.prev_btn.setEnabled(page > 0)
        self.next_btn.setEnabled(page < pages - 1)

    def _step(self, delta: int) -> None:
        pages = self.doc.pageCount()
        if not pages:
            return
        page = max(0, min(pages - 1, self.view.pageNavigator().currentPage() + delta))
        self.view.pageNavigator().jump(page, QPointF())

    def _zoom(self, factor: float) -> None:
        self.view.setZoomMode(QPdfView.ZoomMode.Custom)
        self.view.setZoomFactor(max(0.2, min(8.0, self.view.zoomFactor() * factor)))

    def _fit(self) -> None:
        self.view.setZoomMode(QPdfView.ZoomMode.FitInView)

    def apply_theme(self) -> None:
        """页面区与页码都由 QtPdf 与系统调色板着色，没有要重算的颜色。"""

    def save(self) -> tuple[bool, str]:
        return False, "只读阅读，不支持保存"

    def is_dirty(self) -> bool:
        return False


__all__ = ["PdfView"]
