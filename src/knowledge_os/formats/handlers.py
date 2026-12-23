"""格式能力声明：后缀、能力位、图标，并把文件交给对应 viewer。

视图类一律在 `create_view()` 里就地 import：`knowledge_os.formats` 会被启动路径 import 到，
把这些视图（PDF / EPUB / Office）压在模块导入期，等于每开一次应用
都付一遍 300ms 的代价。常量（`LANGS`、后缀表）仍然在模块级拿，因为类体要用。
"""

from __future__ import annotations

from ..services import knowledge
from .base import Caps, FormatHandler


def _renderer(name: str):
    """把 `parsers.office` 里的渲染函数包成「调用时才导入」的 renderer。"""

    def render(path):
        from ..parsers import office

        return getattr(office, name)(path)

    render.__name__ = name
    return staticmethod(render)


class TextHandler(FormatHandler):
    key = "text"
    name = "文本"
    extensions = tuple(sorted({ext.lower() for ext in knowledge.TEXT_EXTS}))
    caps = Caps.EDITABLE | Caps.SAVABLE

    def create_view(self, parent=None):
        from ..viewers.text import TextView

        return TextView(parent)


class CodeHandler(FormatHandler):
    key = "code"
    name = "代码"
    caps = Caps.EDITABLE | Caps.SAVABLE
    save_tooltip = "保存代码"
    _exts: tuple[str, ...] | None = None

    @property
    def extensions(self):
        """代码后缀来自 `knowledge_os/syntax` 的语言表（27 种语言、64 个后缀），
        第一次真要匹配文件时才导入，不压在启动路径上。"""
        if CodeHandler._exts is None:
            from ..syntax import LANGS

            CodeHandler._exts = tuple(sorted(LANGS))
        return CodeHandler._exts

    def create_view(self, parent=None):
        from ..viewers.code import CodeView

        return CodeView(parent)


class ImageHandler(FormatHandler):
    key = "image"
    name = "图片"
    extensions = tuple(sorted({ext.lower() for ext in knowledge.IMAGE_EXTS}))
    caps = Caps.NONE

    def create_view(self, parent=None):
        from ..viewers.image import ImageView

        return ImageView(parent)


class PdfHandler(FormatHandler):
    key = "pdf"
    name = "PDF"
    extensions = (".pdf",)
    caps = Caps.NONE

    def create_view(self, parent=None):
        from ..viewers.pdf import PdfView

        return PdfView(parent)


class EpubHandler(FormatHandler):
    key = "epub"
    name = "EPUB 电子书"
    extensions = (".epub",)
    caps = Caps.NONE

    def create_view(self, parent=None):
        from ..viewers.epub import EpubView

        return EpubView(parent)


class EmlHandler(FormatHandler):
    key = "eml"
    name = "邮件"
    extensions = (".eml",)
    caps = Caps.NONE

    def create_view(self, parent=None):
        from ..viewers.eml import EmlView

        return EmlView(parent)


class RichTextHandler(FormatHandler):
    """给纯 HTML 渲染类格式复用：子类只给 key / extensions / renderer。"""

    renderer = staticmethod(lambda path: ("", ""))

    def create_view(self, parent=None):
        from ..viewers.rich_text import RichTextView

        return RichTextView(self.renderer, parent)


class DocxHandler(RichTextHandler):
    key = "docx"
    name = "Word 文档"
    extensions = (".docx", ".docm")
    caps = Caps.NONE
    renderer = _renderer("render_docx")


class XlsxHandler(FormatHandler):
    key = "xlsx"
    name = "Excel 工作簿"
    extensions = (".xlsx", ".xlsm")
    caps = Caps.NONE

    def create_view(self, parent=None):
        from ..viewers.office import XlsxView

        return XlsxView(parent)


class OdtHandler(RichTextHandler):
    key = "odt"
    name = "ODT 文档"
    extensions = (".odt",)
    caps = Caps.NONE
    renderer = _renderer("render_odt")


class OdsHandler(RichTextHandler):
    key = "ods"
    name = "ODS 表格"
    extensions = (".ods",)
    caps = Caps.NONE
    renderer = _renderer("render_ods")


class OdpHandler(RichTextHandler):
    key = "odp"
    name = "ODP 演示"
    extensions = (".odp",)
    caps = Caps.NONE
    renderer = _renderer("render_odp")


__all__ = [
    "TextHandler",
    "CodeHandler",
    "ImageHandler",
    "PdfHandler",
    "EpubHandler",
    "EmlHandler",
    "RichTextHandler",
    "DocxHandler",
    "XlsxHandler",
    "OdtHandler",
    "OdsHandler",
    "OdpHandler",
]
