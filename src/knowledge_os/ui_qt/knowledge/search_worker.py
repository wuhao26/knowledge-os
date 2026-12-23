"""后台搜索任务：单线程池、可取消、结果带代号。

为什么不用 `threading.Thread`：Qt 的线程池能保证"同一时间只有一个搜索在跑"，
省掉自己加锁；信号跨线程回主界面也走 Qt 的排队连接，不用手动 `QMetaObject`。

为什么任务对象不入全局集合：`main` 上的 `_LIVE` 只增不减，任务对象跟着信号一起
常驻（一个慢性泄漏）。这里交给 `QThreadPool` 自己回收。
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from ...services import knowledge

_POOL: "QThreadPool | None" = None


def pool() -> QThreadPool:
    """全局唯一的搜索线程池：搜索是 IO 密集且语义独占，并行只会互相抢磁盘。"""
    global _POOL
    if _POOL is None:
        _POOL = QThreadPool()
        _POOL.setMaxThreadCount(1)
    return _POOL


def shutdown(timeout_ms: int = 1000) -> None:
    """关闭前调用：等在场任务退出，等不到就走（结果会被代号丢弃）。"""
    if _POOL is not None:
        _POOL.waitForDone(timeout_ms)


class WorkerSignals(QObject):
    """信号必须由主线程创建，工作线程只负责 emit。

    不挂父对象：视图被销毁（关窗、测试里回收控件）时信号对象还要活着，
    否则工作线程 emit 会抛 `RuntimeError: Signal source has been deleted`。
    """

    done = Signal(int, object, int, bool)  # generation, hits, elapsed_ms, truncated
    failed = Signal(int, str)  # generation, message
    progress = Signal(int, int)  # generation, 已扫描文件数


def _safe_emit(signal, *args) -> None:
    """宿主已销毁时静默丢弃：结果反正也会被代号挡掉。"""
    try:
        signal.emit(*args)
    except RuntimeError:
        return


class SearchTask(QRunnable):
    def __init__(
        self,
        generation: int,
        root: Path,
        keyword: str,
        signals: WorkerSignals,
        *,
        limit: int = 40,
        cache=None,
        max_file_bytes: "int | None" = None,
        max_scan_bytes: "int | None" = None,
        max_files: "int | None" = None,
    ) -> None:
        super().__init__()
        self.generation = generation
        self.root = root
        self.keyword = keyword
        self.signals = signals
        self.limit = limit
        self.cache = cache
        self.max_file_bytes = max_file_bytes
        self.max_scan_bytes = max_scan_bytes
        self.max_files = max_files
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:  # 工作线程
        started = time.perf_counter()
        budget = {}
        if self.max_scan_bytes:
            budget["limit_bytes"] = self.max_scan_bytes
        if self.max_files:
            budget["limit_files"] = self.max_files
        try:
            hits = knowledge.search(
                self.root,
                self.keyword,
                limit=self.limit,
                cancel=self._cancel.is_set,
                budget=budget or None,
                cache=self.cache,
                max_file_bytes=self.max_file_bytes,
                on_progress=lambda scanned: _safe_emit(
                    self.signals.progress, self.generation, scanned
                ),
            )
        except knowledge.SearchCancelled:
            return
        except Exception as exc:  # noqa: BLE001 - 后台异常必须落到界面上，不能静默
            _safe_emit(self.signals.failed, self.generation, str(exc))
            return
        elapsed = int((time.perf_counter() - started) * 1000)
        _safe_emit(self.signals.done, self.generation, hits, elapsed, bool(budget.get("truncated")))


__all__ = ["SearchTask", "WorkerSignals", "pool", "shutdown"]
