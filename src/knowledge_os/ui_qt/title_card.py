"""工具条上的当前文件卡片：文件图标 + 文件名 + 未保存圆点 + 关闭按钮。

卡片自身不带底色，关闭按钮平时藏起来，鼠标移到卡片上才出现。
图标取系统关联图标（与资源管理器里看到的一致）。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

from ..design.widgets import file_icon
from .common import clip

ICON_SIZE = 14


class TitleFileCard(QWidget):
    """文件胶囊：文件图标 + 文件名 + 未保存圆点，悬停时才露出关闭。"""

    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("titleFileCard")
        self.setFixedHeight(26)
        self.setMaximumWidth(320)
        self._path: Path | None = None

        row = QHBoxLayout(self)
        row.setContentsMargins(4, 0, 0, 0)
        row.setSpacing(6)

        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(ICON_SIZE, ICON_SIZE)
        row.addWidget(self.icon_label, 0, Qt.AlignVCenter)

        self.name_label = QLabel(self)
        self.name_label.setObjectName("titleCardName")
        row.addWidget(self.name_label, 1, Qt.AlignVCenter)

        self.dot = QLabel("●", self)
        self.dot.setObjectName("titleCardDot")
        self.dot.setFixedWidth(8)
        self.dot.setForegroundRole(self.name_label.foregroundRole())
        self.dot.setToolTip("有未保存的改动")
        self.dot.hide()
        row.addWidget(self.dot, 0, Qt.AlignVCenter)

        self.close_btn = QToolButton(self)
        self.close_btn.setText("×")
        self.close_btn.setAutoRaise(True)
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip("关闭当前文件")
        self.close_btn.clicked.connect(self.closed)
        # 藏起来也不让出位置，避免悬停时卡片宽度一跳一跳
        policy = self.close_btn.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.close_btn.setSizePolicy(policy)
        self.close_btn.hide()
        row.addWidget(self.close_btn, 0, Qt.AlignVCenter)

        # 鼠标进到任何一个子控件都算还在卡片上，所以子控件一起装过滤器
        for widget in (self, self.icon_label, self.name_label, self.dot, self.close_btn):
            widget.installEventFilter(self)

        # 卡片在工具条里是一个 QWidgetAction：显隐由窗口切 action，不在这里 hide()
        # （控件一旦 hide()，包着它的 action 会跟着变不可见，再 show() 也回不来）

    # ---------- 内容 ----------
    def set_file(self, path: Path | None) -> None:
        if path is None:
            self._path = None
            self.name_label.setText("")
            self.icon_label.clear()
            self.dot.hide()
            self._set_hover(False)
            return
        self._path = Path(path)
        self.name_label.setText(clip(self._path.name, 26))
        self.icon_label.setPixmap(file_icon(self._path).pixmap(QSize(ICON_SIZE, ICON_SIZE)))
        self.dot.hide()
        self._set_hover(False)

    def set_dirty(self, dirty: bool) -> None:
        """未保存圆点：有改动时显示，随卡片一起隐藏。"""
        self.dot.setVisible(bool(dirty))

    # ---------- 悬停 ----------
    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Enter:
            self._set_hover(True)
        elif event.type() == QEvent.Leave:
            # 光标可能只是移到卡片里的另一个子控件上，等这一轮事件走完再判定
            QTimer.singleShot(0, self._hide_close_if_left)
        return super().eventFilter(obj, event)

    def _hide_close_if_left(self) -> None:
        if not self.rect().contains(self.mapFromGlobal(QCursor.pos())):
            self._set_hover(False)

    def _set_hover(self, on: bool) -> None:
        self.close_btn.setVisible(bool(on))


__all__ = ["TitleFileCard"]
