"""代码视图配色：浅色一套、深色一套，观感对齐主流 IDE，色值自定义调整。

只给 `viewers/code.py` 用：编辑区底色、行号槽、当前行、选区与各类语法 token 的颜色。
两套色表都是本项目自有的满色值，不跟随应用的强调色。
"""

from __future__ import annotations

from PySide6.QtGui import QColor

from ..design.tokens import is_dark_theme

# 浅色（纸张）
PAPER = {
    "bg": "#FFFFFF",
    "gutter_bg": "#FFFFFF",
    "gutter_text": "#8C8C8C",
    "gutter_border": "#E5E5E5",
    "current_line": "#E8F2FE",
    "selection": "#A6D2FF",
    "text": "#000000",
    "keyword": "#0033B3",
    "string": "#067D17",
    "comment": "#8C8C8C",
    "number": "#1750EB",
    "annotation": "#9E880D",
    "type": "#000000",
    "function": "#00627A",
}

# 深色（墨水）
INK = {
    "bg": "#2B2B2B",
    "gutter_bg": "#313335",
    "gutter_text": "#606366",
    "gutter_border": "#323232",
    "current_line": "#323232",
    "selection": "#214283",
    "text": "#A9B7C6",
    "keyword": "#CC7832",
    "string": "#6A8759",
    "comment": "#808080",
    "number": "#6897BB",
    "annotation": "#BBB529",
    "type": "#A9B7C6",
    "function": "#FFC66D",
}


def palette_hex(dark: bool | None = None) -> dict[str, str]:
    """当前深浅色对应的十六进制色表（测试与文档直接比对这份）。"""
    if dark is None:
        dark = is_dark_theme()
    return INK if dark else PAPER


def code_colors(dark: bool | None = None) -> dict[str, QColor]:
    return {key: QColor(value) for key, value in palette_hex(dark).items()}


__all__ = ["PAPER", "INK", "palette_hex", "code_colors"]
