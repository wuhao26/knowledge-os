"""跨 Qt 界面与 viewer 共享的设计 token。

这里只放平台间距、圆角和语义色，不放具体控件。`ui_qt.theme` 继续作为
桌面控件的公共出口，viewer 直接依赖这一层，避免反向 import 业务页面。
"""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

IS_MACOS = sys.platform == "darwin"
PLATFORM = "macos" if IS_MACOS else "windows"


def is_dark_theme() -> bool:
    """当前是否深色：只问 Qt 自己的系统外观查询，不再维护一套主题状态。

    Qt 6.5 起 `QStyleHints.colorScheme()` 直接反映操作系统设置（Windows 11 与
    macOS 都支持），没有 QApplication 时（纯解析测试）按浅色处理。
    """
    app = QGuiApplication.instance()
    if app is None:
        return False
    return app.styleHints().colorScheme() == Qt.ColorScheme.Dark


BRAND_ACCENT = "#007AFF" if IS_MACOS else "#0067C0"

# 字体栈按平台排第一顺位，避免 macOS 反复查找不存在的 Segoe UI。
if IS_MACOS:
    UI_FONT_FAMILIES = [
        "SF Pro Text",
        "SF Pro Display",
        ".AppleSystemUIFont",
        "PingFang SC",
        "Inter",
    ]
    MONO_FONT_FAMILIES = [
        "SF Mono",
        "Menlo",
        "Monaco",
        "DejaVu Sans Mono",
    ]
else:
    UI_FONT_FAMILIES = [
        "Segoe UI Variable Text",
        "Segoe UI",
        "Microsoft YaHei UI",
        "Inter",
        "Noto Sans CJK SC",
    ]
    MONO_FONT_FAMILIES = [
        "Cascadia Mono",
        "Consolas",
        "JetBrains Mono",
        "DejaVu Sans Mono",
    ]
BODY_FONT_FAMILIES = UI_FONT_FAMILIES


def doc_font_points(platform: str | None = None) -> tuple[float, float, float]:
    """文档类字号（编辑区等宽 / 预览正文 / 代码查看），单位 pt。

    等宽字体比正文显瘦，编辑区比预览再大一档；macOS 的 SF Mono 与苹方在同等
    点字号下视觉更小，所以那套值整体再上一个台阶，而不是照搬界面字号。
    """
    if (platform or PLATFORM) == "macos":
        return 15.0, 14.5, 14.0
    return 13.0, 12.5, 12.5


DOC_PT, DOC_READ_PT, CODE_PT = doc_font_points()


# 4px 基准的间距阶梯：Windows 紧凑，macOS 更松
if IS_MACOS:
    SPACE_XS = 6
    SPACE_S = 10
    SPACE_M = 14
    SPACE = 20
    SPACE_L = 28
    RADIUS_CARD = 16
    RADIUS_CONTROL = 12
    RADIUS_ROW = 10
    RADIUS_SMALL = 8
else:
    SPACE_XS = 4
    SPACE_S = 8
    SPACE_M = 12
    SPACE = 16
    SPACE_L = 24
    RADIUS_CARD = 10
    RADIUS_CONTROL = 8
    RADIUS_ROW = 6
    RADIUS_SMALL = 6

# 语义色跟平台系统色板走
if IS_MACOS:
    PRIORITY_COLORS = {1: "#FF3B30", 2: "#FF9500", 3: "#8E8E93"}
    STATUS_COLORS = {
        "inbox": "#8E8E93",
        "doing": "#007AFF",
        "done": "#34C759",
        "cancelled": "#FF6961",
    }
else:
    PRIORITY_COLORS = {1: "#C42B1C", 2: "#9D5D00", 3: "#8A8A8A"}
    STATUS_COLORS = {
        "inbox": "#8A8A8A",
        "doing": "#0067C0",
        "done": "#0F7B0F",
        "cancelled": "#9D5D5D",
    }


