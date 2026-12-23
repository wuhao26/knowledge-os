"""知识库侧栏的延迟树操作：跨事件循环不直接持有 QTreeWidgetItem。"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QTimer


class DeferredTreeActions:
    """目录刷新可能重建整棵树，延迟回调必须按路径或持久索引重新取节点。"""

    def __init__(
        self, owner, tree, resolve: Callable[[Path], object], is_folder: Callable[[object], bool]
    ):
        self._owner = owner
        self._tree = tree
        self._resolve = resolve
        self._is_folder = is_folder
        self._pending: dict[Path, bool] = {}
        self._scheduled: set[Path] = set()

    def set_later(self, path: Path, target: bool) -> None:
        self._pending[path] = target
        if path in self._scheduled:
            return
        self._scheduled.add(path)
        QTimer.singleShot(0, self._owner, lambda: self._apply_toggle(path))

    def _apply_toggle(self, path: Path) -> None:
        self._scheduled.discard(path)
        target = self._pending.pop(path, None)
        if target is None:
            return
        item = self._resolve(path)
        if item is None or not self._is_folder(item):
            return
        try:
            if bool(item.isExpanded()) != target:
                item.setExpanded(target)
        except RuntimeError:
            return

    def rename_later(self, item, old: Path, new_name: str) -> None:
        index = QPersistentModelIndex(self._tree.indexFromItem(item))
        QTimer.singleShot(0, self._owner, lambda: self._emit_rename(index, old, new_name))

    def _emit_rename(self, index: QPersistentModelIndex, old: Path, new_name: str) -> None:
        if not index.isValid():
            return
        item = self._tree.itemFromIndex(QModelIndex(index))
        if item is None:
            return
        self._owner.itemRenameRequested.emit(item, old, new_name)
