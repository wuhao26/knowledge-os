"""文档区配色：把内容区底色换成当前语义色，并让按配色画的东西重算一遍。

底色走 palette（QSS 对容器背景本来就不可靠）；按钮状态、文档卡片图标这类
「自己按色板画出来的东西」在这里一并重取，系统换深浅色后不发白。
"""

from __future__ import annotations

from ..theme import fill_background, palette


def apply_theme(doc) -> None:
    fill_background(doc, palette()["card"])
    doc._style_empty()
    doc._sync_favorite_btn()
    doc._sync_preview_btn()
    doc._sync_outline_btn()
