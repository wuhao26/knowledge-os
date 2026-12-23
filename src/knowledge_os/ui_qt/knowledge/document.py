"""知识库第三栏：格式视图栈、保存与预览。

页头已取消：文件名与三枚动作按钮都在标题栏上（文件卡片 + 右侧动作），正文直接顶着标题栏。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...design.widgets import confirm, folder_icon, hint_label, primary_button, toast
from ...formats import FormatView, handlers
from ..doc_actions import DocActions
from ..theme import (
    SPACE_S,
    SPACE_XS,
    fill_background,
    palette,
)
from ..title_card import TitleFileCard
from . import document_open
from .document_style import apply_theme


class KnowledgeDocument(QStackedWidget):
    """编辑器 / 空状态两层栈，负责文档生命周期与头部按钮。"""

    fileOpened = Signal(object)
    fileSaved = Signal(object)
    favoriteRequested = Signal(object)
    fileClosed = Signal()

    def __init__(self, page, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeDocument")
        self.page = page
        self._current_path: Path | None = None
        self._dirty = False
        self._external_conflict = False
        self._favorite = False
        self._handler = None
        self._view: FormatView | None = None
        self._views: dict[str, FormatView] = {}
        # 文档区至少留 320 宽，别被拖到只剩一条缝
        self.setMinimumWidth(320)

        self._build_title_chrome()
        self.editor_page = self._build_editor()
        self.empty_page = self._build_empty()
        self.addWidget(self.editor_page)
        self.addWidget(self.empty_page)

        self._autosave = QTimer(self)
        self._autosave.setSingleShot(True)
        self._autosave.setInterval(1200)
        self._autosave.timeout.connect(lambda: self.save(silent=True))

        # 建完先把底色铺上：原生控件不会自己给容器上色，
        # 不在这里算一次，首次显示就是系统窗口灰而不是纸张色
        self.apply_theme()

    # ---------- 构建 ----------
    def _build_title_chrome(self) -> None:
        """标题栏上的文件卡片与动作按钮（由主窗口插进 titleBar）。

        卡片自持文件名 / 未保存圆点 / 关闭，动作区自持收藏 / 预览 / 大纲；
        文档只负责按当前格式决定它们出不出现。
        """
        self.file_card = TitleFileCard()
        self.dirty_dot = self.file_card.dot
        self.actions = DocActions()
        self.favorite_btn = self.actions.favorite
        self.preview_btn = self.actions.preview
        self.outline_btn = self.actions.outline
        self.favorite_btn.clicked.connect(lambda: self.favoriteRequested.emit(self._current_path))
        self.preview_btn.clicked.connect(self.toggle_preview)
        self.outline_btn.clicked.connect(self.toggle_outline)

    def _build_editor(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        # 页头取消后正文直接顶着标题栏，只留一点上边距
        box.setContentsMargins(0, SPACE_S, 0, 0)
        box.setSpacing(SPACE_XS)

        self.inner = QStackedWidget(page)
        self._editor_box = box
        # 视图不预建：11 个视图一起建要 600ms 左右，
        # 而一次会话多数只用文本视图。第一次打开某种格式时由 _ensure_view 建，
        # 建好就留在 _views 里复用。
        text_handler = next((h for h in handlers() if h.key == "text"), None)
        if text_handler is not None:
            self._ensure_view(text_handler)
        box.addWidget(self.inner, 1)
        return page

    def _ensure_view(self, handler) -> FormatView | None:
        """按 handler 取视图：没有就现建一个，顺带接线与登记主题宿主。"""
        view = self._views.get(handler.key)
        if view is not None:
            return view
        # 父控件用栈本身：视图最终都在里面，_build_editor 期间 editor_page 还没赋值
        view = handler.create_view(self.inner)
        if view is None:
            return None
        self._views[handler.key] = view
        view.modified.connect(self.on_view_modified)
        if hasattr(view, "wikiRequested"):
            view.wikiRequested.connect(self.open_wiki)
        if hasattr(view, "pathRequested"):
            view.pathRequested.connect(self.open_any)
        if hasattr(view, "notice"):
            view.notice.connect(self._show_view_notice)
            if hasattr(view, "toast"):
                view.toast.connect(self._show_view_toast)
        if hasattr(view, "exported"):
            view.exported.connect(self._show_export_bar)
        if hasattr(view, "previewModeChanged"):
            view.previewModeChanged.connect(self._on_preview_mode_changed)
        if hasattr(view, "sidePanelChanged"):
            view.sidePanelChanged.connect(lambda *_: self._sync_outline_btn())
        self.inner.addWidget(view)
        return view

    def _build_empty(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.addStretch(1)
        self.empty_hint = hint_label(page)
        self.empty_hint.setAlignment(Qt.AlignCenter)
        box.addWidget(self.empty_hint)
        self.choose_btn = primary_button("选择知识库文件夹", page)
        self.choose_btn.setIcon(folder_icon())
        self.choose_btn.clicked.connect(self.page.choose_root)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.choose_btn)
        row.addStretch(1)
        box.addLayout(row)
        box.addStretch(2)
        return page

    # ---------- 属性 ----------
    @property
    def text_view(self):
        """文本视图；没打开过文本类文件时可能还没建（视图惰性创建）。"""
        return self._views.get("text")

    @property
    def editor(self):
        """文本视图里的编辑器，等价于 `text_view.editor`；没建视图时为 None。"""
        return getattr(self._views.get("text"), "editor", None)

    @property
    def code_view(self):
        return self._views.get("code")

    @property
    def image_view(self):
        return self._views.get("image")

    @property
    def current_path(self) -> Path | None:
        return self._current_path

    @current_path.setter
    def current_path(self, path: Path | None) -> None:
        self._current_path = path
        self._sync_dirty_dot()

    @property
    def dirty(self) -> bool:
        return self._dirty

    @dirty.setter
    def dirty(self, value: bool) -> None:
        self._dirty = bool(value)
        self._sync_dirty_dot()

    @property
    def external_conflict(self) -> bool:
        return self._external_conflict

    @property
    def current_view(self) -> FormatView | None:
        """当前正在显示的格式视图，没有打开文档时为 None。

        对外只读；`_view` 仍由 document_open 在包内直接赋值。
        """
        return self._view

    def warm_view(self, key: str) -> bool:
        """按格式 key 在空闲里预建视图，返回这次是否真建了。

        只给「首帧后的空闲预热」用：不切页、不动当前文档，纯粹把建视图与导入的
        那笔钱提前付掉（PDF / Office 这类重视图的顿挫都落在第一次点击上）。
        """
        if key in self._views or key == "text":
            return False
        handler = next((h for h in handlers() if h.key == key), None)
        if handler is None:
            return False
        return self._ensure_view(handler) is not None

    def _sync_dirty_dot(self) -> None:
        card = getattr(self, "file_card", None)
        if card is not None:
            card.set_dirty(bool(self._dirty and self._current_path))

    # ---------- 主题 ----------
    def apply_theme(self) -> None:
        """换深浅色后的重算：本区底色 + 各视图自己按色板烘出来的内容。

        原生控件由系统重绘，但 Markdown 预览的 HTML、代码高亮、图片与 PDF 的底板
        是照着色板画进内容里的，系统不会替我们改，得逐个视图叫醒。
        """
        apply_theme(self)
        for view in self._views.values():
            apply = getattr(view, "apply_theme", None)
            if callable(apply):
                apply()

    def _style_empty(self) -> None:
        """空状态页：提示色走系统占位色，底色跟着所在区域，主按钮由系统画。"""
        fill_background(self.empty_page, palette()["card"])

    # ---------- 打开 / 清空 ----------
    def open_any(self, path: Path) -> None:
        document_open.open_any(self, path)

    def open_with(self, path: Path, handler) -> None:
        document_open.open_with(self, path, handler)

    def _show_view_notice(self, message: str) -> None:
        document_open.show_view_notice(self, message)

    def _show_view_toast(self, message: str) -> None:
        document_open.show_view_toast(self, message)

    def _show_export_bar(self, path) -> None:
        """视图导出成功：提示条带「打开位置」，点一下就在文件管理器里定位。"""
        document_open.export_bar(self, path)

    def open_wiki(self, name: str) -> None:
        document_open.open_wiki(self, name)

    def reveal_search(self, path: Path, keyword: str, line: int = 0, sheet: int = 0) -> None:
        document_open.reveal_search(self, path, keyword, line, sheet)

    def clear_current_doc(self) -> None:
        document_open.clear(self)

    def show_notice(self, path: Path) -> None:
        document_open.show_notice(self, path)

    def apply_header(self, handler) -> None:
        self.favorite_btn.setVisible(self.current_path is not None)
        self._sync_favorite_btn()
        self._sync_outline_btn()
        self._sync_preview_btn()

    def _sync_outline_btn(self) -> None:
        """标题栏最右那枚侧栏开关：Markdown 大纲与各视图的侧栏共用。"""
        button = getattr(self, "outline_btn", None)
        if button is None:
            return
        view = self._view
        usable = getattr(view, "has_side_panel", None)
        available = (
            self.current_path is not None
            and hasattr(view, "toggle_side_panel")
            and (usable is None or bool(usable()))
        )
        button.setVisible(bool(available))
        if not available:
            return
        on = bool(view.side_panel_visible())
        title = view.side_panel_title()
        button.setChecked(on)
        button.setToolTip(f"隐藏{title}" if on else f"显示{title}")

    def _sync_preview_btn(self) -> None:
        button = getattr(self, "preview_btn", None)
        if button is None:
            return
        view = self._view
        available = (
            self.current_path is not None
            and self.current_path.suffix.lower() in {".md", ".markdown"}
            and hasattr(view, "toggle_preview")
        )
        button.setVisible(available)
        if not available:
            return
        mode = (
            view.preview_mode()
            if hasattr(view, "preview_mode")
            else ("split" if view.preview_visible() else "off")
        )
        # 三态循环：编辑 → 分屏 → 全屏 → 编辑，按钮的选中态与提示跟着下一站走
        tip = {
            "off": "分屏预览",
            "split": "全屏预览",
            "full": "回到编辑",
        }.get(mode, "分屏预览")
        button.setChecked(mode != "off")
        button.setToolTip(tip)

    def reset_header(self, path: Path) -> None:
        self._sync_dirty_dot()
        self._sync_view_inset()
        self.setCurrentWidget(self.editor_page)

    def _sync_view_inset(self) -> None:
        """文字类视图留一点上边距；整块画布类视图直接顶到标题栏。"""
        view = self._view
        top = 0 if getattr(view, "flush_top", False) else SPACE_S
        self._editor_box.setContentsMargins(0, top, 0, 0)

    def set_path(self, path: Path) -> None:
        self.current_path = path

    def sync_view_path(self, path: Path) -> None:
        view = self._view
        if view is None:
            return
        if hasattr(view, "path"):
            view.path = path
        if hasattr(view, "_path"):
            view._path = path

    # ---------- 收藏 ----------
    def set_favorite(self, active: bool) -> None:
        self._favorite = bool(active)
        self._sync_favorite_btn()

    def _sync_favorite_btn(self) -> None:
        if not hasattr(self, "favorite_btn"):
            return
        self.favorite_btn.setChecked(self._favorite)
        self.favorite_btn.setToolTip("取消收藏" if self._favorite else "收藏")
        self.favorite_btn.setVisible(self.current_path is not None)

    # ---------- 阅读位置 ----------
    def capture_current_position(self) -> None:
        if not self.current_path or self._view is None:
            return
        capture = getattr(self._view, "capture_position", None)
        if not callable(capture):
            return
        state = capture()
        if state:
            self.page.store_position(self.current_path, state)

    def _restore_position(self, path: Path) -> None:
        position = self.page.position_for(path)
        restore = getattr(self._view, "restore_position", None)
        if position and callable(restore):
            restore(position)

    def reload_current(self) -> None:
        """磁盘内容变化且本地未修改时，重新读入当前文档。"""
        path = self.current_path
        if not path or self._handler is None or self._view is None:
            return
        set_root = getattr(self._view, "set_attachment_root", None)
        if callable(set_root):
            set_root(self.page.root)
        ok, message = self._view.open_path(path)
        if not ok:
            toast(self, f"重新加载失败：{message}")
            return
        self._external_conflict = False
        self.dirty = False
        self.reset_header(path)
        self.apply_header(self._handler)
        self.inner.setCurrentWidget(self._view)
        self._restore_position(path)

    # ---------- 保存 / 预览 ----------
    def on_view_modified(self) -> None:
        self.dirty = bool(self._view and self._view.is_dirty())
        if self.dirty and not self._external_conflict:
            self._autosave.start()
        else:
            self._autosave.stop()

    def save(self, silent: bool = False) -> bool:
        if not self._view or not self.current_path:
            return True
        if not self._view.is_dirty():
            self.dirty = False
            self._external_conflict = False
            return True
        if self._external_conflict:
            if silent:
                return False
            if not confirm(
                self.window(),
                "文件已在外部修改",
                "磁盘上的文件已经被其它程序改过。继续保存会用当前编辑内容覆盖磁盘。",
                ok="覆盖保存",
                cancel="取消",
            ):
                return False
        ok, message = self._view.save()
        if not ok:
            self.dirty = True
            toast(self, f"保存失败：{message}")
            return False
        self.dirty = False
        self._external_conflict = False
        if not silent:
            toast(self, f"已保存 {self.current_path.name}", 1200)
        self.fileSaved.emit(self.current_path)
        return True

    def save_if_dirty(self) -> bool:
        if self._external_conflict and self.dirty:
            return self.save(silent=False)
        if self.dirty or (self._view is not None and self._view.is_dirty()):
            return self.save(silent=True)
        return True

    def mark_external_change(self) -> None:
        if self._external_conflict:
            return
        self._external_conflict = True
        self._autosave.stop()
        toast(self, "文件已在外部修改，自动保存已暂停；继续保存前会确认是否覆盖磁盘内容", 5000)

    # ---------- 侧栏（大纲 / 属性面板） ----------
    def toggle_outline(self) -> None:
        view = self._view
        if view is None or not hasattr(view, "toggle_side_panel"):
            return
        view.toggle_side_panel()
        self._sync_outline_btn()

    # ---------- 预览 ----------
    def _on_preview_mode_changed(self, _mode: str = "") -> None:
        """视图内部改预览态（点按钮、全屏里按 Esc）时同步按钮图标与提示。"""
        self._sync_preview_btn()

    def toggle_preview(self) -> None:
        view = self._view
        if view is None or not hasattr(view, "toggle_preview"):
            return
        view.toggle_preview()
        self._sync_preview_btn()
