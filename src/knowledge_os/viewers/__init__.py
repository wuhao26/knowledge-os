"""Qt 渲染层：只接收路径与解析数据，返回控件。

这里刻意不 import 各个视图——12 个视图全导进来要 300ms 左右，而一次会话常用到的
只有文本视图。改成模块级 `__getattr__`（PEP 562）：`from knowledge_os.viewers import PdfView`
那一刻才导入 `knowledge_os.viewers.pdf`。静态检查靠 `TYPE_CHECKING` 分支与 `__all__` 兜。
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING

from .base import Caps, FormatHandler, FormatView

if TYPE_CHECKING:  # 只给类型检查与 IDE 用，运行时不执行
    from .code import LANGS, CodeView
    from .eml import EmlView
    from .epub import EpubView
    from .image import ImageView
    from .office import XlsxView
    from .pdf import PdfView
    from .rich_text import RichTextView, escape, html_document
    from .text import TextView

# 名字 → 所在子模块，首次访问时才导入
_LAZY = {
    "LANGS": "code",
    "CodeView": "code",
    "EmlView": "eml",
    "EpubView": "epub",
    "ImageView": "image",
    "XlsxView": "office",
    "PdfView": "pdf",
    "RichTextView": "rich_text",
    "escape": "rich_text",
    "html_document": "rich_text",
    "TextView": "text",
}

__all__ = [
    "Caps",
    "FormatHandler",
    "FormatView",
    "LANGS",
    "CodeView",
    "EmlView",
    "EpubView",
    "ImageView",
    "PdfView",
    "RichTextView",
    "TextView",
    "XlsxView",
    "escape",
    "html_document",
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
