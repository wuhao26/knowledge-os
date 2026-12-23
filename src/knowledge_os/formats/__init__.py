"""格式注册表：按后缀找到对应的 handler。

新增格式：
1. 在 `knowledge_os/parsers/` 放纯解析，在 `knowledge_os/viewers/` 放 Qt 视图；
2. 在 `formats/handlers.py` 声明后缀、能力和视图构造；
3. 在下面 `_HANDLERS` 里加一行实例即可，知识库页不用改。
"""

from __future__ import annotations

from pathlib import Path

from ..services import knowledge
from .base import Caps, FormatHandler, FormatView
from .handlers import (
    CodeHandler,
    DocxHandler,
    EmlHandler,
    EpubHandler,
    ImageHandler,
    OdpHandler,
    OdsHandler,
    OdtHandler,
    PdfHandler,
    TextHandler,
    XlsxHandler,
)

_HANDLERS: list[FormatHandler] = [
    TextHandler(),
    CodeHandler(),
    ImageHandler(),
    PdfHandler(),
    EpubHandler(),
    EmlHandler(),
    DocxHandler(),
    XlsxHandler(),
    OdtHandler(),
    OdsHandler(),
    OdpHandler(),
]
_EXT_MAP: dict[str, FormatHandler] = {}


def _rebuild() -> None:
    _EXT_MAP.clear()
    for handler in _HANDLERS:
        for ext in handler.extensions:
            _EXT_MAP[ext.lower()] = handler


def register(handler: FormatHandler) -> None:
    """运行时登记一个新 handler（同后缀覆盖旧的处理者）。"""
    _HANDLERS.append(handler)
    _rebuild()


def handlers() -> list[FormatHandler]:
    return list(_HANDLERS)


def handler_for(path: Path | str) -> FormatHandler | None:
    """按后缀找处理者；没登记的后缀只要能当文本读就交给纯文本视图。"""
    suffix = Path(path).suffix.lower()
    found = _EXT_MAP.get(suffix) if suffix else None
    if found is not None:
        return found
    plain = _EXT_MAP.get(".txt")
    if plain is None:
        return None
    target = Path(path)
    # 只有「确实存在且读得出文本」的文件才兜底；不存在的路径仍按不支持处理
    if not target.is_file() or not knowledge.looks_textual(target):
        return None
    return plain


def is_viewable(path: Path | str) -> bool:
    return handler_for(path) is not None


_rebuild()

__all__ = [
    "Caps",
    "FormatHandler",
    "FormatView",
    "TextHandler",
    "CodeHandler",
    "ImageHandler",
    "PdfHandler",
    "EpubHandler",
    "EmlHandler",
    "DocxHandler",
    "XlsxHandler",
    "OdtHandler",
    "OdsHandler",
    "OdpHandler",
    "register",
    "handlers",
    "handler_for",
    "is_viewable",
]
