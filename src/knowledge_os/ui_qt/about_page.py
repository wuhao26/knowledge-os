"""关于页：应用内编辑 config.toml，以及软件功能说明。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QStyle,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, config
from ..config import tomllib  # 与配置加载共用同一套兼容导入（3.9 / 3.10 走 tomli）
from ..design.widgets import hint_label, primary_button, strong_label, subtitle_label, toast
from .common import clip
from .theme import (
    SPACE_L,
    SPACE_M,
    SPACE_S,
    SPACE_XS,
    fill_background,
    palette,
)

# 文档随程序目录发布，不跟 config.APP_ROOT（测试会把它指到临时目录）
HELP_DOC = Path(__file__).resolve().parents[3] / "docs" / "使用说明.md"


def _standard_icon(widget: QWidget, pixmap: QStyle.StandardPixmap):
    return widget.style().standardIcon(pixmap)


class SettingsPanel(QWidget):
    """配置文件编辑器：校验 TOML 后原样写回 config.toml。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = config.config_path()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SPACE_L, SPACE_L, SPACE_L, SPACE_L)
        outer.setSpacing(SPACE_M)

        head = QHBoxLayout()
        head.setSpacing(SPACE_S)
        head.addWidget(subtitle_label(self, "设置"))
        head.addStretch(1)
        self.reload_btn = QPushButton("重新载入", self)
        self.reload_btn.clicked.connect(self.load)
        head.addWidget(self.reload_btn)
        self.save_btn = primary_button("保存", self)
        self.save_btn.clicked.connect(self.save)
        head.addWidget(self.save_btn)
        outer.addLayout(head)

        hint = hint_label(self)
        hint.setText(f"直接编辑 config.toml；保存后重启应用生效。{self.path}")
        hint.setWordWrap(True)
        self.hint = hint
        outer.addWidget(hint)

        self.editor = QPlainTextEdit(self)
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        mono.setPointSize(10)
        self.editor.setFont(mono)
        outer.addWidget(self.editor, 1)

        self.status_label = hint_label(self)
        outer.addWidget(self.status_label)
        self.load()

    def apply_theme(self) -> None:
        """配色交给系统：这里没有按色板画的元素，留个空实现给上层统一调用。"""

    def load(self) -> None:
        try:
            text = self.path.read_text(encoding="utf-8") if self.path.exists() else ""
        except OSError as exc:
            self.status_label.setText(f"读取失败：{exc}")
            return
        self.editor.setPlainText(text)
        self.status_label.setText(f"{self.path}  ·  {len(text.splitlines())} 行")

    def save(self) -> None:
        text = self.editor.toPlainText()
        try:
            tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            toast(self, f"TOML 格式有误：{exc}", 4000)
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            toast(self, f"保存失败：{exc}", 4000)
            return
        self.status_label.setText(f"已保存 · {self.path}")
        toast(self, "配置文件已写入，重启应用后生效", 2500)


class HelpPanel(QWidget):
    """只读 Markdown 功能说明。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = HELP_DOC

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SPACE_L, SPACE_L, SPACE_L, SPACE_L)
        outer.setSpacing(SPACE_S)

        head = QHBoxLayout()
        head.addWidget(subtitle_label(self, "说明"))
        head.addStretch(1)
        self.path_label = hint_label(self)
        head.addWidget(self.path_label)
        outer.addLayout(head)

        self.view = QTextBrowser(self)
        self.view.setObjectName("aboutView")
        self.view.setOpenExternalLinks(True)
        font = QFont(self.font())
        font.setPointSize(11)
        self.view.setFont(font)
        self.view.document().setDocumentMargin(20)
        outer.addWidget(self.view, 1)
        self.load()

    def apply_theme(self) -> None:
        """正文浏览器由系统调色板着色，不需要额外处理。"""

    def load(self) -> None:
        self.path_label.setText(clip(str(self.path), 56))
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            text = f"# 说明文档暂时打不开\n\n{exc}"
        self.view.setMarkdown(text)


class AboutPage(QWidget):
    """左侧「设置 / 说明」，右侧内容区。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("aboutPage")

        outer = QHBoxLayout(self)
        outer.setContentsMargins(SPACE_L, SPACE_L, SPACE_L, SPACE_L)
        outer.setSpacing(SPACE_M)

        side = QVBoxLayout()
        side.setSpacing(SPACE_XS)
        side.addWidget(strong_label(self, "关于"))
        version = hint_label(self, f"版本 {__version__}")
        self.version_label = version
        side.addWidget(version)
        side.addSpacing(SPACE_M)

        self.section_list = QListWidget(self)
        self.section_list.setFixedWidth(176)
        self.section_list.addItem(
            QListWidgetItem(
                _standard_icon(self.section_list, QStyle.StandardPixmap.SP_FileDialogDetailedView),
                "设置",
            )
        )
        self.section_list.addItem(
            QListWidgetItem(
                _standard_icon(self.section_list, QStyle.StandardPixmap.SP_FileDialogInfoView),
                "说明",
            )
        )
        self.section_list.setCurrentRow(0)
        side.addWidget(self.section_list, 1)
        outer.addLayout(side)

        card = QWidget(self)
        self.content = card
        card_box = QVBoxLayout(card)
        card_box.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget(card)
        self.settings_panel = SettingsPanel(self.stack)
        self.help_panel = HelpPanel(self.stack)
        self.stack.addWidget(self.settings_panel)
        self.stack.addWidget(self.help_panel)
        card_box.addWidget(self.stack)
        outer.addWidget(card, 1)

        self.section_list.currentRowChanged.connect(self._show_row)

    def _show_row(self, row: int) -> None:
        if 0 <= row < self.stack.count():
            self.stack.setCurrentIndex(row)

    def refresh(self) -> None:
        """进入关于页时只刷新说明文档，避免覆盖设置页未保存的编辑。"""
        self.help_panel.load()

    def apply_theme(self) -> None:
        # 整页底色与右侧内容区的底：内容区单独铺 board，让编辑器与说明框
        # 跟左边的列表分开，深色下不至于糊成一片
        colors = palette()
        fill_background(self, colors["card"])
        fill_background(self.content, colors["board"])
        self.settings_panel.apply_theme()
        self.help_panel.apply_theme()

    def show_section(self, row: int) -> None:
        self.section_list.setCurrentRow(row)
