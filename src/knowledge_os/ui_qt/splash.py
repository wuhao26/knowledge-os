"""启动画面：点开程序到主窗口画好之间，先给一块有内容的卡片，别让屏幕空着。

这个模块刻意不 import `theme` / `design.tokens` / `app_icon`：那几条链会把
皮肤库一起拖进来（约 1 秒），卡片就起不到"立刻有反馈"的作用了。
所以配色直接从 QApplication 的 palette 判断深浅，图标在这里当场画。
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

SPLASH_W = 300
SPLASH_H = 118

LIGHT = {
    "card": "#FFFFFF",
    "border": "#E3E3E3",
    "text": "#1A1A1A",
    "muted": "#6B6B6B",
}

DARK = {
    "card": "#2B2B2B",
    "border": "#3C3C3C",
    "text": "#F2F2F2",
    "muted": "#A3A3A3",
}

ACCENT = "#007AFF" if sys.platform == "darwin" else "#0067C0"


def _is_dark() -> bool:
    """窗口底色偏暗就当暗色主题；不依赖任何第三方深浅色探测。"""
    app = QApplication.instance()
    if app is None:
        return False
    return app.palette().window().color().lightness() < 128


def _icon(size: int) -> QIcon:
    """正式图标的缩略图；assets/app.png 不在时才退回蓝底白书的自绘版本。"""
    from .assets import asset_file

    path = asset_file("app.png")
    if path is not None:
        pm = QPixmap(str(path))
        if not pm.isNull():
            return QIcon(pm)
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(ACCENT))
    painter.drawRoundedRect(QRectF(1, 1, size - 2, size - 2), size * 0.18, size * 0.18)

    unit = size / 36.0
    # 白色书页 + 中间一条书脊 + 两侧各两道字线，36px 下也能看出是本书
    painter.setBrush(QColor("#FFFFFF"))
    painter.drawRoundedRect(
        QRectF(8.5 * unit, 10.5 * unit, 19 * unit, 16 * unit), 2 * unit, 2 * unit
    )
    painter.setBrush(QColor(ACCENT))
    painter.drawRoundedRect(
        QRectF(17.2 * unit, 11.5 * unit, 1.6 * unit, 14 * unit), 0.8 * unit, 0.8 * unit
    )
    for x, w, y in (
        (10.5, 5.0, 14.2),
        (10.5, 3.4, 18.0),
        (20.5, 5.0, 14.2),
        (20.5, 3.4, 18.0),
    ):
        painter.drawRoundedRect(
            QRectF(x * unit, y * unit, w * unit, 1.3 * unit), 0.65 * unit, 0.65 * unit
        )
    painter.end()
    return QIcon(pm)


class StartupSplash(QWidget):
    """无边框圆角卡片：左上角图标，右边一行标题与一行状态文字。"""

    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(SPLASH_W, SPLASH_H)
        self._colors = DARK if _is_dark() else LIGHT
        self._icon = _icon(36)
        self._title = "知识库"
        self._hint = "正在打开…"
        self._center()

    def _center(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(area.center().x() - SPLASH_W // 2, area.center().y() - SPLASH_H // 2)

    def paintEvent(self, _event) -> None:
        p = self._colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(box, 12, 12)
        painter.setPen(QColor(p["border"]))
        painter.setBrush(QColor(p["card"]))
        painter.drawPath(path)

        painter.drawPixmap(22, 24, self._icon.pixmap(36, 36))
        title_font = QFont(self.font())
        title_font.setPointSizeF(13.5)
        title_font.setWeight(QFont.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor(p["text"]))
        painter.drawText(QRectF(70, 22, 200, 26), Qt.AlignLeft | Qt.AlignVCenter, self._title)

        hint_font = QFont(self.font())
        hint_font.setPointSizeF(9.5)
        painter.setFont(hint_font)
        painter.setPen(QColor(p["muted"]))
        painter.drawText(QRectF(70, 48, 210, 22), Qt.AlignLeft | Qt.AlignVCenter, self._hint)
        painter.end()
