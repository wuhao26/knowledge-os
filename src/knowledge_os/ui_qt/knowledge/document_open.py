"""文档区的打开与定位：按格式选视图、双向链接跳转、搜索定位、清空与格式提示。

从 `knowledge/document.py` 拆出来。所有状态（当前视图、当前路径、脏标记）
仍挂在 `KnowledgeDocument` 上，这里只是把「什么时候切、切到哪」的流程写在一处。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QCursor, QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox

from ...design.widgets import toast
from ...formats import handler_for


def open_any(doc, path: Path) -> None:
    handler = handler_for(path)
    if handler is None:
        if doc.save_if_dirty():
            show_notice(doc, path)
        return
    open_with(doc, path, handler)


def open_with(doc, path: Path, handler) -> None:
    if not path.exists():
        if doc.save_if_dirty():
            clear(doc)
            toast(doc, f"文件不存在：{path}", 2500)
        return
    view = doc._ensure_view(handler)
    if view is None:
        if doc.save_if_dirty():
            show_notice(doc, path)
        return
    doc.capture_current_position()
    if not doc.save_if_dirty():
        return
    set_root = getattr(view, "set_attachment_root", None)
    if callable(set_root):
        set_root(doc.page.root)
    ok, message = view.open_path(path)
    if not ok:
        text = message or f"{path.name} 读取失败"
        # 手上正开着别的文档时，打不开新文件不该把它清掉：留着旧的，只弹一句提示
        keeps = bool(getattr(view, "keeps_content_on_failure", False))
        if doc.current_path is not None and (doc._view is not view or keeps):
            failure_bar(doc, text, path)
            return
        clear(doc)
        failure_bar(doc, text, path)
        return
    doc._handler = handler
    doc._view = view
    doc.current_path = path
    doc._external_conflict = False
    doc.dirty = False
    doc.reset_header(path)
    doc.apply_header(handler)
    doc.inner.setCurrentWidget(view)
    doc._restore_position(path)
    if doc.page.root:
        doc.page.sidebar.select_path(path)
    doc.fileOpened.emit(path)


def failure_bar(doc, message: str, path: Path):
    """「打不开」的告知框：带一枚「重新选择文件」，省一次翻侧栏。

    先前那种浮在窗口上的非模态提示条没有原生对应物。这里换成
    一个模态框：打不开文件本来就该停下来处理，而不是让提示自己飘走。
    """
    box = QMessageBox(doc.window())
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle("打不开这个文件")
    box.setText(message)
    again = box.addButton("重新选择文件", QMessageBox.ActionRole)
    box.addButton("关闭", QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is again:
        pick_again(doc, path)
    return None


def pick_again(doc, path: Path) -> None:
    """从提示框重选一个文件再开；取消就什么都不做。"""
    start = str(path.parent) if path is not None else ""
    chosen, _ = QFileDialog.getOpenFileName(doc, "选择文件", start)
    if chosen:
        open_any(doc, Path(chosen))


def export_bar(doc, path):
    """「已导出」提示：写到状态栏，路径同时在提示里，省得再去找文件。"""
    if path is None:
        return None
    path = Path(path)
    toast(doc, f"已导出：{path}", 5000)
    return None


def reveal_file(doc, path: Path) -> None:
    """在系统文件管理器里定位到这个文件（Windows 用 explorer /select,）。"""
    path = Path(path)
    if sys.platform == "win32":
        if path.exists():
            subprocess.Popen(["explorer", "/select,", str(path)])
        elif path.parent.exists():
            subprocess.Popen(["explorer", str(path.parent)])
        return
    folder = path if path.is_dir() else path.parent
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


def show_view_toast(doc, message: str) -> None:
    """视图层的「做成了」类提示（比如替换了几处）：写到状态栏。"""
    toast(doc, message, 2500)


def show_view_notice(doc, message: str) -> None:
    """视图层无法自己弹窗的事件（比如图片没存下来）由这里提示。"""
    toast(doc, f"没有完成：{message}", 3000)


def open_wiki(doc, name: str) -> None:
    """打开 [[双向链接]]：唯一命中直接开，多义给候选，找不到只提示。"""
    index = doc.page.link_index()
    if index is None or doc.current_path is None:
        toast(doc, "还没有知识库：先选择知识库文件夹再使用双向链接", 2200)
        return
    candidates = index.resolve(name, doc.current_path)
    if not candidates:
        toast(doc, f"没有找到笔记：「{name}」还没有对应文件", 2400)
        return
    if len(candidates) == 1:
        open_any(doc, candidates[0])
        return
    menu = QMenu(doc)
    for path in candidates:
        try:
            label = path.relative_to(index.root).as_posix()
        except ValueError:
            label = path.name
        action = menu.addAction(label)
        action.setData(str(path))
    chosen = menu.exec(QCursor.pos())
    if chosen is not None:
        open_any(doc, Path(chosen.data()))


def reveal_search(doc, path: Path, keyword: str, line: int = 0, sheet: int = 0) -> None:
    if doc.current_path != path:
        return
    reveal = getattr(doc._view, "reveal_search", None)
    if not callable(reveal):
        return
    try:
        reveal(keyword, line, sheet)
    except TypeError:
        reveal(keyword, line)


def clear(doc) -> None:
    doc._autosave.stop()
    doc.current_path = None
    doc._view = None
    doc._handler = None
    doc._external_conflict = False
    doc.dirty = False
    for button in (doc.favorite_btn, doc.preview_btn, doc.outline_btn):
        button.setVisible(False)
    doc.setCurrentWidget(doc.empty_page)
    doc.fileClosed.emit()


def show_notice(doc, path: Path) -> None:
    clear(doc)
    toast(doc, f"打不开这个格式：{path.name} 暂不支持打开，只列出、不打开", 2400)


__all__ = [
    "clear",
    "open_any",
    "open_wiki",
    "open_with",
    "reveal_search",
    "show_notice",
    "show_view_notice",
    "show_view_toast",
    "failure_bar",
    "pick_again",
    "export_bar",
    "reveal_file",
]
