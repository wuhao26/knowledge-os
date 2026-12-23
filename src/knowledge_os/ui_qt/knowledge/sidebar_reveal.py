"""知识库文件树定位：展开父级链并选中目录。"""

from __future__ import annotations

from pathlib import Path


def reveal_dir(sidebar, path: Path) -> None:
    if sidebar.mode != "files":
        return
    if sidebar.root is not None and Path(path) == sidebar.root:
        sidebar.tree.setCurrentItem(None)
        sidebar.tree.scrollToTop()
        return
    item = sidebar.ensure_path(Path(path))
    if item is None:
        return
    parent = item.parent()
    while parent is not None:
        parent.setExpanded(True)
        parent = parent.parent()
    previous = sidebar._suppress_item_signal
    sidebar._suppress_item_signal = True
    try:
        sidebar.tree.setCurrentItem(item)
        sidebar.tree.scrollToItem(item)
    finally:
        sidebar._suppress_item_signal = previous


__all__ = ["reveal_dir"]
