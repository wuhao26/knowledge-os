"""侧栏配色：改用原生控件后只剩「底色要不要跟着语义色走」这一件事。

树行状态、根标题、搜索框、「设置」按钮的外观全由系统风格负责；图标是系统
标准图标，不需要按主题重烘。这里只把侧栏底色铺成页面底色，避免它在深色下
和文档区糊成一片。
"""

from __future__ import annotations

from ..theme import fill_background, palette


def apply_tree_style(sidebar) -> None:
    """树的配色交给系统风格；保留入口给构造期统一调用。"""


def apply_theme(sidebar) -> None:
    fill_background(sidebar, palette()["card"])
