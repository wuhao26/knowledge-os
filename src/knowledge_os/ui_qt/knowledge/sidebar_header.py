"""知识库侧栏头部：知识库名、操作按钮与三个视图入口。

控件全是 Qt 原生件：操作按钮用系统标准图标（新建 / 刷新 / 打开位置），
视图入口是三个可选中的扁平按钮，搜索框是带清除按钮的 QLineEdit。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QStyle,
    QToolButton,
    QWidget,
)

from ..theme import SPACE_XS


class _SearchTrigger:
    """兼容旧的「搜索按钮」：原生 QLineEdit 没有那个按钮了，按一下就等回车。"""

    def __init__(self, box: SearchBox) -> None:
        self._box = box

    def click(self) -> None:
        self._box.returnPressed.emit()


class SearchBox(QLineEdit):
    """侧栏搜索框：回车或输入法上屏即搜，清空时通知上层收起结果。

    保留 `searchSignal` / `clearSignal` / `searchButton` 三个名字，侧栏与测试的接线不用改。
    """

    searchSignal = Signal(str)
    clearSignal = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("搜索知识库…")
        # 清除按钮由 Qt 自带，右侧那个「×」不再是自绘控件
        self.setClearButtonEnabled(True)
        self.setFixedHeight(30)
        self.returnPressed.connect(lambda: self.searchSignal.emit(self.text().strip()))
        self.textChanged.connect(self._on_text_changed)
        self.searchButton = _SearchTrigger(self)

    def _on_text_changed(self, text: str) -> None:
        if not text.strip():
            self.clearSignal.emit()


class TextTabs(QWidget):
    """一行视图入口：文件 / 最近 / 收藏，选中态用按钮自己的 checked。

    保留 `addItem / setCurrentItem / currentItem / currentItemChanged` 这几个
    名字，侧栏与测试里的调用方式不用跟着改。
    """

    currentItemChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: dict[str, QToolButton] = {}
        self._current = ""
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(SPACE_XS, 0, 0, 0)
        self._row.setSpacing(2)
        self._row.addStretch(1)

    def addItem(self, key: str, text: str) -> None:
        button = QToolButton(self)
        button.setText(text)
        button.setCheckable(True)
        button.setAutoRaise(True)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(26)
        button.clicked.connect(lambda _checked=False, k=key: self._select(k, True))
        self._buttons[key] = button
        self._row.insertWidget(self._row.count() - 1, button)

    def setCurrentItem(self, key: str) -> None:
        self._select(key, False)

    def currentItem(self) -> str:
        return self._current

    def _select(self, key: str, emit: bool) -> None:
        if key not in self._buttons or key == self._current:
            return
        self._current = key
        for name, button in self._buttons.items():
            button.setChecked(name == key)
        if emit and not self.signalsBlocked():
            self.currentItemChanged.emit(key)


def _icon_button(parent, pixmap: QStyle.StandardPixmap, tip: str) -> QToolButton:
    button = QToolButton(parent)
    button.setIcon(parent.style().standardIcon(pixmap))
    button.setAutoRaise(True)
    button.setToolTip(tip)
    button.setFixedSize(26, 26)
    button.setCursor(Qt.PointingHandCursor)
    return button


def style_search_box(box: SearchBox) -> None:
    """搜索框外观交给系统风格；保留这个入口，调用方不用判断分支。"""


def build_sidebar_header(sidebar) -> tuple[QHBoxLayout, SearchBox, TextTabs]:
    from ..theme import palette  # noqa: F401 - 兼容旧导入路径，颜色不再参与绘制

    bar = QHBoxLayout()
    bar.setContentsMargins(SPACE_XS, 0, 0, 0)
    bar.setSpacing(2)
    sidebar.root_label = QToolButton(sidebar)
    sidebar.root_label.setText("知识库")
    sidebar.root_label.setAutoRaise(True)
    sidebar.root_label.setCursor(Qt.PointingHandCursor)
    sidebar.root_label.setObjectName("sidebarRoot")
    sidebar.root_label.installEventFilter(sidebar)
    bar.addWidget(sidebar.root_label, 1)

    sidebar.new_btn = _icon_button(sidebar, QStyle.StandardPixmap.SP_FileDialogNewFolder, "新建")
    sidebar.new_btn.clicked.connect(sidebar.newRequested)
    bar.addWidget(sidebar.new_btn)

    sidebar.refresh_btn = _icon_button(sidebar, QStyle.StandardPixmap.SP_BrowserReload, "刷新目录")
    sidebar.refresh_btn.clicked.connect(sidebar.reloadRequested)
    bar.addWidget(sidebar.refresh_btn)

    sidebar.reveal_btn = _icon_button(
        sidebar, QStyle.StandardPixmap.SP_DirOpenIcon, "在资源管理器中打开"
    )
    sidebar.reveal_btn.clicked.connect(sidebar.revealRequested)
    bar.addWidget(sidebar.reveal_btn)

    search = SearchBox(sidebar)
    style_search_box(search)
    sidebar.search_box = search

    tabs = TextTabs(sidebar)
    tabs.addItem("files", "文件")
    tabs.addItem("recent", "最近")
    tabs.addItem("favorites", "收藏")
    tabs.setCurrentItem("files")
    tabs.currentItemChanged.connect(sidebar._on_mode_changed)
    sidebar.segments = tabs
    return bar, search, tabs


def build_sidebar_footer(sidebar) -> QHBoxLayout:
    """底栏：右边一枚「设置」，只留文字，和视图入口那一行观感一致。"""
    sidebar.settings_btn = QToolButton(sidebar)
    sidebar.settings_btn.setText("设置")
    sidebar.settings_btn.setAutoRaise(True)
    sidebar.settings_btn.setObjectName("settingsButton")
    sidebar.settings_btn.setCursor(Qt.PointingHandCursor)
    sidebar.settings_btn.setToolTip("打开设置与使用说明")
    sidebar.settings_btn.clicked.connect(sidebar.settingsRequested)

    footer = QHBoxLayout()
    footer.setContentsMargins(0, 0, 0, 0)
    footer.setSpacing(SPACE_XS)
    footer.addStretch(1)
    footer.addWidget(sidebar.settings_btn)
    return footer


__all__ = [
    "SearchBox",
    "TextTabs",
    "build_sidebar_footer",
    "build_sidebar_header",
    "style_search_box",
]
