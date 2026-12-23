"""知识库内搜索：结果列表直接落在右侧文档区，不切独立页面。

2026-12 起搜索改到后台线程跑（`search_worker.py`），这里只做三件事：

1. 用 `generation` 代号判断结果是否过期——连按几次回车只认最后一次；
2. 先查结果缓存，命中就直接渲染，不再扫盘；
3. 渲染逻辑与同步版一致，卡片结构不变。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ... import config
from ...design.widgets import hint_label, strong_label
from ...services import knowledge
from ..common import clear_layout, clip
from ..theme import (
    SPACE_L,
    SPACE_M,
    SPACE_S,
    SPACE_XS,
)
from .search_worker import SearchTask, WorkerSignals, pool

# 一次最多显示多少条结果：与改造前保持一致
RESULT_LIMIT = 40


class ResultCard(QFrame):
    """一条搜索结果：文件 / 任务标签 + 标题 + 位置与片段。"""

    clicked = Signal()

    def __init__(self, kind: str, title: str, snippet: str, on_open, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setCursor(Qt.PointingHandCursor)

        row = QHBoxLayout(self)
        row.setContentsMargins(SPACE_M, SPACE_M, SPACE_M, SPACE_M)
        row.setSpacing(SPACE_M)

        chip = QFrame(self)
        chip.setFixedSize(52, 22)
        chip.setObjectName("searchChip")
        chip_box = QHBoxLayout(chip)
        chip_box.setContentsMargins(0, 0, 0, 0)
        chip_text = QLabel({"file": "文件", "task": "任务"}.get(kind, kind), chip)
        chip_text.setAlignment(Qt.AlignCenter)
        chip_box.addWidget(chip_text)
        row.addWidget(chip, 0, Qt.AlignTop)

        body = QVBoxLayout()
        body.setSpacing(SPACE_XS)
        title_label = strong_label(self)
        title_label.setText(clip(title, 60))
        body.addWidget(title_label)
        if snippet:
            snippet_label = hint_label(self)
            snippet_label.setText(clip(snippet.replace("\n", " "), 96))
            snippet_label.setWordWrap(True)
            body.addWidget(snippet_label)
        row.addLayout(body, 1)

        self.clicked.connect(lambda: on_open())

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt 接口
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class SearchResults(QWidget):
    """右侧结果视图：顶部一行状态，下面滚动排列结果卡。"""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.keyword = ""
        self._generation = 0
        self._task = None
        self._root = None
        self._signals = WorkerSignals()
        self._signals.done.connect(self._on_done)
        self._signals.failed.connect(self._on_failed)
        self._signals.progress.connect(self._on_progress)
        self._build()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SPACE_L, SPACE_M, SPACE_L, SPACE_S)
        outer.setSpacing(SPACE_S)

        self.head = hint_label(self)
        self.head.setText("")
        outer.addWidget(self.head)

        self.result_area = QScrollArea(self)
        self.result_area.setWidgetResizable(True)
        self.result_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        container = QWidget()
        container.setObjectName("searchContainer")
        self.result_box = QVBoxLayout(container)
        self.result_box.setContentsMargins(0, 0, SPACE_S, 0)
        self.result_box.setSpacing(SPACE_S)
        self.result_box.addStretch(1)
        self.result_area.setWidget(container)
        outer.addWidget(self.result_area, 1)
        self.apply_theme()

    def apply_theme(self) -> None:
        """表头与卡片由系统风格着色，这里没有需要重算的颜色。"""

    # ---------- 执行 / 收起 ----------
    def search(self, keyword: str) -> None:
        self.keyword = (keyword or "").strip()
        self._generation += 1
        generation = self._generation
        self._cancel_task()
        clear_layout(self.result_box)
        self.head.setText("")
        if not self.keyword:
            self.result_box.addStretch(1)
            return

        cfg = config.load()
        root = cfg.knowledge_root
        self._root = root
        if not root or not root.exists():
            self.head.setText(f"「{self.keyword}」没有匹配结果（还没选知识库文件夹，搜索不可用）")
            self.result_box.addStretch(1)
            return

        cache = getattr(self.page, "search_cache", None)
        if cache is not None:
            cached = cache.get(root, self.keyword)
            if cached is not None:
                self._render(cached, self.keyword)
                return

        # 结果回来前先占住布局，避免滚动条闪一下
        self.result_box.addStretch(1)

        if not getattr(cfg, "search_async", True):
            # 回退开关：config.toml 里 [search] async = false 时走老路径
            hits = knowledge.search(root, self.keyword, limit=RESULT_LIMIT)
            if generation != self._generation:
                return
            if cache is not None:
                cache.put(root, self.keyword, hits)
            self._render(hits, self.keyword)
            return

        self.head.setText(f"正在搜索「{self.keyword}」…")
        task = SearchTask(
            generation,
            root,
            self.keyword,
            self._signals,
            limit=RESULT_LIMIT,
            cache=cache,
            max_file_bytes=_mb(cfg.search_max_file_mb),
            max_scan_bytes=_mb(cfg.search_max_scan_mb),
            max_files=cfg.search_max_files,
        )
        self._task = task
        pool().start(task)

    # ---------- 线程回调（都在主线程执行） ----------
    def _on_done(self, generation: int, hits: list, elapsed: int, truncated: bool) -> None:
        if generation != self._generation:
            return  # 过期结果：用户已经换了关键词或退出了搜索态
        self._task = None
        cache = getattr(self.page, "search_cache", None)
        if cache is not None and self._root is not None:
            cache.put(self._root, self.keyword, hits)
        self._render(hits, self.keyword, truncated)

    def _on_failed(self, generation: int, message: str) -> None:
        if generation != self._generation:
            return
        self._task = None
        clear_layout(self.result_box)
        self.head.setText(f"搜索失败：{message}")
        self.result_box.addStretch(1)

    def _on_progress(self, generation: int, scanned: int) -> None:
        if generation != self._generation:
            return
        self.head.setText(f"正在搜索「{self.keyword}」… 已扫描 {scanned} 个文件")

    # ---------- 渲染 ----------
    def _render(self, hits: list, keyword: str, truncated: bool = False) -> None:
        clear_layout(self.result_box)
        for hit in hits:
            path: Path = hit["path"]
            if hit.get("kind") == "mind":
                where = f"{hit['rel']} · 第 {hit['line']} 个主题"
            else:
                where = f"{hit['rel']}" + (f" · 第 {hit['line']} 行" if hit["line"] else "")
            card = ResultCard(
                "file",
                path.name,
                f"{where}  {hit['snippet']}",
                lambda p=path, k=keyword, l=hit["line"], s=hit.get("sheet", 0): (
                    self.page.open_search(p, k, l, s)
                ),
                self,
            )
            self.result_box.addWidget(card)
        self.result_box.addStretch(1)

        if hits:
            text = f"「{keyword}」共 {len(hits)} 条结果"
            if truncated:
                text += "（已扫描到上限，结果可能不完整）"
            self.head.setText(text)
        else:
            self.head.setText(f"「{keyword}」没有匹配结果")

    # ---------- 取消 ----------
    def _cancel_task(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    def cancel(self) -> None:
        """退出搜索态或关窗前调用：作废在跑的任务，迟到的结果不再渲染。"""
        self._generation += 1
        self._cancel_task()

    def clear(self) -> None:
        self.keyword = ""
        self.cancel()
        clear_layout(self.result_box)
        self.result_box.addStretch(1)
        self.head.setText("")


def _mb(value: int):
    """配置里的 MB 值转成字节；<=0 视为不限制。"""
    try:
        size = int(value)
    except (TypeError, ValueError):
        return None
    return size * 1024 * 1024 if size > 0 else None


__all__ = ["ResultCard", "SearchResults"]
