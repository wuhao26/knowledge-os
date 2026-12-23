"""目录树的构建：分批加载、占位 / 更多标记行、扁平列表与整目录递归展开。

从 `knowledge/sidebar.py` 拆出来。这里只碰 `QTreeWidget` 与磁盘条目，不处理
鼠标手势、信号与页面联动；`_items` / `_offsets` / `_loaded_dirs` 这些计数状态
仍挂在侧栏实例上，构建器只负责按规则往树里塞节点。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTreeWidgetItem

from ...design.widgets import file_icon, folder_icon
from ...services import knowledge
from .flat import flat_items, has_child_kind

PAGE_SIZE = 250
MAX_ITEMS = 4000
MAX_DEPTH = 8
ROLE_PATH = Qt.UserRole
ROLE_DIR = Qt.UserRole + 1
ROLE_KIND = Qt.UserRole + 2
ROLE_DEPTH = Qt.UserRole + 3
ROLE_LOADED = Qt.UserRole + 4


class TreeBuilder:
    """把一批磁盘条目铺进侧栏的树里。"""

    def __init__(self, side) -> None:
        self.side = side
        self.tree = side.tree

    # ---------- 节点与容器 ----------
    def container(self, parent):
        return self.tree if parent is None else parent

    def append(self, parent, item) -> None:
        container = self.container(parent)
        if parent is None:
            container.addTopLevelItem(item)
        else:
            container.addChild(item)

    def item(self, text: str, path: Path, kind: str, depth: int = 0) -> QTreeWidgetItem:
        item = QTreeWidgetItem([text])
        item.setData(0, ROLE_PATH, str(path))
        item.setData(0, ROLE_DIR, kind == "folder")
        item.setData(0, ROLE_KIND, kind)
        item.setData(0, ROLE_DEPTH, depth)
        item.setToolTip(0, str(path))
        return item

    def marker(
        self, parent: QTreeWidgetItem | None, text: str, path: Path, kind: str, depth: int = 0
    ) -> QTreeWidgetItem:
        item = self.item(text, path, kind, depth)
        item.setFlags(Qt.ItemIsEnabled if kind == "load_more" else Qt.NoItemFlags)
        item.setFirstColumnSpanned(parent is None)
        self.append(parent, item)
        return item

    def remove_markers(self, parent: QTreeWidgetItem | None) -> None:
        count = self.tree.topLevelItemCount() if parent is None else parent.childCount()
        for index in range(count - 1, -1, -1):
            child = self.tree.topLevelItem(index) if parent is None else parent.child(index)
            if child is None or child.data(0, ROLE_KIND) not in {"placeholder", "load_more"}:
                continue
            if parent is None:
                self.tree.takeTopLevelItem(index)
            else:
                parent.takeChild(index)

    # ---------- 分批加载 ----------
    def load_page(self, parent: QTreeWidgetItem | None, directory: Path, depth: int) -> bool:
        side = self.side
        if depth > MAX_DEPTH:
            if not self.has_kind(parent, "depth"):
                self.marker(parent, "层级过深，未继续加载", directory, "depth", depth)
            return False
        entries = knowledge.list_entries(directory)
        offset = side._offsets.get(directory, 0)
        if offset >= len(entries):
            return False
        self.remove_markers(parent)
        capacity = max(0, MAX_ITEMS - side._items)
        batch = entries[offset : offset + min(PAGE_SIZE, capacity)]
        for entry in batch:
            self.add_item(parent, entry, depth)
        loaded = offset + len(batch)
        side._offsets[directory] = loaded
        if loaded < len(entries):
            if capacity == 0:
                side.set_status(f"已显示 {MAX_ITEMS} 项，达到上限，其余未加载")
            else:
                self.marker(
                    parent,
                    f"加载更多（剩余 {len(entries) - loaded} 项）",
                    directory,
                    "load_more",
                    depth,
                )
        return bool(batch)

    def has_kind(self, parent: QTreeWidgetItem | None, kind: str) -> bool:
        return has_child_kind(self.tree, parent, kind, ROLE_KIND)

    def add_item(self, parent: QTreeWidgetItem | None, entry: dict, depth: int) -> None:
        side = self.side
        if side._items >= MAX_ITEMS:
            return
        item = self.item(
            entry["name"], entry["path"], "folder" if entry["is_dir"] else "file", depth
        )
        item.setFlags(item.flags() | Qt.ItemIsEditable)
        if entry["is_dir"]:
            item.setIcon(0, folder_icon())
            item.setData(0, ROLE_LOADED, False)
            item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
            self.append(parent, item)
            item.setExpanded(False)
            if depth >= MAX_DEPTH:
                self.marker(item, "层级过深，未继续加载", entry["path"], "depth", depth)
            else:
                self.marker(item, "展开以加载", entry["path"], "placeholder", depth)
        else:
            # 文件图标取系统关联图标，与资源管理器一致
            item.setIcon(0, file_icon(entry["path"]))
            self.append(parent, item)
        side._items += 1

    def populate_flat(self, paths: list[Path], empty_text: str) -> None:
        side = self.side
        for item in flat_items(paths, side.root, self.item):
            self.tree.addTopLevelItem(item)
        if not paths:
            self.marker(None, empty_text, side.root or Path("."), "empty", 0)

    def load_all(self, parent: QTreeWidgetItem | None, directory: Path, depth: int) -> None:
        """把一个目录分页拉到底，供「按路径定位」用。"""
        side = self.side
        if depth > MAX_DEPTH:
            return
        side._offsets.setdefault(directory, 0)
        while side._items < MAX_ITEMS:
            if side._offsets[directory] >= len(knowledge.list_entries(directory)):
                break
            before = side._items
            self.load_page(parent, directory, depth)
            if side._items == before:
                break
        if parent is not None:
            parent.setData(0, ROLE_LOADED, True)
        side._loaded_dirs.add(directory)


def refresh_icons(tree) -> None:
    """切深浅色后重设树内已有节点的图标。

    图标现在取自系统关联图标（QFileIconProvider），深浅色与高对比度切换时系统
    自己会给新图，不需要按主题重烘；保留这个函数是为了让调用方无需判断分支。
    真要重取也应只在必要时做——重建树要重列目录、恢复展开，3000 节点要 1.4s。
    """


__all__ = [
    "MAX_DEPTH",
    "MAX_ITEMS",
    "PAGE_SIZE",
    "ROLE_DEPTH",
    "ROLE_DIR",
    "ROLE_KIND",
    "ROLE_LOADED",
    "ROLE_PATH",
    "TreeBuilder",
    "refresh_icons",
]
