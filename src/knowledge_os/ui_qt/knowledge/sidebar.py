"""知识库第二栏：知识库名、视图切换、目录树与懒加载。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QItemSelectionModel, QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...design.widgets import hint_label
from ..common import clip
from ..theme import SPACE_S, SPACE_XS
from .flat import configure_columns, count_actual
from .sidebar_build import (
    ROLE_DEPTH,
    ROLE_DIR,
    ROLE_KIND,
    ROLE_LOADED,
    ROLE_PATH,
    TreeBuilder,
)
from .sidebar_deferred import DeferredTreeActions
from .sidebar_expand import (
    apply_click,
    expanded_paths as collect_expanded,
    restore_expanded as apply_expanded,
)
from .sidebar_header import (
    build_sidebar_footer,
    build_sidebar_header,
    style_search_box,
)
from .sidebar_reveal import reveal_dir as reveal_dir_in_tree
from .sidebar_style import apply_theme, apply_tree_style


class KnowledgeSidebar(QWidget):
    """文件树面板：目录展示、视图切换、懒加载与鼠标手势。

    真正改磁盘、打开文档、弹右键菜单仍由页面处理，通过信号把路径和事件传出去。
    """

    rootSwitchRequested = Signal()
    newRequested = Signal()
    reloadRequested = Signal()
    revealRequested = Signal()
    fileActivated = Signal(object)
    itemRenameRequested = Signal(object, object, str)
    contextMenuRequested = Signal(QPoint)
    modeChanged = Signal(str)
    folderExpanded = Signal(object)
    settingsRequested = Signal()
    searchRequested = Signal(str)
    searchCleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeSidebar")
        self.setMinimumWidth(190)
        self.root: Path | None = None
        self.mode = "files"
        self._recent: list[Path] = []
        self._favorites: list[Path] = []
        self._items = 0
        self._offsets: dict[Path, int] = {}
        self._loaded_dirs: set[Path] = set()
        self._press_pos = None
        self._press_button = Qt.NoButton
        self._press_path: Path | None = None
        self._press_expanded: bool | None = None
        self._skip_release = False
        self._suppress_item_signal = False

        box = QVBoxLayout(self)
        box.setContentsMargins(SPACE_S, SPACE_S, SPACE_S, SPACE_XS)
        box.setSpacing(SPACE_XS)

        bar, self.search_box, self.segments = build_sidebar_header(self)
        box.addLayout(bar)
        box.addWidget(self.search_box)
        box.addWidget(self.segments)
        emit = lambda: self.searchRequested.emit(self.search_box.text().strip())  # noqa: E731
        self.search_box.returnPressed.connect(emit)
        self.search_box.searchSignal.connect(lambda _text: emit())
        self.search_box.clearSignal.connect(self.searchCleared)

        self.tree = QTreeWidget(self)
        self.tree.setObjectName("knowledgeTree")
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(12)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setColumnCount(2)
        self.tree.setColumnHidden(1, True)
        self.tree.currentItemChanged.connect(self._on_current_item_changed)
        self.tree.itemChanged.connect(self._on_item_text_changed)
        self.tree.itemExpanded.connect(self._on_item_expanded)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.contextMenuRequested)
        self.tree.viewport().installEventFilter(self)
        self._deferred = DeferredTreeActions(
            self,
            self.tree,
            self._find_loaded,
            lambda item: item.data(0, ROLE_KIND) == "folder",
        )
        box.addWidget(self.tree, 1)

        self.status_label = hint_label(self)
        self.status_label.setObjectName("sidebarStatus")
        self.status_label.hide()
        box.addWidget(self.status_label)

        box.addLayout(build_sidebar_footer(self))
        self.builder = TreeBuilder(self)
        self._apply_tree_style()

    # ---------- 根目录与主题 ----------
    def set_root(self, root: Path | None) -> None:
        self.root = Path(root) if root else None
        if not root:
            self.root_label.setText("知识库")
            self.root_label.setToolTip("双击选择知识库文件夹")
            return
        self.root_label.setText(clip(Path(root).name or str(root), 22))
        self.root_label.setToolTip(f"{root}\n双击切换知识库")

    def apply_theme(self) -> None:
        apply_theme(self)
        style_search_box(self.search_box)

    def _apply_tree_style(self) -> None:
        apply_tree_style(self)

    # ---------- 视图切换 ----------
    def set_mode(self, mode: str, emit: bool = False) -> None:
        if mode not in {"files", "recent", "favorites"}:
            mode = "files"
        self.mode = mode
        self.segments.blockSignals(True)
        self.segments.setCurrentItem(mode)
        self.segments.blockSignals(False)
        if emit:
            self.modeChanged.emit(mode)

    def _on_mode_changed(self, mode: str) -> None:
        self.mode = mode
        self.modeChanged.emit(mode)

    # ---------- 目录树 ----------
    def reload(
        self,
        root: Path | None,
        current_path: Path | None = None,
        mode: str | None = None,
        recent: list[Path] | None = None,
        favorites: list[Path] | None = None,
    ) -> None:
        old_root = self.root
        if root is not None:
            self.set_root(root)
        elif self.root is not None:
            root = self.root
        if mode is not None:
            self.set_mode(mode)
        if recent is not None:
            self._recent = list(recent)
        if favorites is not None:
            self._favorites = list(favorites)

        # 整树重建会丢掉展开状态；同一根目录下先按路径记下，重建后再恢复。
        expanded: list[Path] = []
        if self.mode == "files" and self.root and self.root == old_root:
            expanded = collect_expanded(self.tree, ROLE_KIND, ROLE_PATH)

        self.tree.blockSignals(True)
        self.tree.clear()
        self._items = 0
        self._offsets.clear()
        self._loaded_dirs = {self.root} if self.root else set()
        self.set_status("")
        self._configure_columns()
        if root and Path(root).exists():
            if self.mode == "files":
                self.builder.load_page(None, Path(root), 1)
            elif self.mode == "recent":
                self.builder.populate_flat(self._recent, "暂无最近编辑")
            else:
                self.builder.populate_flat(self._favorites, "还没有收藏")
        self.tree.blockSignals(False)
        if expanded:
            apply_expanded(self, expanded)
        if current_path:
            self.select_path(current_path)

    def loaded_dirs(self) -> list[Path]:
        return sorted(self._loaded_dirs, key=lambda path: len(path.parts))

    def _configure_columns(self) -> None:
        configure_columns(self.tree, self.mode != "files")

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.status_label.setVisible(bool(text))

    # ---------- 懒加载 ----------
    def _on_item_expanded(self, item) -> None:
        if item.data(0, ROLE_KIND) != "folder":
            return
        if bool(item.data(0, ROLE_LOADED)):
            return
        path = Path(item.data(0, ROLE_PATH))
        depth = int(item.data(0, ROLE_DEPTH) or 0)
        item.setData(0, ROLE_LOADED, True)
        self._loaded_dirs.add(path)
        self.builder.load_page(item, path, depth + 1)
        self.folderExpanded.emit(path)

    def _on_item_clicked(self, item, _column: int) -> None:
        kind = item.data(0, ROLE_KIND)
        if kind != "load_more":
            return
        parent = item.parent()
        path = Path(item.data(0, ROLE_PATH))
        depth = int(item.data(0, ROLE_DEPTH) or 0)
        self.builder.load_page(parent, path, depth)

    def ensure_path(self, path: Path) -> QTreeWidgetItem | None:
        """把目标路径的父目录逐级加载出来，返回对应 item。"""
        if not self.root or self.mode != "files":
            return self._find_loaded(path)
        try:
            rel = Path(path).relative_to(self.root)
        except ValueError:
            return None
        parent = None
        directory = self.root
        depth = 0
        for index, part in enumerate(rel.parts):
            self.builder.load_all(parent, directory, depth + 1)
            child = self._child_named(parent, part)
            if child is None:
                return None
            if index == len(rel.parts) - 1:
                return child
            if not bool(child.data(0, ROLE_DIR)):
                return None
            directory = Path(child.data(0, ROLE_PATH))
            depth = int(child.data(0, ROLE_DEPTH) or 0)
            parent = child
        return None

    def _child_named(self, parent: QTreeWidgetItem | None, name: str):
        container = self.builder.container(parent)
        count = container.childCount() if parent else container.topLevelItemCount()
        for index in range(count):
            child = container.child(index) if parent else container.topLevelItem(index)
            if (
                child is not None
                and child.text(0) == name
                and child.data(0, ROLE_KIND) in {"file", "folder"}
            ):
                return child
        return None

    # ---------- 刷新单个目录 ----------
    def refresh_directory(self, directory: Path) -> bool:
        if not self.root or self.mode != "files" or directory == self.root:
            return False
        item = self._find_loaded(directory)
        if item is None or item.data(0, ROLE_KIND) != "folder":
            return False
        if not bool(item.data(0, ROLE_LOADED)):
            return False
        was_expanded = item.isExpanded()
        while item.childCount():
            item.takeChild(0)
        self._offsets = {
            key: value
            for key, value in self._offsets.items()
            if key != directory and directory not in key.parents
        }
        self._loaded_dirs = {
            path
            for path in self._loaded_dirs
            if path != directory and directory not in path.parents
        }
        depth = int(item.data(0, ROLE_DEPTH) or 0)
        self.builder.load_page(item, directory, depth + 1)
        self._items = self._count_items()
        item.setExpanded(was_expanded)
        return True

    def _count_items(self) -> int:
        return count_actual(self.tree, ROLE_KIND, {"file", "folder"})

    # ---------- 选择与查找 ----------
    def select_path(self, path: Path) -> None:
        item = self.find_item(path)
        if item is None:
            return
        previous = self._suppress_item_signal
        self._suppress_item_signal = True
        try:
            # 只按路径选中，不依赖行号：列表重排后同一下标已经是别的文件了
            index = self.tree.indexFromItem(item)
            self.tree.selectionModel().setCurrentIndex(
                index, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows
            )
            self.tree.scrollToItem(item)
        finally:
            self._suppress_item_signal = previous

    def find_item(self, path: Path):
        found = self._find_loaded(path)
        if found is not None:
            return found
        return self.ensure_path(path)

    def reveal_dir(self, path: Path) -> None:
        reveal_dir_in_tree(self, path)

    def _find_loaded(self, path: Path):
        target = str(path)
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            if item is None:
                continue
            if item.data(0, ROLE_KIND) in {"file", "folder"} and item.data(0, ROLE_PATH) == target:
                return item
            stack.extend(item.child(i) for i in range(item.childCount()))
        return None

    def current_item(self):
        return self.tree.currentItem()

    def set_suppressed(self, flag: bool) -> None:
        self._suppress_item_signal = flag

    # ---------- 鼠标手势 ----------
    def eventFilter(self, obj, event) -> bool:
        if obj is self.tree.viewport():
            if event.type() == QEvent.MouseButtonPress:
                self._press_pos = event.position().toPoint()
                self._press_button = event.button()
                self._press_path = None
                self._press_expanded = None
                self._skip_release = False
                if self._press_button == Qt.LeftButton:
                    item = self.tree.itemAt(self._press_pos)
                    if item is not None and bool(item.data(0, ROLE_DIR)):
                        self._press_path = Path(item.data(0, ROLE_PATH))
                        self._press_expanded = bool(item.isExpanded())
            elif event.type() == QEvent.MouseButtonDblClick:
                self._skip_release = True
            elif event.type() == QEvent.MouseButtonRelease:
                if not self._skip_release and self._press_button == Qt.LeftButton:
                    self._toggle_folder_at(event.position().toPoint())
                self._skip_release = False
                self._press_pos = None
                self._press_button = Qt.NoButton
                self._press_path = None
                self._press_expanded = None
        elif obj is self.root_label and event.type() == QEvent.MouseButtonDblClick:
            self.rootSwitchRequested.emit()
            return True
        return super().eventFilter(obj, event)

    def _toggle_folder_at(self, pos) -> None:
        apply_click(self, pos, ROLE_DIR, ROLE_PATH)

    # ---------- 事件转发 ----------
    def _on_current_item_changed(self, current, _previous) -> None:
        if current is None or self._suppress_item_signal:
            return
        kind = current.data(0, ROLE_KIND)
        if kind != "file" or bool(current.data(0, ROLE_DIR)):
            return
        self.fileActivated.emit(Path(current.data(0, ROLE_PATH)))

    def _on_item_text_changed(self, item, column: int) -> None:
        if column != 0 or self._suppress_item_signal or item is None:
            return
        if item.data(0, ROLE_KIND) not in {"file", "folder"}:
            return
        old = Path(item.data(0, ROLE_PATH))
        new_name = item.text(0).strip()
        if new_name == old.name:
            return
        self._deferred.rename_later(item, old, new_name)
