"""界面层的公共出口：字体、间距、语义色、页面底色。

界面模块统一从这里取「间距 / 圆角 / 语义色」，不各自去翻 `design.tokens`：
换一套 token 口径时只改这一处。旧实现里这里还负责下发样式表与
「样式宿主」分片刷新，改用 Qt 原生控件后整块机制已删除——控件外观与深浅色
由系统负责，这里只在系统深浅色变化时通知各处把「按内容烘出来的颜色」重算一遍。
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QWidget

from ..design.tokens import (  # noqa: F401 - 对外转出
    BRAND_ACCENT,
    IS_MACOS,
    RADIUS_CARD,
    RADIUS_CONTROL,
    RADIUS_SMALL,
    SPACE_L,
    SPACE_M,
    SPACE_S,
    SPACE_XS,
    UI_FONT_FAMILIES,
    accent,
    is_dark_theme,
    palette,
)

__all__ = [
    "IS_MACOS",
    "RADIUS_CARD",
    "RADIUS_SMALL",
    "SPACE_L",
    "SPACE_M",
    "SPACE_S",
    "SPACE_XS",
    "accent",
    "app_font",
    "fill_background",
    "is_dark_theme",
    "palette",
    "refresh",
    "setup",
]


def app_font() -> QFont:
    """平台系统字体栈：Windows 用 Segoe UI 系列，macOS 用 SF Pro / 苹方。"""
    font = QFont()
    font.setFamilies(UI_FONT_FAMILIES)
    font.setPointSize(12 if IS_MACOS else 10)
    return font


def setup(app) -> None:
    """只装字体：控件外观与深浅色全部交给系统风格。

    系统换深浅色后的通知由 `app.main` 接到窗口的 `apply_theme()` 上，
    这里不再维护主题状态，也不装任何应用级样式表。
    """
    app.setFont(app_font())


def refresh() -> None:
    """系统换深浅色后，把各窗口里按旧配色烘出来的内容重算一遍。

    纯原生控件不需要重刷（系统自己会重绘），需要动的是我们自己按 palette 画的东西：
    Markdown 预览的 HTML、EPUB 的正文样式、代码高亮的配色、图片与 PDF 的底板。
    这些都由各页的 `apply_theme()` 负责。
    """
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        apply = getattr(widget, "apply_theme", None)
        if callable(apply):
            apply()


def fill_background(widget: QWidget, color: str) -> None:
    """给整块区域上底色：走 palette，不写样式表（QSS 对容器背景本来就不可靠）。"""
    widget.setAutoFillBackground(True)
    pal = widget.palette()
    pal.setColor(QPalette.Window, QColor(color))
    widget.setPalette(pal)
