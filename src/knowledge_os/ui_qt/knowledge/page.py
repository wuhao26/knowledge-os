"""知识库页：第二栏文件树 + 第三栏文档区，页面壳只做协调。"""

from __future__ import annotations

import os  # noqa: E401
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFileDialog, QSplitter, QVBoxLayout, QWidget

from ... import config
from ...design.widgets import toast
from ...formats import FormatView, handler_for
from ...services.knowledge_links import KnowledgeIndex
from ...services.knowledge_state import KnowledgeState
from ...services.search_disk_cache import DiskTextCache
from ...services.search_index import SearchCache
from ..theme import fill_background, palette
from . import file_ops
from .document import KnowledgeDocument
from .search_view import SearchResults
from .sidebar import KnowledgeSidebar
from .tree_actions import TreeActions
from .watch import KnowledgeWatcher


class KnowledgePage(QWidget):
    aboutRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgePage")
        cfg = config.load()
        self.root: Path | None = cfg.knowledge_root
        # 首帧后的空闲预热：视图是首次用才建的，把最常用的几种提前建掉
        self._warm_left = max(0, int(cfg.ui_warm_views))
        self._warm_keys: list[str] = []
        self._warm_started = False
        self.state = KnowledgeState(cfg.data_dir / "knowledge_ui.json", self.root)
        self.watcher = KnowledgeWatcher(self)
        # 搜索缓存跟着页面走：目录变化、自身保存、切库都要主动失效
        disk_cache = None
        if cfg.search_disk_cache and cfg.search_disk_cache_mb > 0:
            disk_cache = DiskTextCache(
                cfg.data_dir / "search_cache.json",
                max_bytes=cfg.search_disk_cache_mb * 1024 * 1024,
            )
        self.search_cache = SearchCache(
            max_files=cfg.search_cache_files,
            max_bytes=cfg.search_cache_mb * 1024 * 1024,
            disk=disk_cache,
        )
        self._saved_stats: dict[Path, tuple[int, int]] = {}
        self._link_index: KnowledgeIndex | None = None
        self._side_width = 260
        self._build()
        self.document.clear_current_doc()
        self._load_root()

    # ---------- 构建 ----------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.sidebar = KnowledgeSidebar(self)
        self.side = self.sidebar
        self.tree = self.sidebar.tree
        self.root_label = self.sidebar.root_label
        self.new_btn = self.sidebar.new_btn
        self.refresh_btn = self.sidebar.refresh_btn

        self.document = KnowledgeDocument(self, self)
        self.stack = self.document
        self.editor_page = self.document.editor_page
        self.empty_page = self.document.empty_page
        self.inner = self.document.inner
        self.favorite_btn = self.document.favorite_btn
        self.outline_btn = self.document.outline_btn
        self.dirty_dot = self.document.dirty_dot
        self.empty_hint = self.document.empty_hint
        self.choose_btn = self.document.choose_btn
        self.search_view = SearchResults(self)
        self.document.addWidget(self.search_view)

        splitter = QSplitter(Qt.Horizontal, self)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(6)
        splitter.addWidget(self.sidebar)
        splitter.addWidget(self.document)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([260, 860])
        splitter.splitterMoved.connect(self._on_splitter_moved)
        self._side_save_timer = QTimer(self)
        self._side_save_timer.setSingleShot(True)
        self._side_save_timer.setInterval(400)
        self._side_save_timer.timeout.connect(self._persist_side_width)
        saved = self.state.side_width()
        if saved:
            self._side_width = saved
            splitter.setSizes([saved, max(860, saved)])
        self.splitter = splitter
        outer.addWidget(splitter, 1)

        self.sidebar.rootSwitchRequested.connect(self.choose_root)
        self.sidebar.newRequested.connect(self._show_new_menu)
        self.sidebar.reloadRequested.connect(self.reload_tree)
        self.sidebar.revealRequested.connect(self.reveal_root)
        self.sidebar.fileActivated.connect(self._open_any)
        self.sidebar.itemRenameRequested.connect(self._apply_item_rename)
        self.sidebar.contextMenuRequested.connect(self._tree_menu)
        self.sidebar.modeChanged.connect(self._on_view_changed)
        self.sidebar.settingsRequested.connect(self.aboutRequested)
        self.sidebar.searchRequested.connect(self._run_side_search)
        self.sidebar.searchCleared.connect(self._leave_search)
        self.sidebar.folderExpanded.connect(self.watcher.watch_directory)
        self.document.fileOpened.connect(self._on_file_opened)
        self.document.fileClosed.connect(self._sync_empty_hint)
        self.document.favoriteRequested.connect(self._on_favorite_requested)
        self.external = file_ops.ExternalChange(self)
        self.document.fileSaved.connect(self.external.self_saved)
        self.watcher.directoryChanged.connect(self.external.directory_changed)
        self.watcher.fileChanged.connect(self.external.file_changed)

        # 最近视图点击后列表会重排，重建得等鼠标事件收尾，否则高亮按旧行号落错文件
        self._recent_select: Path | None = None
        self._recent_timer = QTimer(self)
        self._recent_timer.setSingleShot(True)
        self._recent_timer.timeout.connect(self._flush_recent_refresh)

        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self.save)
        self.actions = TreeActions(self)
        # 页面自己也要先铺一次底色（侧栏 / 文档区 / 搜索页），
        # 否则首帧跟系统窗口灰同色，看不出分区
        self.apply_theme()

    # ---------- 兼容属性 ----------
    # 视图是惰性创建的（打开对应格式才有），所以这几个别名做成转发属性，
    # 不能在 __init__ 里就取一次快照
    @property
    def text_view(self):
        return self.document.text_view

    @property
    def editor(self):
        return self.document.editor

    @property
    def code_view(self):
        return self.document.code_view

    @property
    def image_view(self):
        return self.document.image_view

    @property
    def current_path(self) -> Path | None:
        return self.document.current_path

    @current_path.setter
    def current_path(self, path: Path | None) -> None:
        self.document.current_path = path

    @property
    def dirty(self) -> bool:
        return self.document.dirty

    @dirty.setter
    def dirty(self, value: bool) -> None:
        self.document.dirty = value

    @property
    def current_view(self) -> FormatView | None:
        """当前显示的格式视图，转发给 document。截图工装用它取当前视图。"""
        return self.document.current_view

    # ---------- 第二栏显隐 ----------
    def _on_splitter_moved(self, _pos: int, _index: int) -> None:
        width = self.sidebar.width()
        if width > 0:
            self._side_width = width
        self._side_save_timer.start()

    def _persist_side_width(self) -> None:
        if self.sidebar.isHidden():
            return
        self.state.save_side_width(self.sidebar.width())

    def toggle_side(self) -> None:
        self.set_side_visible(self.side.isHidden())

    def set_side_visible(self, visible: bool) -> None:
        if visible:
            self.side.setVisible(True)
            total = max(sum(self.splitter.sizes()), 400)
            width = self.state.side_width() or getattr(self, "_side_width", 272)
            self.splitter.setSizes([width, max(1, total - width)])
        else:
            if not self.side.isHidden() and self.side.width() > 0:
                self._side_width = max(self.side.width(), 190)
            self.side.setVisible(False)

    # ---------- 根目录 ----------
    def _load_root(self) -> None:
        self.state.set_root(self.root)
        self._link_index = None
        self.sidebar.set_mode("files", emit=False)
        self.sidebar.set_root(self.root)
        self._sync_empty_hint()
        if not self.root:
            self.stack.setCurrentWidget(self.empty_page)
            self.watcher.reset(None, [], None)
            return

        self.reload_tree()
        if self.current_path and self.current_path.exists():
            self.open_file(self.current_path)
        else:
            self.stack.setCurrentWidget(self.empty_page)

    def _sync_empty_hint(self) -> None:
        """空态文案：没选库就引导选库；选了库就提示从左侧挑文件，别留一块空白。"""
        if self.root is None:
            self.empty_hint.setText("还没有选择知识库文件夹")
            self.choose_btn.setVisible(True)
        else:
            self.empty_hint.setText("从左侧选一个文件开始阅读")
            self.choose_btn.setVisible(False)

    # ---------- 链接索引 / 定位 ----------
    def link_index(self) -> KnowledgeIndex | None:
        if self.root is None:
            return None
        if self._link_index is None or self._link_index.root != self.root:
            self._link_index = KnowledgeIndex(self.root)
        return self._link_index

    def invalidate_links(self) -> None:
        if self._link_index is not None:
            self._link_index.invalidate()

    def reveal_path(self, path: Path) -> None:
        """面包屑目录段：切回文件树，展开并选中该目录。"""
        if not self.root:
            return
        path = Path(path)
        if path.is_dir():
            changed = self.sidebar.mode != "files"
            self.sidebar.set_mode("files")
            if changed:
                self.reload_tree()
            self.sidebar.reveal_dir(path)
        elif path.is_file():
            self.open_file(path)

    def prompt_root_if_missing(self) -> None:
        if self.root is None:
            self.choose_root()

    def choose_root(self) -> None:
        start = str(self.root) if self.root else str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "选择知识库文件夹", start)
        if not chosen:
            return
        if not self.save_if_dirty():
            return
        self.document.capture_current_position()
        config.save_knowledge_root(chosen)
        self.root = Path(chosen)
        self.search_cache.invalidate()  # 换库：旧结果一条都不能带过来
        self.document.clear_current_doc()
        self._load_root()

    def reveal_root(self) -> None:
        if not self.root:
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(self.root))  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.run(["open", str(self.root)], check=False)
            else:
                subprocess.run(["xdg-open", str(self.root)], check=False)
        except Exception:
            toast(self, "打不开：没能调用系统文件管理器", 2000)

    # ---------- 文件树 ----------
    def reload_tree(self, select_path: Path | None = None) -> None:
        self.invalidate_links()
        if not self.root:
            self.sidebar.reload(None)
            self.watcher.reset(None, [], None)
            return
        target = self.current_path if select_path is None else select_path
        self.sidebar.reload(
            self.root,
            target,
            mode=self.sidebar.mode,
            recent=self.state.recent_paths(),
            favorites=self.state.favorite_paths(),
        )
        self.watcher.reset(self.root, self.sidebar.loaded_dirs(), self.current_path)

    def _on_view_changed(self, _mode: str) -> None:
        self.reload_tree(select_path=self.current_path)

    def _on_file_opened(self, path: Path) -> None:
        self.state.touch_recent(path)
        self.state.flush()
        self.document.set_favorite(self.state.is_favorite(path))
        self.watcher.watch_file(path)
        if self.sidebar.mode != "files":
            self._recent_select = path
            self._recent_timer.start()

    def _flush_recent_refresh(self) -> None:
        if self._recent_select and self.sidebar.mode != "files":
            self.reload_tree(select_path=self._recent_select)

    # 兼容旧回调名：真正的处理在 `file_ops.ExternalChange`
    def _on_external_directory(self, path: Path) -> None:
        self.search_cache.invalidate(root=self.root)
        self.external.directory_changed(path)

    # ---------- 首帧后的空闲预热 ----------
    def showEvent(self, event):  # noqa: N802 - Qt 接口
        super().showEvent(event)
        if self._warm_started or self._warm_left <= 0:
            return
        self._warm_started = True
        # 等首帧画完再动手：预热是给别人省时间的，不能自己抢首帧
        QTimer.singleShot(700, self._warm_next)

    def _warm_keys_from_recent(self) -> list[str]:
        """最近打开过的文件后缀决定的格式，按最近使用顺序去重。"""
        keys: list[str] = []
        for path in self.state.recent_paths():
            handler = handler_for(path)
            if handler is None or handler.key in keys:
                continue
            keys.append(handler.key)
        return keys

    def _warm_next(self) -> None:
        """一次只建一个视图，中间让事件循环喘气；用户已经在看文件就整体放弃。"""
        if self._warm_left <= 0 or self.document.current_path is not None:
            self._warm_left = 0
            self._warm_keys.clear()
            return
        if not self._warm_keys:
            self._warm_keys = self._warm_keys_from_recent()
        while self._warm_keys and self._warm_left > 0:
            key = self._warm_keys.pop(0)
            self._warm_left -= 1
            if self.document.warm_view(key):
                QTimer.singleShot(120, self._warm_next)
                return
        self._warm_left = 0

    def _on_self_saved(self, path: Path) -> None:
        # 自己保存也要失效：不然后续搜索还会拿到改之前的正文
        self.search_cache.invalidate(path=path)
        self.external.self_saved(path)

    def _on_external_file(self, path: Path) -> None:
        self.search_cache.invalidate(path=path)
        self.external.file_changed(path)

    def _on_favorite_requested(self, path: Path | None) -> None:
        if not path or not path.is_file():
            return
        active = self.state.toggle_favorite(path)
        self.state.flush()
        self.document.set_favorite(active)
        if self.sidebar.mode == "favorites":
            self.reload_tree(select_path=self.current_path)
        toast(self, f"{'已收藏' if active else '已取消收藏'} {path.name}", 1400)

    # ---------- 状态与阅读位置 ----------
    def position_for(self, path: Path) -> dict | None:
        return self.state.position(path)

    def store_position(self, path: Path, state: dict) -> None:
        self.state.save_position(
            path,
            cursor=int(state.get("cursor", 0)),
            scroll=int(state.get("scroll", 0)),
        )
        self.state.flush()

    def flush_state(self) -> None:
        self.document.capture_current_position()
        self.state.flush()

    def shutdown(self) -> None:
        """关窗前调用：先作废在跑的搜索，避免窗口销毁后仍有结果回来。"""
        self.search_view.cancel()
        # 落盘缓存写回：正常退出不丢已扫到的正文
        self.search_cache.flush()

    def _find_item(self, path: Path):
        return self.sidebar.find_item(path)

    # ---------- 重命名 ----------
    def rename_path_silent(self, old: Path, new_name: str) -> Path | None:
        return file_ops.rename_path(self, old, new_name)

    # 兼容旧方法名
    _rename_path_silent = rename_path_silent

    def _apply_item_rename(self, item, old: Path, new_name: str) -> None:
        file_ops.apply_item_rename(self, item, old, new_name)

    # ---------- 侧栏搜索 ----------
    def _run_side_search(self, keyword: str) -> None:
        if not keyword:
            self._leave_search()
            return
        self.search_view.search(keyword)
        self.document.setCurrentWidget(self.search_view)

    def _leave_search(self) -> None:
        self.search_view.clear()
        if self.document.currentWidget() is self.search_view:
            self.document.setCurrentWidget(
                self.document.editor_page if self.current_path else self.document.empty_page
            )

    # ---------- 打开文件 ----------
    def _open_any(self, path: Path) -> None:
        self.document.open_any(path)

    def open_file(self, path: Path) -> None:
        self.document.open_any(path)

    def open_search(self, path: Path, keyword: str = "", line: int = 0, sheet: int = 0) -> None:
        """从搜索结果打开：落到原文并高亮全部命中。"""
        self.document.open_any(path)
        if keyword and line > 0:
            self.document.reveal_search(path, keyword, line, sheet)

    def open_image(self, path: Path) -> None:
        self.document.open_any(path)

    def _show_notice(self, path: Path) -> None:
        self.document.show_notice(path)

    # ---------- 保存 ----------
    def save(self, silent: bool = False) -> bool:
        return self.document.save(silent)

    def save_if_dirty(self) -> bool:
        return self.document.save_if_dirty()

    def apply_theme(self) -> None:
        # 页面底色走 palette：控点级整张表会以页面为根重抛光整棵树（含 13 个视图）
        fill_background(self, palette()["card"])
        self.document.apply_theme()
        self.sidebar.apply_theme()
        self.search_view.apply_theme()

    # ---------- 新建 / 右键 ----------
    def _show_new_menu(self) -> None:
        self.actions.show_new_menu()

    def new_note(self) -> None:
        self.actions.new_note()

    def new_folder(self) -> None:
        self.actions.new_folder()

    def rename_file(self) -> None:
        self.actions.rename_file()

    def _tree_menu(self, position) -> None:
        self.actions.tree_menu(position)

    def _delete_any(self, path: Path) -> None:
        self.actions.delete_any(path)
