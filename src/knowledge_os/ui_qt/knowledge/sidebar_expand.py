"""知识库文件树的展开状态：重建前后按路径保存与恢复。

目录事件（macOS 写 `.DS_Store`、目录 mtime 变化）可能触发整棵树重建，
重建后必须按路径把用户已展开的文件夹重新展开，否则表现为“展开一下就合上”。
"""

from __future__ import annotations

from pathlib import Path


def expanded_paths(tree, role_kind: int, role_path: int) -> list[Path]:
    """收集当前所有已展开的文件夹路径，按层级从浅到深。"""
    found: list[Path] = []
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while stack:
        item = stack.pop()
        if item is None:
            continue
        stack.extend(item.child(i) for i in range(item.childCount()))
        if not item.isExpanded():
            continue
        if item.data(0, role_kind) == "folder":
            found.append(Path(item.data(0, role_path)))
    found.sort(key=lambda path: len(path.parts))
    return found


def restore_expanded(sidebar, paths: list[Path]) -> None:
    """按路径重新展开；节点已随重建消失时安静跳过。"""
    for path in paths:
        item = sidebar._find_loaded(path)
        if item is None:
            item = sidebar.ensure_path(path)
        if item is None:
            continue
        try:
            if not item.isExpanded():
                item.setExpanded(True)
        except RuntimeError:
            continue


def apply_click(sidebar, pos, role_dir: int, role_path: int) -> None:
    """单击文件夹行：以按下时记录的状态为准，延迟一拍应用取反后的目标。"""
    if sidebar._press_pos is None or sidebar._press_path is None or sidebar._press_expanded is None:
        return
    press = sidebar._press_pos
    if abs(pos.x() - press.x()) > 4 or abs(pos.y() - press.y()) > 4:
        return
    item = sidebar.tree.itemAt(pos)
    if item is None or not bool(item.data(0, role_dir)):
        return
    if Path(item.data(0, role_path)) != sidebar._press_path:
        return
    if pos.x() < sidebar.tree.visualItemRect(item).left():
        return
    sidebar._deferred.set_later(sidebar._press_path, not sidebar._press_expanded)


__all__ = ["apply_click", "expanded_paths", "restore_expanded"]
