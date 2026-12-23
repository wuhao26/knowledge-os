"""最近 / 收藏的扁平文件列表与目录树计数。"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtWidgets import QTreeWidgetItem

from ...design.widgets import file_icon
from ..common import clip


def _parent_hint(path: Path, root: Path | None) -> str:
    if not root:
        return ""
    try:
        parent = path.parent.relative_to(root)
    except ValueError:
        return ""
    text = "." if str(parent) == "." else parent.as_posix()
    return "根目录" if text == "." else clip(text, 18)


def flat_items(
    paths: list[Path],
    root: Path | None,
    make_item: Callable[[str, Path, str, int], QTreeWidgetItem],
) -> list[QTreeWidgetItem]:
    """最近 / 收藏列表：文件名 + 目录提示，第二列给路径线索。"""
    rows: list[QTreeWidgetItem] = []
    for path in paths:
        item = make_item(path.name, path, "file", 0)
        item.setText(1, _parent_hint(path, root))
        item.setIcon(0, file_icon(path))
        rows.append(item)
    return rows


def count_actual(tree, role_kind, kinds: set[str]) -> int:
    """按 kind 统计实际条目，跳过加载更多、空提示等标记行。"""
    count = 0
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while stack:
        item = stack.pop()
        if item is None:
            continue
        if item.data(0, role_kind) in kinds:
            count += 1
        stack.extend(item.child(i) for i in range(item.childCount()))
    return count


def has_child_kind(tree, parent, kind: str, role_kind) -> bool:
    container = tree if parent is None else parent
    count = container.topLevelItemCount() if parent is None else container.childCount()
    for index in range(count):
        child = container.topLevelItem(index) if parent is None else container.child(index)
        if child is not None and child.data(0, role_kind) == kind:
            return True
    return False


def configure_columns(tree, flat_mode: bool) -> None:
    tree.setColumnHidden(1, not flat_mode)
    tree.setColumnWidth(0, 152 if flat_mode else 210)
    if flat_mode:
        tree.setColumnWidth(1, 88)
