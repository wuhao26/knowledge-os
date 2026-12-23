"""搜索正文的落盘缓存。

内存里的 `SearchCache` 关掉应用就没了，于是每次启动的第一次搜索要重新 open 全部文件。
在 3000 篇的量级上，`_io.open` 单次约 3.8ms（大头是杀毒实时扫描与元数据冷缓存），
全扫 11s 量级；把「文件 → 正文」落到一个本地文件里，下次启动只对每个文件做一次
`stat()`（约 0.1ms），首搜降到 1s 以内。

设计取舍：

- **单文件**而不是「一篇一个文件」：几千个小文件又会退化回几千次 open。
- **JSON** 而不是 pickle：内容来自用户笔记，不能被当成可执行数据反序列化；
  6MB 量级加载 50–100ms，且只在第一次搜索时懒加载，不在启动路径上。
- 条目格式 `[mtime_ns, size, 正文, 最近使用时间]`，命中条件与内存缓存一致（mtime+size
  都对得上）；文件改过就当未命中，绝不返回旧内容。
- 容量到顶按「最近使用时间」从老到新淘汰；文件坏了 / 版本不对整份丢弃重建，
  缓存问题最多让这次搜索变慢，不影响结果正确性。
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Optional

VERSION = 1


class DiskTextCache:
    """`data/search_cache.json` 的读写与容量管理，线程安全。

    `max_bytes` 为 0 表示整体关闭：不读不写，`get()` 永远返回 None。
    """

    def __init__(
        self,
        path: Path,
        max_bytes: int = 64 * 1024 * 1024,
        flush_every: int = 200,
        text_max_bytes: int = 256 * 1024,
    ) -> None:
        self._path = Path(path)
        self._lock = threading.RLock()
        self._max_bytes = max(0, int(max_bytes))
        self._flush_every = max(1, int(flush_every))
        self._text_max = max(0, int(text_max_bytes))
        # str(path) -> [mtime_ns, size, text, used_at, nbytes]
        self._entries: "dict[str, list]" = {}
        self._bytes = 0
        self._loaded = False
        self._dirty = False
        self._pending = 0
        self._hits = 0
        self._misses = 0

    # ---------- 装载 ----------
    @property
    def enabled(self) -> bool:
        return self._max_bytes > 0

    def _ensure_loaded(self) -> None:
        """调用方已持锁。首次访问时读盘，坏文件当作空缓存。"""
        if self._loaded:
            return
        self._loaded = True
        if not self.enabled:
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict) or raw.get("version") != VERSION:
            return
        entries = raw.get("entries")
        if not isinstance(entries, dict):
            return
        for key, item in entries.items():
            if not isinstance(key, str) or not isinstance(item, list) or len(item) < 4:
                continue
            mtime, size, text, used = item[0], item[1], item[2], item[3]
            if not isinstance(text, str) or not isinstance(mtime, int) or not isinstance(size, int):
                continue
            nbytes = len(text.encode("utf-8"))
            if nbytes > self._text_max:
                continue
            self._entries[key] = [mtime, size, text, float(used or 0), nbytes]
            self._bytes += nbytes
        self._trim()

    # ---------- 读写 ----------
    def get(self, path: Path, mtime_ns: int, size: int) -> Optional[str]:
        if not self.enabled:
            return None
        key = str(path)
        with self._lock:
            self._ensure_loaded()
            entry = self._entries.get(key)
            if entry is None or entry[0] != int(mtime_ns) or entry[1] != int(size):
                self._misses += 1
                return None
            entry[3] = time.time()
            self._hits += 1
            self._dirty = True
            return entry[2]

    def put(self, path: Path, mtime_ns: int, size: int, text: str) -> None:
        if not self.enabled or not isinstance(text, str):
            return
        nbytes = len(text.encode("utf-8"))
        if nbytes > self._text_max:
            return
        key = str(path)
        with self._lock:
            self._ensure_loaded()
            old = self._entries.pop(key, None)
            if old is not None:
                self._bytes -= old[4]
            self._entries[key] = [int(mtime_ns), int(size), text, time.time(), nbytes]
            self._bytes += nbytes
            self._pending += 1
            self._dirty = True
            self._trim()
            due = self._pending >= self._flush_every
        if due:
            self.flush()

    def drop(self, path: Optional[Path] = None, root: Optional[Path] = None) -> None:
        """文件或目录变了：把对应条目作废，下次重新读源文件。"""
        if not self.enabled:
            return
        with self._lock:
            self._ensure_loaded()
            removed = False
            if path is not None:
                key = str(path)
                entry = self._entries.pop(key, None)
                if entry is not None:
                    self._bytes -= entry[4]
                    removed = True
            elif root is not None:
                prefix = str(root)
                for key in [k for k in self._entries if k.startswith(prefix)]:
                    self._bytes -= self._entries.pop(key)[4]
                    removed = True
            else:
                removed = bool(self._entries)
                self._entries.clear()
                self._bytes = 0
            if removed:
                self._dirty = True
                self._bytes = max(0, self._bytes)

    def _trim(self) -> None:
        """调用方已持锁：超容量按最近使用时间淘汰。"""
        if not self._max_bytes:
            return
        while self._entries and self._bytes > self._max_bytes:
            oldest = min(self._entries, key=lambda k: self._entries[k][3])
            self._bytes -= self._entries.pop(oldest)[4]
        self._bytes = max(0, self._bytes)

    # ---------- 落盘 ----------
    def flush(self) -> None:
        """把当前内容整体写回（原子替换）。没有改动直接返回。"""
        if not self.enabled:
            return
        with self._lock:
            if not self._loaded or not self._dirty:
                return
            self._trim()
            payload = {
                "version": VERSION,
                "entries": {
                    key: [entry[0], entry[1], entry[2], entry[3]]
                    for key, entry in self._entries.items()
                },
            }
            self._dirty = False
            self._pending = 0
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self._path)
        except OSError:
            # 写不进去（只读盘、被占用）就当这次没缓存，不打断搜索
            try:
                tmp.unlink()
            except OSError:
                pass

    def clear(self) -> None:
        """丢掉全部缓存并删文件。"""
        with self._lock:
            self._entries.clear()
            self._bytes = 0
            self._loaded = True
            self._dirty = False
            self._pending = 0
        try:
            self._path.unlink()
        except OSError:
            pass

    # ---------- 观测 ----------
    def stats(self) -> dict:
        with self._lock:
            return {
                "enabled": self.enabled,
                "entries": len(self._entries),
                "bytes": self._bytes,
                "hits": self._hits,
                "misses": self._misses,
                "path": str(self._path),
            }


__all__ = ["VERSION", "DiskTextCache"]
