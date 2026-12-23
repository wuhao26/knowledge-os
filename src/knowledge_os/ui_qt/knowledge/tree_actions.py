"""知识库目录的创建、重命名、删除与右键菜单，页面只做协调。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu
from send2trash import send2trash

from ...design.widgets import confirm, toast
from ...formats import is_viewable
from ...services import knowledge
from .dialogs import NameDialog


class TreeActions:
    def __init__(self, page):
        self.page = page

    def _target_dir(self) -> Path | None:
        if not self.page.root:
            return None
        item = self.page.sidebar.current_item()
        if item is not None:
            path = Path(item.data(0, Qt.UserRole))
            return path if path.is_dir() else path.parent
        return self.page.root

    def ensure_root(self) -> bool:
        toast(self.page, "还没有知识库：先选一个文件夹再新建内容", 2500)
        self.page.choose_root()
        return bool(self.page.root)

    def show_new_menu(self) -> None:
        menu = QMenu(self.page)
        for text, slot in (("新建笔记", self.new_note), ("新建文件夹", self.new_folder)):
            act = QAction(text, menu)
            act.triggered.connect(slot)
            menu.addAction(act)
        menu.exec(self.page.new_btn.mapToGlobal(self.page.new_btn.rect().bottomLeft()))

    def new_note(self) -> None:
        if not self.page.root and not self.ensure_root():
            return
        target = self._target_dir() or self.page.root
        dialog = NameDialog(self.page.window(), "新建笔记", "文件名，例如 读书笔记", "")
        if not dialog.exec() or not dialog.payload:
            return
        try:
            path = knowledge.new_note(target, dialog.payload)
        except OSError as exc:
            toast(self.page, f"创建失败：{exc}", 3000)
            return
        self.page.sidebar.set_mode("files", emit=False)
        self.page.reload_tree()
        self.page.open_file(path)

    def new_folder(self) -> None:
        if not self.page.root and not self.ensure_root():
            return
        target = self._target_dir() or self.page.root
        dialog = NameDialog(self.page.window(), "新建文件夹", "文件夹名", "")
        if not dialog.exec() or not dialog.payload:
            return
        try:
            knowledge.new_folder(target, dialog.payload)
        except OSError as exc:
            toast(self.page, f"创建失败：{exc}", 3000)
            return
        self.page.sidebar.set_mode("files", emit=False)
        self.page.reload_tree()

    def rename_file(self) -> None:
        path = self.page.current_path
        if path is None:
            return
        dialog = NameDialog(self.page.window(), "重命名", "新名称", path.name)
        if not dialog.exec() or not dialog.payload:
            return
        target = self.page.rename_path_silent(path, dialog.payload)
        if target is not None:
            self.page.reload_tree()
            self.page.sidebar.select_path(target)
            self.page.open_file(target)

    def rename_any(self, path: Path) -> None:
        dialog = NameDialog(self.page.window(), "重命名", "新名称", path.name)
        if not dialog.exec() or not dialog.payload:
            return
        target = self.page.rename_path_silent(path, dialog.payload)
        if target is not None:
            self.page.reload_tree()
            self.page.sidebar.select_path(target)

    def delete_any(self, path: Path) -> None:
        is_dir = path.is_dir()
        title = "删除文件夹" if is_dir else "删除文件"
        detail = (
            f"确定删除文件夹「{path.name}」？里面的所有内容都会一起移到系统回收站，"
            "可在回收站中恢复。"
            if is_dir
            else f"确定删除「{path.name}」？文件会移到系统回收站，可在回收站中恢复。"
        )
        if not confirm(self.page.window(), title, detail, ok="删除", cancel="取消"):
            return
        try:
            send2trash(str(path))
        except Exception as exc:
            toast(self.page, f"删除失败：{exc}", 3000)
            return
        self.page.invalidate_links()
        if self.page.state.has_root:
            self.page.state.forget_path(path)
            self.page.state.flush()
        current = self.page.current_path
        if current and (current == path or path in current.parents):
            self.page.document.clear_current_doc()
        self.page.reload_tree()

    def build_menu(self, path: Path | None) -> QMenu:
        """按路径搭一个右键菜单；菜单内容与「在哪弹、什么时候弹」分开，方便逐项核对。

        `path` 为 None（点在空白处）只给「刷新」。
        """
        menu = QMenu(self.page.tree)
        if path is None:
            act = QAction("刷新", menu)
            act.triggered.connect(self.page.reload_tree)
            menu.addAction(act)
            return menu
        path = Path(path)
        is_dir = path.is_dir()
        if not is_dir and is_viewable(path):
            act = QAction("打开", menu)
            act.triggered.connect(lambda: self.page._open_any(path))
            menu.addAction(act)
        if not is_dir:
            active = self.page.state.is_favorite(path)
            act = QAction("取消收藏" if active else "收藏", menu)
            act.triggered.connect(lambda: self.page._on_favorite_requested(path))
            menu.addAction(act)
        target = path if is_dir else path.parent
        sub = QMenu("新建", menu)
        act = QAction("新建笔记（.md）", sub)
        act.triggered.connect(lambda: self._new_note_in(target))
        sub.addAction(act)
        act = QAction("新建文件夹", sub)
        act.triggered.connect(lambda: self._new_folder_in(target))
        sub.addAction(act)
        menu.addMenu(sub)
        menu.addSeparator()
        act = QAction("重命名", menu)
        act.triggered.connect(lambda: self.rename_any(path))
        menu.addAction(act)
        act = QAction("删除", menu)
        act.triggered.connect(lambda: self.delete_any(path))
        menu.addAction(act)
        return menu

    def tree_menu(self, position) -> None:
        item = self.page.tree.itemAt(position)
        path = Path(item.data(0, Qt.UserRole)) if item is not None else None
        self.build_menu(path).exec(self.page.tree.viewport().mapToGlobal(position))

    def _new_note_in(self, directory: Path) -> None:
        self.page.tree.setCurrentItem(self.page._find_item(directory))
        self.new_note()

    def _new_folder_in(self, directory: Path) -> None:
        self.page.tree.setCurrentItem(self.page._find_item(directory))
        self.new_folder()
