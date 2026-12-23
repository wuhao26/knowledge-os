"""纯解析层：只读文件、返回数据或 HTML，不依赖 Qt / Tk。

各解析器按需导入（PEP 562）：`email` 那一套（`parsers/eml`，约 100ms）和 EPUB
（约 30ms）只有真打开邮件 / 电子书时才用得上，别在启动路径上一起付。
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # 只给类型检查与 IDE 用，运行时不执行
    from .eml import MAX_ATTACHMENTS, Message, parse_eml, render_eml
    from .epub import parse_epub
    from .office import (
        MAX_COLS,
        MAX_ROWS,
        MAX_SHEETS,
        parse_xlsx,
        render_docx,
        render_odf,
        render_odp,
        render_ods,
        render_odt,
        render_xlsx,
    )

_LAZY = {
    "MAX_ATTACHMENTS": "eml",
    "Message": "eml",
    "parse_eml": "eml",
    "render_eml": "eml",
    "parse_epub": "epub",
    "MAX_COLS": "office",
    "MAX_ROWS": "office",
    "MAX_SHEETS": "office",
    "parse_xlsx": "office",
    "render_docx": "office",
    "render_odf": "office",
    "render_ods": "office",
    "render_odt": "office",
    "render_odp": "office",
    "render_xlsx": "office",
}

__all__ = [
    "MAX_ATTACHMENTS",
    "MAX_COLS",
    "MAX_ROWS",
    "MAX_SHEETS",
    "Message",
    "parse_eml",
    "parse_epub",
    "parse_xlsx",
    "render_docx",
    "render_eml",
    "render_odf",
    "render_ods",
    "render_odp",
    "render_odt",
    "render_xlsx",
]


def __getattr__(name: str):
    module = _LAZY.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f"{__name__}.{module}"), name)
    globals()[name] = value  # 之后直接命中全局，不再走 __getattr__
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
