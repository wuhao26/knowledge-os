"""Qt 主窗口：系统标题栏 + 顶部工具条。

工具条上从左到右是「知识库」入口、当前文件卡片、文档动作（收藏 / 预览 / 大纲）。
旧实现里这三样东西画在自绘标题栏里；改成系统标题栏后没有可画的
地方了，用原生 QToolBar 承载，位置相同、顺序不变，只是不再有 Mica 与自绘按钮。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QMainWindow,
    QSizePolicy,
    QStackedWidget,
    QToolBar,
    QWidget,
)

from ..config import Config
from ..design.widgets import tool_button
from .about_page import AboutPage
from .app_icon import app_icon
from .knowledge import KnowledgePage, search_worker

TOAST_MS = 3000


class MainQtWindow(QMainWindow):
    def __init__(self, cfg: Config):
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle(cfg.window_title)
        self.setWindowIcon(app_icon())
        self.resize(1180, 760)
        self.setMinimumSize(980, 620)

        self.knowledge_page = KnowledgePage(self)
        self.about_page = AboutPage(self)
        self.stack = QStackedWidget(self)
        self.stack.addWidget(self.knowledge_page)
        self.stack.addWidget(self.about_page)
        self.setCentralWidget(self.stack)

        # 状态栏按需出现：只在有提示要显示时露出来，平时不占高度
        self._status = self.statusBar()
        self._status.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._status.hide)

        self.doc_bar = self._build_doc_bar()

        # 侧栏显隐：鼠标入口是工具条上的「知识库」，键盘入口补一个。
        # 不用 Ctrl+B：编辑器里 Ctrl+B 是加粗，快捷键会先于编辑器吞掉按键。
        self.shortcut_side = QShortcut(QKeySequence("Ctrl+Shift+B"), self)
        self.shortcut_side.activated.connect(self._toggle_side_by_key)

        self.knowledge_page.aboutRequested.connect(self._on_about_nav)
        self.stack.currentChanged.connect(self._on_page_changed)
        self.stack.currentChanged.connect(self._sync_doc_bar)

        self._last_page = None
        self._came_from_other = False
        self._sync_doc_bar()

        self._center()
        self._prompted = False

    # ---------- 工具条 ----------
    def _build_doc_bar(self) -> QToolBar:
        """顶部工具条：知识库入口 / 文件卡片 / 文档动作。"""
        bar = QToolBar("文档", self)
        bar.setObjectName("docBar")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setIconSize(QSize(16, 16))
        # 右键菜单里那串「移动工具条 / 隐藏」是给可自定义工具条用的，这里不需要
        bar.setContextMenuPolicy(Qt.PreventContextMenu)
        bar.toggleViewAction().setVisible(False)
        self.addToolBar(Qt.TopToolBarArea, bar)

        self.title_nav_knowledge = tool_button(
            bar, "知识库", "知识库（Ctrl+Shift+B 收起 / 展开文件栏）", checkable=True
        )
        self.title_nav_knowledge.clicked.connect(self._on_knowledge_nav)
        bar.addWidget(self.title_nav_knowledge)

        document = self.knowledge_page.document
        self.file_card = document.file_card
        # addWidget 会把控件包成 QWidgetAction：显隐要切 action，直接 hide() 控件
        # 会把 action 一起带走且 show() 回不来（工具条不会重新摆回这个控件）
        self.file_action = bar.addWidget(self.file_card)
        spacer = QWidget(bar)
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bar.addWidget(spacer)
        self.doc_actions = document.actions
        self.actions_action = bar.addWidget(self.doc_actions)

        document.fileOpened.connect(self._on_current_file_opened)
        document.fileClosed.connect(self._on_current_file_closed)
        self.file_card.closed.connect(self._close_current_file)
        return bar

    def _on_current_file_opened(self, path) -> None:
        """打开文件后填卡片，并让工具条把卡片那一格摆出来。"""
        self.file_card.set_file(path)
        self._sync_doc_bar()

    def _sync_doc_bar(self, *_args) -> None:
        page = self.stack.currentWidget()
        on_knowledge = page is self.knowledge_page
        self.title_nav_knowledge.setChecked(on_knowledge)
        # 卡片与收藏 / 预览 / 大纲属于文档页，切到关于页时一起收起来
        self.file_action.setVisible(
            on_knowledge and self.knowledge_page.document.current_path is not None
        )
        self.actions_action.setVisible(on_knowledge)

    def _on_current_file_closed(self) -> None:
        """文档被清空（关闭 / 打开失败）时收起工具条上的文件卡片。"""
        if hasattr(self, "file_card"):
            self.file_card.set_file(None)
            self._sync_doc_bar()

    def _close_current_file(self) -> None:
        """卡片上的关闭：先把改动存掉，再回到空状态。"""
        if self.knowledge_page.save_if_dirty():
            self.knowledge_page.document.clear_current_doc()

    # ---------- 页面切换 ----------
    def switch_to(self, page: QWidget) -> None:
        self.stack.setCurrentWidget(page)
        self._sync_doc_bar()

    def _on_page_changed(self, *_args) -> None:
        page = self.stack.currentWidget()
        if page is self.knowledge_page and self._last_page is not self.knowledge_page:
            self._came_from_other = True
        self._last_page = page

    def _on_about_nav(self, *_args) -> None:
        self.about_page.refresh()
        self.switch_to(self.about_page)

    def _on_knowledge_nav(self, *_args) -> None:
        self.switch_to(self.knowledge_page)
        # 等页面切换完成再判断，避免「从其他页点进来」被误当成切换显隐
        QTimer.singleShot(0, self._toggle_knowledge_side)

    def _toggle_side_by_key(self) -> None:
        """Ctrl+Shift+B：在知识库页切换文件栏显隐；别的页按了不响应。"""
        if self.stack.currentWidget() is self.knowledge_page:
            self.knowledge_page.toggle_side()

    def _toggle_knowledge_side(self) -> None:
        if self.stack.currentWidget() is not self.knowledge_page:
            return
        if self._came_from_other:
            self._came_from_other = False
            self.knowledge_page.set_side_visible(True)
        else:
            self.knowledge_page.toggle_side()

    # ---------- 主题 ----------
    def apply_theme(self) -> None:
        """系统换深浅色后重刷各页里按配色烘出来的内容（预览、高亮、底板）。"""
        for name in ("knowledge_page", "about_page"):
            page = getattr(self, name, None)
            apply = getattr(page, "apply_theme", None)
            if callable(apply):
                apply()
        self.update()

    # ---------- 提示 ----------
    def show_toast(self, message: str, timeout: int = TOAST_MS) -> None:
        """状态栏提示：露出来，写一条，到点自己收回去。"""
        self._status.show()
        self._status.showMessage(message, timeout)
        self._toast_timer.start(timeout)

    # ---------- 生命周期 ----------
    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._prompted:
            self._prompted = True
            QTimer.singleShot(200, self.knowledge_page.prompt_root_if_missing)

    def _center(self) -> None:
        geo = self.screen().availableGeometry()
        self.move(
            geo.center().x() - self.width() // 2,
            max(geo.top(), geo.center().y() - self.height() // 2 - 20),
        )

    # ---------- 跨页跳转 ----------
    def open_file(self, path: Path) -> None:
        self.switch_to(self.knowledge_page)
        self.knowledge_page.open_file(Path(path))

    def open_search_result(
        self, path: Path, keyword: str = "", line: int = 0, sheet: int = 0
    ) -> None:
        self.switch_to(self.knowledge_page)
        self.knowledge_page.open_search(Path(path), keyword, line, sheet)

    # ---------- 关闭 ----------
    def closeEvent(self, event) -> None:
        if not self.knowledge_page.save_if_dirty():
            event.ignore()
            return
        self.knowledge_page.flush_state()
        # 搜索可能还在后台跑：先作废再关窗，避免结果回落到已销毁的控件
        self.knowledge_page.shutdown()
        search_worker.shutdown()
        super().closeEvent(event)
