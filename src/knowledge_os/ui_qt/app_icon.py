"""应用图标：优先用 assets/app.png（三层橙色方块 + K），缺图时退回代码绘制的书本。"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from .assets import asset_file
from .theme import accent


def app_icon(size: int = 256) -> QIcon:
    from_file = _icon_from_assets()
    if from_file is not None:
        return from_file
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)

    # 平台强调色底，圆角按平台系统图标比例
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(accent()))
    painter.drawRoundedRect(QRectF(8, 8, size - 16, size - 16), size * 0.18, size * 0.18)

    # 一本摊开的书：左右两页 + 中缝
    unit = size / 256.0
    page = QPainterPath()
    page.moveTo(58 * unit, 92 * unit)
    page.cubicTo(92 * unit, 82 * unit, 112 * unit, 88 * unit, 124 * unit, 100 * unit)
    page.lineTo(124 * unit, 180 * unit)
    page.cubicTo(108 * unit, 168 * unit, 88 * unit, 164 * unit, 58 * unit, 174 * unit)
    page.closeSubpath()

    page2 = QPainterPath()
    page2.moveTo(198 * unit, 92 * unit)
    page2.cubicTo(164 * unit, 82 * unit, 144 * unit, 88 * unit, 132 * unit, 100 * unit)
    page2.lineTo(132 * unit, 180 * unit)
    page2.cubicTo(148 * unit, 168 * unit, 168 * unit, 164 * unit, 198 * unit, 174 * unit)
    page2.closeSubpath()

    painter.setBrush(QColor("#FFFFFF"))
    painter.drawPath(page)
    painter.drawPath(page2)

    # 书页上的两条淡蓝横线，缩到 18px 时仍能看出是「本子」
    painter.setPen(QPen(QColor("#BBD1FF"), 5 * unit))
    painter.drawLine(QPointF(78 * unit, 116 * unit), QPointF(108 * unit, 112 * unit))
    painter.drawLine(QPointF(78 * unit, 136 * unit), QPointF(108 * unit, 132 * unit))
    painter.drawLine(QPointF(148 * unit, 112 * unit), QPointF(178 * unit, 116 * unit))
    painter.drawLine(QPointF(148 * unit, 132 * unit), QPointF(178 * unit, 136 * unit))
    painter.end()
    return QIcon(pm)


def _icon_from_assets() -> QIcon | None:
    """仓库 / 打包里的 app.png；读不到就返回 None，让调用方走绘制兜底。"""
    path = asset_file("app.png")
    if path is None:
        return None
    pm = QPixmap(str(path))
    if pm.isNull():
        return None
    return QIcon(pm)
