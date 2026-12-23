"""磁盘侧的两个同步动作：改名（树 + 当前文档跟着走）、外部修改（树与文档刷新）。

从 `knowledge/page.py` 拆出来。页面还留着同名入口，但都只是转发到这里的函数，
真正的判断（重名、后缀、当前文档在不在这棵子树里）集中在本模块。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt

from ...design.widgets import toast


def rename_path(page, old: Path, new_name: str) -> Path | None:
    """改磁盘名并同步当前文档；失败弹提示返回 None。目录也走这一条。"""
    if new_name == old.name:
        return old
    if not new_name or any(ch in new_name for ch in '\\/:*?"<>|'):
        toast(page, '名称无效：文件名里不能出现 \\ / : * ? " < > |', 2200)
        return None
    if Path(new_name).suffix == "" and old.suffix and not old.is_dir():
        new_name += old.suffix
    target = old.with_name(new_name)
    if target.exists():
        toast(page, f"重名了：{new_name} 已经存在", 2200)
        return None
    # 先记下「当前文档是否在被改名的目录里」，改完 old 就不存在了
    moved_current = None
    if page.current_path:
        if page.current_path == old:
            moved_current = target
        elif old.is_dir() and old in page.current_path.parents:
            moved_current = target / page.current_path.relative_to(old)
    try:
        old.rename(target)
    except OSError as exc:
        toast(page, f"重命名失败：{exc}", 2500)
        return None
    if page.state.has_root:
        page.state.move_path(old, target)
        page.state.flush()
    if moved_current is not None:
        page.document.set_path(moved_current)
        page.document.sync_view_path(moved_current)
    return target


def apply_item_rename(page, item, old: Path, new_name: str) -> None:
    """树里就地改名后的收尾：失败回滚显示，成功重载并选中。"""
    page.sidebar.set_suppressed(True)
    try:
        target = rename_path(page, old, new_name)
        if target is None:
            item.setText(0, old.name)
            return
        item.setData(0, Qt.UserRole, str(target))
        page.reload_tree()
        page.sidebar.select_path(target)
    finally:
        page.sidebar.set_suppressed(False)


class ExternalChange:
    """文件监听回调：只改树、不打断正在编辑的内容。"""

    def __init__(self, page) -> None:
        self.page = page

    def directory_changed(self, path: Path) -> None:
        page = self.page
        path = Path(path)
        page.invalidate_links()
        if not path.exists() or path == page.root or page.sidebar.mode != "files":
            page.reload_tree()
            return
        if page.sidebar.refresh_directory(path):
            if page.current_path:
                page.sidebar.select_path(page.current_path)
            page.watcher.reset(page.root, page.sidebar.loaded_dirs(), page.current_path)

    def self_saved(self, path: Path) -> None:
        page = self.page
        try:
            stat = path.stat()
            page._saved_stats[Path(path)] = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            pass
        page.invalidate_links()
        page.watcher.ignore_file(path)

    def file_changed(self, path: Path) -> None:
        page = self.page
        if not page.current_path or Path(path) != page.current_path:
            return
        page.invalidate_links()
        try:
            stat = path.stat()
        except OSError:
            stat = None
        saved = page._saved_stats.get(Path(path))
        if stat is not None and saved == (stat.st_mtime_ns, stat.st_size):
            return
        if not path.exists():
            page.document.mark_external_change()
            return
        if page.document.dirty:
            page.document.mark_external_change()
        else:
            page.document.capture_current_position()
            page.document.reload_current()


__all__ = ["ExternalChange", "apply_item_rename", "rename_path"]
