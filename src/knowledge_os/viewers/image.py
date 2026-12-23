"""图片预览：第三栏内嵌显示 png / jpg / jpeg / bmp / webp / gif / svg。

纯本地 Qt 绘制，不依赖第三方库：滚轮以光标为中心缩放，左键拖动平移，
双击在「适应窗口 / 原始尺寸」之间切换。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import (
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from ..design.tokens import SPACE_S, SPACE_XS, palette
from ..design.widgets import hint_label, tool_button
from .base import FormatView

MIN_SCALE = 0.08
MAX_SCALE = 8.0


class _Canvas(QGraphicsView):
    """QGraphicsView 只负责缩放、平移和平滑渲染。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._item: QGraphicsPixmapItem | None = None
        self._scale = 1.0
        self._fit_on_resize = True

        self.setFrameShape(QGraphicsView.NoFrame)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setResizeAnchor(QGraphicsView.NoAnchor)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setBackgroundBrush(QColor(palette()["board"]))

    # ---------- 载入 ----------
    def set_pixmap(self, pixmap: QPixmap) -> None:
        self._scene.clear()
        self._item = self._scene.addPixmap(pixmap)
        self._scene.setSceneRect(QRectF(pixmap.rect()))
        self._fit_on_resize = True
        self.fit()

    def has_image(self) -> bool:
        return self._item is not None

    # ---------- 缩放 ----------
    def fit(self) -> None:
        if self._item is None:
            return
        rect = self._item.boundingRect()
        if rect.width() <= 0 or rect.height() <= 0:
            return
        avail_w = max(1, self.viewport().width() - 2 * SPACE_S)
        avail_h = max(1, self.viewport().height() - 2 * SPACE_S)
        scale = min(avail_w / rect.width(), avail_h / rect.height())
        # 小图不放大，避免糊成马赛克
        scale = min(scale, 1.0)
        self._apply_scale(max(scale, MIN_SCALE))
        self.centerOn(rect.center())

    def actual_size(self) -> None:
        self._apply_scale(1.0)
        self.centerOn(self._item.boundingRect().center())

    def _apply_scale(self, scale: float) -> None:
        self._scale = scale
        self.resetTransform()
        self.scale(scale, scale)

    def zoom_by(self, factor: float, anchor: QPoint | None = None) -> None:
        if self._item is None:
            return
        target = min(MAX_SCALE, max(MIN_SCALE, self._scale * factor))
        if abs(target - self._scale) < 1e-6:
            return
        anchor_point = anchor or self.viewport().rect().center()
        before = self.mapToScene(anchor_point)
        self._apply_scale(target)
        after = self.mapToScene(anchor_point)
        delta = after - before
        self.translate(delta.x(), delta.y())

    def wheelEvent(self, event) -> None:
        step = event.angleDelta().y()
        if step == 0:
            super().wheelEvent(event)
            return
        self.zoom_by(1.15 if step > 0 else 1 / 1.15, event.position().toPoint())
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._item is not None:
            if self._scale >= 0.999:
                self.fit()
            else:
                self.actual_size()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._fit_on_resize:
            self.fit()
        self._fit_on_resize = self._item is None


class ImageView(FormatView, QWidget):
    """图片页：画布 + 底部一行缩放控件。"""

    modified = Signal()

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(SPACE_XS)

        self.canvas = _Canvas(self)
        box.addWidget(self.canvas, 1)

        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(2)
        self.info = hint_label(self)
        bar.addWidget(self.info, 1)

        self.zoom_out_btn = tool_button(self, "－", "缩小")
        self.zoom_out_btn.setFixedSize(28, 28)
        self.zoom_out_btn.clicked.connect(lambda: self.canvas.zoom_by(1 / 1.2))
        bar.addWidget(self.zoom_out_btn)

        self.zoom_in_btn = tool_button(self, "＋", "放大")
        self.zoom_in_btn.setFixedSize(28, 28)
        self.zoom_in_btn.clicked.connect(lambda: self.canvas.zoom_by(1.2))
        bar.addWidget(self.zoom_in_btn)

        self.fit_btn = tool_button(self, "适应", "适应窗口（双击画布可切换）")
        self.fit_btn.setFixedSize(28, 28)
        self.fit_btn.clicked.connect(self.canvas.fit)
        bar.addWidget(self.fit_btn)
        box.addLayout(bar)

    def load(self, path: Path) -> bool:
        self.canvas.setBackgroundBrush(QColor(palette()["board"]))
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            self.info.setText("读不了这张图：文件已损坏或不是支持的图片格式")
            return False
        pixmap = QPixmap.fromImage(image)
        self.canvas.set_pixmap(pixmap)
        self.info.setText(f"{pixmap.width()} × {pixmap.height()} px")
        return True

    def clear(self) -> None:
        self.canvas.set_pixmap(QPixmap())
        self.info.setText("")

    # ---------- 接口 ----------
    def open_path(self, path: Path) -> tuple[bool, str]:
        ok = self.load(path)
        return ok, "" if ok else self.info.text()

    def save(self) -> tuple[bool, str]:
        return False, "图片只读预览，不支持保存"

    def is_dirty(self) -> bool:
        return False


__all__ = ["ImageView"]