def accent() -> str:
    """当前强调色（跟随深浅色和平台）。"""
    return palette()["accent"]


def palette() -> dict:
    """按当前平台与深浅色取一套语义色。"""
    if IS_MACOS:
        if is_dark_theme():
            return {
                "card": "#242426",
                "board": "#1C1C1E",
                "border": "#38383A",
                "text": "#F5F5F7",
                "muted": "#98989D",
                "hover": "#2C2C2E",
                "accent": "#0A84FF",
                "accent_soft": "#12354F",
                "accent_text": "#FFFFFF",
                "danger": "#FF453A",
                "ok": "#30D158",
                "chip": "#2C2C2E",
                "chip_text": "#A1A1A6",
                "editor_bg": "#1C1C1E",
                "code_bg": "#242426",
                "link": "#0A84FF",
                "sidebar": "#232323",
                "row_hover": "#2A2A2A",
                "row_active": "#343434",
                "soft_border": "#2E2E2E",
                "border_subtle": "#2C2C2F",
                "text_secondary": "#D1D1D6",
                "shadow": "#000000",
                "bg": "#1A1A1C",
            }
        return {
            "card": "#FFFFFF",
            "board": "#F2F2F7",
            "border": "#E5E5EA",
            "text": "#1D1D1F",
            "muted": "#6E6E73",
            "hover": "#F4F4F6",
            "accent": "#007AFF",
            "accent_soft": "#E5F1FF",
            "accent_text": "#FFFFFF",
            "danger": "#FF3B30",
            "ok": "#34C759",
            "chip": "#F2F2F7",
            "chip_text": "#6E6E73",
            "editor_bg": "#FFFFFF",
            "code_bg": "#F5F5F7",
            "link": "#007AFF",
            "sidebar": "#F7F7F5",
            "row_hover": "#EEEEEB",
            "row_active": "#E4E4E0",
            "soft_border": "#ECECEA",
            "border_subtle": "#EFEFED",
            "text_secondary": "#48484A",
            "shadow": "#000000",
            "bg": "#FAFAF9",
        }

    if is_dark_theme():
        return {
            "card": "#2B2B2B",
            "board": "#202020",
            "border": "#3D3D3D",
            "text": "#FFFFFF",
            "muted": "#A0A0A0",
            "hover": "#323232",
            "accent": "#4CC2FF",
            "accent_soft": "#14344A",
            "accent_text": "#00303F",
            "danger": "#FF99A4",
            "ok": "#6CCB5F",
            "chip": "#333333",
            "chip_text": "#C5C5C5",
            "editor_bg": "#1F1F1F",
            "code_bg": "#2B2B2B",
            "link": "#4CC2FF",
            "sidebar": "#232323",
            "row_hover": "#2A2A2A",
            "row_active": "#343434",
            "soft_border": "#2E2E2E",
            "border_subtle": "#343434",
            "text_secondary": "#CFCFCF",
            "shadow": "#000000",
            "bg": "#1A1A1A",
        }
    return {
        "card": "#FFFFFF",
        "board": "#F3F3F3",
        "border": "#E5E5E5",
        "text": "#1A1A1A",
        "muted": "#616161",
        "hover": "#F5F5F5",
        "accent": "#0067C0",
        "accent_soft": "#E5F1FB",
        "accent_text": "#FFFFFF",
        "danger": "#C42B1C",
        "ok": "#0F7B0F",
        "chip": "#F0F0F0",
        "chip_text": "#5D5D5D",
        "editor_bg": "#FFFFFF",
        "code_bg": "#F6F6F6",
        "link": "#0067C0",
        "sidebar": "#F7F7F5",
        "row_hover": "#EEEEEB",
        "row_active": "#E4E4E0",
        "soft_border": "#ECECEA",
        "border_subtle": "#EFEFED",
        "text_secondary": "#4A4A48",
        "shadow": "#000000",
        "bg": "#FAFAF9",
    }
