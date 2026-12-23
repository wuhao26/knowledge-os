"""只读文档类格式的公共壳：把渲染出的 HTML 丢进 QTextBrowser，底部给一行信息。"""

from __future__ import annotations

import html
import zipfile
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QTextBrowser, QVBoxLayout, QWidget

from ..design.tokens import SPACE_XS, palette
from ..design.widgets import hint_label
from .base import FormatView


def escape(text: str) -> str:
    return html.escape(text or "", quote=False)


def html_document(body: str) -> str:
    """统一排版：标题层级、段落间距、表格边框、代码底纹都跟主题走。"""
    p = palette()
    return f"""<html><head><style>
body{{color:{p["text"]}; font-size:12pt; line-height:1.65;}}
h1{{font-size:19pt; font-weight:600; margin:18px 0 10px;}}
h2{{font-size:16pt; font-weight:600; margin:16px 0 8px;}}
h3{{font-size:14pt; font-weight:600; margin:14px 0 6px;}}
p{{margin:0 0 8px;}}
table{{border-collapse:collapse; margin:8px 0 14px;}}
th,td{{border:1px solid {p["border"]}; padding:5px 9px; vertical-align:top;}}
th{{background:{p["card"]}; font-weight:600;}}
code,pre{{background:{p["code_bg"]}; color:{p["text"]};}}
pre{{padding:10px; white-space:pre-wrap;}}
blockquote{{color:{p["muted"]}; border-left:2px solid {p["border"]}; padding-left:12px;}}
.sheet-title{{margin:18px 0 6px; font-weight:600; color:{p["muted"]};}}
.note{{color:{p["muted"]}; font-size:10.5pt;}}
a{{color:{p["link"]};}}
</style></head><body>{body}</body></html>"""


class RichTextView(FormatView, QWidget):
    """渲染函数固定、文件按需打开；只读，不发 `modified`。"""

    modified = Signal()

    def __init__(self, renderer, parent=None, placeholder: str = "只读预览"):
        QWidget.__init__(self, parent)
        self.setObjectName("richTextView")
        self.path: Path | None = None
        self._renderer = renderer
        self._placeholder = placeholder

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)

        # 文档按「纸张」摆在中间，宽屏时留出左右页边，像 Word / Pages 的阅读视图
        page = QHBoxLayout()
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addStretch(1)
        self.browser = QTextBrowser(self)
        self.browser.setObjectName("richTextBrowser")
        self.browser.setOpenExternalLinks(True)
        self.browser.setFrameShape(QTextBrowser.NoFrame)
        self.browser.setMaximumWidth(940)
        page.addWidget(self.browser, 1)
        page.addStretch(1)
        box.addLayout(page, 1)

        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(SPACE_XS)
        self.info = hint_label(self)
        bar.addWidget(self.info, 1)
        box.addLayout(bar)
        self._apply_style()

    def _apply_style(self) -> None:
        """底色、纸张描边与底部信息色见全局表的三条 `richText*` 规则。"""

    def open_path(self, path: Path) -> tuple[bool, str]:
        self.path = path
        try:
            body, info = self._renderer(path)
        except Exception as exc:  # 各种文档格式的解析异常都归为「读不了」
            return False, self._friendly(exc)
        self.browser.setHtml(html_document(body))
        self.info.setText(info or self._placeholder)
        return True, ""

    @staticmethod
    def _friendly(exc: Exception) -> str:
        if isinstance(exc, zipfile.BadZipFile):
            return "文件已损坏，或不是有效的 Office / OpenDocument 文档"
        text = str(exc).strip()
        return text or "文件已损坏或格式不受支持"

    def save(self) -> tuple[bool, str]:
        return False, "只读预览，不支持保存"

    def is_dirty(self) -> bool:
        return False

    def apply_theme(self) -> None:
        self._apply_style()
        if self.path is not None:
            self.open_path(self.path)


__all__ = ["RichTextView", "escape", "html_document"]
