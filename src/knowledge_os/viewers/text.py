"""文本类格式（Markdown / TXT / 代码等）：原文编辑 + 大纲 + 保存。

编辑区不做所见即所得，屏幕上就是文件里的 Markdown 源码；右侧大纲按原文解析
标题，点一下跳到对应行。Markdown 可以一键打开分屏预览：右边只读渲染，
滚动时按「最近的标题」把预览跟着带过去。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QSplitter, QVBoxLayout, QWidget

from ..services import knowledge
from ..ui_qt.source_edit import SourceEdit
from .base import FormatView
from .markdown_outline import headings
from .markdown_panel import MarkdownPanel
from .markdown_preview import MarkdownPreview
from .text_search import SearchController

PREVIEW_RATIO = 0.5

# 预览三态：编辑 → 分屏 → 全屏 → 编辑
PREVIEW_OFF = "off"
PREVIEW_SPLIT = "split"
PREVIEW_FULL = "full"


class TextView(FormatView, QWidget):
    modified = Signal()
    wikiRequested = Signal(str)
    notice = Signal(str)
    previewModeChanged = Signal(str)
    # 左侧大纲的显隐变了（标题栏那枚统一的侧栏开关据此刷新）
    sidePanelChanged = Signal(bool)

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.path: Path | None = None
        self.attachment_root: Path | None = None
        self._saved_text = ""
        self._newline = "\n"
        self._dirty = False
        self._headings: list[tuple[int, str, int]] = []
        self._preview_mode = PREVIEW_OFF
        # 全屏预览时编辑器隐藏，量不出顶行，用进全屏那一刻的行号顶上
        self._pinned_top: int | None = None

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)

        self.body = QWidget(self)
        body_box = QHBoxLayout(self.body)
        body_box.setContentsMargins(0, 0, 0, 0)
        body_box.setSpacing(0)

        self.split = QSplitter(Qt.Horizontal, self.body)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(6)

        self.editor = SourceEdit(self.split)
        self.editor.textChanged.connect(self._mark_dirty)
        self.editor.textChanged.connect(self._schedule_outline)
        self.editor.textChanged.connect(self._schedule_preview)
        self.editor.wikiRequested.connect(self.wikiRequested)
        self.editor.attachmentFailed.connect(self.notice)
        self.editor.verticalScrollBar().valueChanged.connect(self._schedule_sync)
        self.split.addWidget(self.editor)

        self.preview = MarkdownPreview(self.split)
        self.preview.hide()
        self.split.addWidget(self.preview)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 1)
        body_box.addWidget(self.split, 1)

        self.outline_panel = MarkdownPanel(self.body)
        self.outline_panel.hide()
        self.outline = self.outline_panel.outline
        self.outline_panel.headingActivated.connect(self._jump_to_heading)
        body_box.addWidget(self.outline_panel)
        box.addWidget(self.body, 1)

        # 底部状态条（行列号 / 字数）已取消，正文直接到底
        self.search = SearchController(self)
        # 全屏预览时用 Esc 回编辑
        self.preview.installEventFilter(self)

        self._outline_timer = QTimer(self)
        self._outline_timer.setSingleShot(True)
        self._outline_timer.setInterval(500)
        self._outline_timer.timeout.connect(self._refresh_outline)

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(250)
        self._preview_timer.timeout.connect(self._render_preview)

        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.setInterval(60)
        self._sync_timer.timeout.connect(self._sync_preview)

        self.outline_panel.apply_theme()

    # ---------- 预览 ----------
    def preview_visible(self) -> bool:
        return self._preview_mode != PREVIEW_OFF

    def preview_mode(self) -> str:
        return self._preview_mode

    def toggle_preview(self) -> bool:
        """编辑 → 分屏预览 → 全屏预览 → 编辑，返回当前是否在预览。"""
        if self._preview_mode == PREVIEW_OFF:
            if self.path is None or self.path.suffix.lower() not in {".md", ".markdown"}:
                return False
            self._set_preview_mode(PREVIEW_SPLIT)
        elif self._preview_mode == PREVIEW_SPLIT:
            self._set_preview_mode(PREVIEW_FULL)
        else:
            self._set_preview_mode(PREVIEW_OFF)
        return self.preview_visible()

    def _set_preview_mode(self, mode: str) -> None:
        if mode == self._preview_mode:
            return
        self._preview_mode = mode
        if mode == PREVIEW_OFF:
            self.preview.hide()
            self.editor.show()
            self._pinned_top = None
            self._apply_split()
        else:
            if mode == PREVIEW_FULL:
                # 编辑器马上要藏起来，之后算不出顶行，先把当前位置记下
                self._pinned_top = self.editor.cursorForPosition(QPoint(0, 0)).blockNumber()
            else:
                self._pinned_top = None
            self.editor.setVisible(mode == PREVIEW_SPLIT)
            self.preview.show()
            self._render_preview()
            if mode == PREVIEW_SPLIT:
                self._apply_split()
            else:
                # 编辑器让位，预览吃满整个分栏
                self.split.setSizes([0, max(self.split.width(), 400)])
                self._sync_preview()
        self.previewModeChanged.emit(mode)

    def _apply_split(self) -> None:
        total = max(self.split.width(), 400)
        half = int(total * PREVIEW_RATIO)
        self.split.setSizes([total - half, half])

    def eventFilter(self, obj, event) -> bool:
        """全屏预览时 Esc 直接回编辑。"""
        if (
            obj is self.preview
            and event.type() == QEvent.KeyPress
            and event.key() == Qt.Key_Escape
            and self._preview_mode == PREVIEW_FULL
        ):
            self._set_preview_mode(PREVIEW_OFF)
            return True
        return super().eventFilter(obj, event)

    def _schedule_preview(self) -> None:
        if self.preview_visible():
            self._preview_timer.start()

    def _render_preview(self) -> None:
        if not self.preview_visible():
            return
        base = self.path.parent if self.path else None
        text = self.editor.toPlainText()
        # 预览重排时顺手刷新标题行号，滚动同步才不会拿旧行号去比
        self._headings = headings(text)
        self.preview.set_source(text, base)
        self._sync_preview()

    def _schedule_sync(self) -> None:
        if self.preview_visible():
            self._sync_timer.start()

    def _top_block(self) -> int:
        """编辑区顶部所在的行号。全屏时编辑器是隐藏的，量不出坐标，用进全屏前的缓存。"""
        if self._pinned_top is not None:
            return self._pinned_top
        return self.editor.cursorForPosition(QPoint(0, 0)).blockNumber()

    def _sync_preview(self) -> None:
        """把预览带到编辑区顶部所在的那一节（按最近的标题锚点）。"""
        if not self.preview_visible():
            return
        top = self._top_block()
        text = self.editor.toPlainText()
        lines = text.count("\n") + 1
        if not self._headings:
            self.preview.scroll_ratio(top, lines)
            return
        index = 0
        for order, (_level, _title, line) in enumerate(self._headings, start=1):
            if line <= top:
                index = order
            else:
                break
        self.preview.scroll_to_heading(index)

    # ---------- 大纲 ----------
    def outline_visible(self) -> bool:
        return not self.outline_panel.isHidden()

    def toggle_outline(self) -> bool:
        visible = not self.outline_panel.isVisible()
        self.outline_panel.setVisible(visible)
        if visible:
            self._refresh_outline()
        return visible

    # 标题栏那枚统一的侧栏开关：Markdown 的大纲也叫侧栏
    def has_side_panel(self) -> bool:
        """纯文本没有大纲，只有 Markdown 才给这枚开关。"""
        return self.path is not None and self.path.suffix.lower() in {".md", ".markdown"}

    def side_panel_visible(self) -> bool:
        return self.outline_visible()

    def side_panel_title(self) -> str:
        return "大纲"

    def toggle_side_panel(self) -> None:
        self.toggle_outline()
        self.sidePanelChanged.emit(self.side_panel_visible())

    def _schedule_outline(self) -> None:
        if self.outline_visible():
            self._outline_timer.start()

    def _refresh_outline(self) -> None:
        self._headings = headings(self.editor.toPlainText())
        self.outline_panel.set_outline(self._headings)

    def _jump_to_heading(self, index, line: int | None = None) -> None:
        if line is None:
            payload = index.data(Qt.UserRole + 1) if index is not None else None
            if not payload:
                return
            index, line = payload
        block = self.editor.document().findBlockByNumber(line)
        if not block.isValid():
            return
        cursor = QTextCursor(block)
        self.editor.setTextCursor(cursor)
        self.editor.ensureCursorVisible()

    def _style_outline(self) -> None:
        self.outline_panel.apply_theme()

    # ---------- 接口 ----------
    def set_attachment_root(self, root: Path | None) -> None:
        """粘贴图片的存放根：知识库根目录下的 src/ 由编辑器自己创建。"""
        self.attachment_root = root
        self.editor.attachment_root = root

    def open_path(self, path: Path) -> tuple[bool, str]:
        try:
            text, self._newline = knowledge.read_text_info(path)
        except OSError as exc:
            return False, str(exc)
        self.path = path
        self.editor.note_path = path
        self._saved_text = text
        self._dirty = False
        self.search.close()
        self.editor.blockSignals(True)
        self.editor.setPlainText(text)
        self.editor.blockSignals(False)
        self._outline_timer.stop()
        self._headings = headings(text)
        self.editor.refresh_status()
        if path.suffix.lower() not in {".md", ".markdown"}:
            self.outline_panel.hide()
            self._set_preview_mode(PREVIEW_OFF)
        else:
            if self.outline_visible():
                self._refresh_outline()
            # 预览状态不跨文件继承，每篇都从编辑态开始
            self._set_preview_mode(PREVIEW_OFF)
        return True, ""

    def save(self) -> tuple[bool, str]:
        if self.path is None:
            return False, "没有打开的文件"
        try:
            knowledge.write_text(self.path, self.editor.toPlainText(), self._newline)
        except OSError as exc:
            return False, str(exc)
        self._saved_text = self.editor.toPlainText()
        self._dirty = False
        return True, ""

    def is_dirty(self) -> bool:
        return self._dirty

    # ---------- 阅读位置 ----------
    def capture_position(self) -> dict[str, int | bool]:
        return {
            "cursor": self.editor.textCursor().position(),
            "scroll": self.editor.verticalScrollBar().value(),
        }

    def restore_position(self, state: dict) -> None:
        try:
            cursor_pos = max(0, int(state.get("cursor", 0)))
            scroll = max(0, int(state.get("scroll", 0)))
        except (TypeError, ValueError):
            cursor_pos, scroll = 0, 0
        cursor_pos = min(cursor_pos, len(self.editor.toPlainText()))
        cursor = self.editor.textCursor()
        cursor.setPosition(cursor_pos)
        self.editor.setTextCursor(cursor)
        QTimer.singleShot(0, lambda: self.editor.verticalScrollBar().setValue(scroll))

    def _mark_dirty(self) -> None:
        changed = self.editor.toPlainText() != self._saved_text
        if changed != self._dirty:
            self._dirty = changed
            self.modified.emit()
        elif changed:
            self.modified.emit()

    def reveal_search(self, keyword: str, line: int = 0) -> None:
        self.search.start(keyword, line)

    def apply_theme(self) -> None:
        self.editor.refresh()
        self.preview.apply_theme()
        self._style_outline()
        if self.outline_visible():
            self._refresh_outline()
        if self.preview_visible():
            self._render_preview()


__all__ = ["TextView"]
