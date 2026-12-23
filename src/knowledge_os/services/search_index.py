"""搜索缓存：文件正文 memo、关键词结果 LRU，全部线程安全。

搜索是唯一会在后台线程里跑的服务，缓存因此必须自己管锁：`services` 层不引 Qt，
所以这里用 `threading.RLock` 而不是 Qt 的信号槽。

正文还有一层可选的落盘缓存（`services.search_disk_cache.DiskTextCache`）：内存缓存
关掉应用就没了，而每次启动的第一次搜索要重开全部文件（3000 篇约 11s，大头是
`_io.open`）。落盘后下次启动只做 `stat()` 校验，首搜降到 1s 以内。

三条容量线，任一条越线就从最久没用的开始扔：

- `max_files` / `max_bytes`：正文 memo，只收 ≤`MEMO_MAX_BYTES` 的文件。超过这个
  大小的文件（上限仍是 `knowledge.MAX_SEARCH_BYTES`）每次现读——它们本来就是少数，
  memo 进来只会把上百 MB 常驻在内存里。
- `max_results`：关键词结果。键带根目录，换库不会串味。

失效口径：文件改动按 `mtime + size` 双重校验，目录变化与切库由 `invalidate()` 主动清。
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path
from typing import Callable, Optional

# 单文件 memo 上限：再大的文件只现读，不缓存
MEMO_MAX_BYTES = 256 * 1024


def _meta_or_stat(path: Path, meta: "tuple[int | None, int | None] | None"):
    """拿 (mtime_ns, size)：调用方枚举目录时带下来就直接用，否则自己 stat。

    统计上省的是「一次开文件」——Windows 上杀毒扫描让每次 stat 约 1.6ms，3200 篇就是 5 秒。
    取不到时返回 (None, None)，调用方按「读不了」处理。
    """
    if meta is not None and meta[0] is not None and meta[1] is not None:
        return int(meta[0]), int(meta[1])
    try:
        stat = path.stat()
    except OSError:
        return None, None
    return int(stat.st_mtime_ns), int(stat.st_size)


class SearchCache:
    """搜索用的两级缓存。构造参数为 0 表示关闭对应缓存。"""

    def __init__(
        self,
        max_files: int = 2000,
        max_bytes: int = 100 * 1024 * 1024,
        max_results: int = 30,
        disk=None,
    ) -> None:
        self._lock = threading.RLock()
        self._max_files = max(0, int(max_files))
        self._max_bytes = max(0, int(max_bytes))
        self._max_results = max(0, int(max_results))
        # 可选的落盘缓存（services.search_disk_cache.DiskTextCache）：
        # 关掉应用后正文还在，下次启动首搜只做 stat 校验，不必重开几千次文件。
        self._disk = disk
        # str(path) -> (mtime_ns, size, 原文)
        self._texts: "OrderedDict[str, tuple]" = OrderedDict()
        self._text_bytes = 0
        # str(path) -> (mtime_ns, size, outline_nodes 结果)
        # (str(root), keyword.casefold()) -> 命中列表
        self._results: "OrderedDict[tuple, list]" = OrderedDict()
        self._disk_reads = 0
        self._memo_hits = 0

    # ---------- 正文 ----------
    def text_for(
        self,
        path: Path,
        read: Optional[Callable[[Path], str]] = None,
        meta: "tuple[int, int] | None" = None,
    ) -> Optional[str]:
        """取文件正文；带 mtime+size 校验，变了就重读。读不了返回 None。

        `meta` 是调用方枚举目录时带下来的 (mtime_ns, size)：给了就不再 stat，省掉一次开文件
        （杀毒扫描下每篇约 1.6ms）；不给就照旧自己 stat。
        """
        key = str(path)
        mtime, size = _meta_or_stat(path, meta)
        if mtime is None:
            return None

        memoable = bool(self._max_files) and size <= MEMO_MAX_BYTES
        if memoable:
            with self._lock:
                entry = self._texts.get(key)
                if entry is not None and entry[0] == mtime and entry[1] == size:
                    self._texts.move_to_end(key)
                    self._memo_hits += 1
                    return entry[2]
            # 内存没有就问落盘缓存：它能省掉一次 open（杀毒扫描下约 3.8ms）
            text = self._disk.get(path, mtime, size) if self._disk is not None else None
            if text is not None:
                with self._lock:
                    self._remember(key, mtime, size, size, text)
                    self._memo_hits += 1
                return text

        reader = read
        if reader is None:
            from .knowledge import read_text as reader  # 延迟导入，避免服务层循环引用
        try:
            text = reader(path)
        except (OSError, UnicodeDecodeError):
            return None

        with self._lock:
            self._disk_reads += 1
        if not memoable:
            return text

        with self._lock:
            self._remember(key, mtime, size, size, text)
        if self._disk is not None:
            self._disk.put(path, mtime, size, text)
        return text

    def _remember(self, key: str, mtime: int, size: int, weight: int, text: str) -> None:
        """调用方已持锁：写进正文 memo 并保证容量。"""
        old = self._texts.pop(key, None)
        if old is not None:
            self._text_bytes -= old[1]
        self._texts[key] = (mtime, size, text)
        self._text_bytes += weight
        self._trim_texts()

    def _trim_texts(self) -> None:
        """调用方已持锁。"""
        while self._texts and (
            len(self._texts) > self._max_files or self._text_bytes > self._max_bytes
        ):
            _key, entry = self._texts.popitem(last=False)
            self._text_bytes -= entry[1]
            if self._text_bytes < 0:
                self._text_bytes = 0

    # ---------- 结果 ----------
    def get(self, root: Path, keyword: str) -> Optional[list]:
        if not self._max_results:
            return None
        key = (str(root), keyword.casefold())
        with self._lock:
            hits = self._results.get(key)
            if hits is None:
                return None
            self._results.move_to_end(key)
            return list(hits)

    def put(self, root: Path, keyword: str, hits: list) -> None:
        if not self._max_results:
            return
        key = (str(root), keyword.casefold())
        with self._lock:
            self._results[key] = list(hits)
            self._results.move_to_end(key)
            while len(self._results) > self._max_results:
                self._results.popitem(last=False)

    # ---------- 失效 ----------
    def invalidate(self, root: Optional[Path] = None, path: Optional[Path] = None) -> None:
        """`path` 给定时只清这个文件；`root` 给定时清该根目录；都不给则全清。"""
        with self._lock:
            if path is not None:
                key = str(path)
                entry = self._texts.pop(key, None)
                if entry is not None:
                    self._text_bytes -= entry[1]
                # 结果里可能引用了这个文件的行号与片段，30 条而已，整体清掉最省心
                self._results.clear()
            elif root is None:
                self._texts.clear()
                self._results.clear()
                self._text_bytes = 0
            else:
                prefix = str(root)
                for key in [k for k in self._texts if k.startswith(prefix)]:
                    entry = self._texts.pop(key)
                    self._text_bytes -= entry[1]
                for key in [k for k in self._results if k[0] == prefix]:
                    self._results.pop(key)
                if self._text_bytes < 0:
                    self._text_bytes = 0
        # 落盘缓存同一口径，否则下次启动还会从旧正文里命中
        if self._disk is not None:
            if path is not None:
                self._disk.drop(path=path)
            elif root is None:
                self._disk.drop()
            else:
                self._disk.drop(root=root)

    # ---------- 观测 ----------
    def stats(self) -> dict:
        """给测试和排查用：缓存规模与命中情况。"""
        with self._lock:
            data = {
                "texts": len(self._texts),
                "text_bytes": self._text_bytes,
                "results": len(self._results),
                "disk_reads": self._disk_reads,
                "memo_hits": self._memo_hits,
            }
        if self._disk is not None:
            data["disk"] = self._disk.stats()
        return data

    def flush(self) -> None:
        """把落盘缓存写回磁盘；关窗时调用，异常退出最多丢最后几条。"""
        if self._disk is not None:
            self._disk.flush()


__all__ = ["MEMO_MAX_BYTES", "SearchCache"]
