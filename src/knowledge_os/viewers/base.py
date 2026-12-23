"""文件格式处理契约：一个 handler 管一类后缀，负责建视图、打开、保存。

新增格式只要写一个 handler 并在 `formats/__init__.py` 注册，知识库页不需要改。
"""

from __future__ import annotations

from enum import IntFlag
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget


class Caps(IntFlag):
    """视图能力，决定第三栏头部显示哪些按钮。"""

    NONE = 0
    EDITABLE = 1
    PREVIEW = 2
    SAVABLE = 4


class FormatView:
    """所有格式视图的共同接口；子类自己持有内容与脏标记。"""

    modified = Signal()

    def open_path(self, path: Path) -> tuple[bool, str]:
        """载入文件；返回 (成功, 失败原因)。"""
        raise NotImplementedError

    def save(self) -> tuple[bool, str]:
        """写回磁盘；只读格式返回 (False, '只读格式')。"""
        raise NotImplementedError

    def is_dirty(self) -> bool:
        return False


class FormatHandler:
    """一类后缀对应一个 handler。"""

    key: str = ""
    name: str = ""
    extensions: tuple[str, ...] = ()
    caps: Caps = Caps.NONE
    icon: QIcon | None = None
    save_tooltip: str = "保存"

    def matches(self, path: Path) -> bool:
        return path.suffix.lower() in self.extensions

    def create_view(self, parent: QWidget | None = None) -> FormatView | None:
        """只读兜底或未知格式可以返回 None。"""
        return None
