"""知识库界面状态：最近编辑、收藏与每篇文档的阅读位置。

状态存在 `data/knowledge_ui.json`，按知识库根目录分组，文档路径使用相对
路径，换机器或改数据目录不会破坏知识库本身。这里不依赖任何 UI 模块。
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path, PurePosixPath
from typing import Any

MAX_RECENT = 10
MAX_POSITIONS = 200
VERSION = 1


class KnowledgeState:
    """一个知识库根目录对应的界面状态。"""

    def __init__(self, store_path: Path, root: Path | None = None):
        self.store_path = Path(store_path)
        self.root: Path | None = None
        self._data: dict[str, Any] = {"version": VERSION, "roots": {}}
        self._bucket: dict[str, Any] = {}
        self._dirty = False
        self._load()
        self.set_root(root)

    # ---------- 存储 ----------
    def _load(self) -> None:
        try:
            raw = json.loads(self.store_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        roots = raw.get("roots")
        if not isinstance(roots, dict):
            return
        self._data = {"version": VERSION, "roots": roots}

    def flush(self) -> bool:
        if not self._dirty:
            return True
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.store_path.with_suffix(self.store_path.suffix + ".tmp")
        try:
            temp.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temp, self.store_path)
        except OSError:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            return False
        self._dirty = False
        return True

    def set_root(self, root: Path | None) -> None:
        """切换根目录；旧目录的改动先落盘，空目录保持空状态。"""
        self.flush()
        self.root = Path(root).expanduser().resolve() if root else None
        if self.root is None:
            self._bucket = {}
            return
        key = str(self.root)
        bucket = self._data["roots"].get(key)
        if not isinstance(bucket, dict):
            bucket = {}
            self._data["roots"][key] = bucket
        bucket.setdefault("recent", [])
        bucket.setdefault("favorites", [])
        bucket.setdefault("positions", {})
        self._bucket = bucket

    @property
    def has_root(self) -> bool:
        return self.root is not None and bool(self._bucket)

    def _relative(self, path: Path) -> str | None:
        if self.root is None:
            return None
        try:
            return Path(path).resolve().relative_to(self.root).as_posix()
        except (OSError, ValueError):
            return None

    def _resolve(self, relative: str | Path) -> Path | None:
        if self.root is None:
            return None
        rel = PurePosixPath(str(relative))
        if rel.is_absolute() or ".." in rel.parts:
            return None
        path = self.root.joinpath(*rel.parts)
        return path if path.is_file() else None

    def _mark(self) -> None:
        self._dirty = True

    # ---------- 最近编辑 / 收藏 ----------
    def _recent_entries(self) -> list[dict[str, Any]]:
        entries = self._bucket.get("recent", [])
        return entries if isinstance(entries, list) else []

    def _favorite_entries(self) -> list[str]:
        entries = self._bucket.get("favorites", [])
        return entries if isinstance(entries, list) else []

    def recent_paths(self, limit: int = MAX_RECENT) -> list[Path]:
        valid: list[tuple[float, Path]] = []
        for entry in self._recent_entries():
            if not isinstance(entry, dict):
                continue
            path = self._resolve(entry.get("path", ""))
            if path is None:
                continue
            try:
                ts = float(entry.get("ts", 0))
            except (TypeError, ValueError):
                ts = 0.0
            valid.append((ts, path))
        valid.sort(key=lambda pair: pair[0], reverse=True)
        paths = [path for _ts, path in valid[:limit]]
        if len(valid) != len(self._recent_entries()):
            self._bucket["recent"] = [
                {"path": self._relative(path), "ts": ts} for ts, path in valid[:MAX_RECENT]
            ]
            self._mark()
        return paths

    def favorite_paths(self) -> list[Path]:
        paths = [
            path for rel in self._favorite_entries() if (path := self._resolve(rel)) is not None
        ]
        if len(paths) != len(self._favorite_entries()):
            self._bucket["favorites"] = [
                rel for rel in self._favorite_entries() if self._resolve(rel) is not None
            ]
            self._mark()
        return paths

    def touch_recent(self, path: Path) -> None:
        rel = self._relative(path)
        if rel is None or not path.is_file():
            return
        entries = [
            entry
            for entry in self._recent_entries()
            if isinstance(entry, dict) and entry.get("path") != rel
        ]
        entries.insert(0, {"path": rel, "ts": time.time()})
        self._bucket["recent"] = entries[:MAX_RECENT]
        self._mark()

    def is_favorite(self, path: Path) -> bool:
        rel = self._relative(path)
        return rel is not None and rel in self._favorite_entries()

    def toggle_favorite(self, path: Path) -> bool:
        rel = self._relative(path)
        if rel is None or not path.is_file():
            return False
        favorites = list(self._favorite_entries())
        if rel in favorites:
            favorites.remove(rel)
            active = False
        else:
            favorites.append(rel)
            active = True
        self._bucket["favorites"] = favorites
        self._mark()
        return active

    # ---------- 阅读位置 ----------
    def position(self, path: Path) -> dict[str, Any] | None:
        rel = self._relative(path)
        if rel is None:
            return None
        positions = self._bucket.get("positions", {})
        value = positions.get(rel) if isinstance(positions, dict) else None
        return dict(value) if isinstance(value, dict) else None

    def save_position(self, path: Path, cursor: int, scroll: int) -> None:
        rel = self._relative(path)
        if rel is None:
            return
        positions = self._bucket.setdefault("positions", {})
        positions[rel] = {
            "cursor": max(0, int(cursor)),
            "scroll": max(0, int(scroll)),
        }
        while len(positions) > MAX_POSITIONS:
            positions.pop(next(iter(positions)))
        self._mark()

    # ---------- 文件操作后的状态同步 ----------
    def move_path(self, old: Path, new: Path) -> None:
        old_rel = self._relative(old)
        new_rel = self._relative(new)
        if old_rel is None or new_rel is None:
            return
        prefix = old_rel + "/"

        def moved(rel: str) -> str:
            if rel == old_rel:
                return new_rel
            if rel.startswith(prefix):
                return new_rel + "/" + rel[len(prefix) :]
            return rel

        for entry in self._recent_entries():
            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                entry["path"] = moved(entry["path"])
        self._bucket["favorites"] = [moved(rel) for rel in self._favorite_entries()]
        positions = self._bucket.get("positions", {})
        if isinstance(positions, dict):
            self._bucket["positions"] = {moved(rel): value for rel, value in positions.items()}
        self._mark()

    # ---------- 分栏宽度 ----------
    def side_width(self) -> int | None:
        """上次拖出来的左侧栏宽度；没记录过返回 None。"""
        ui = self._bucket.get("ui")
        if not isinstance(ui, dict):
            return None
        try:
            value = int(ui.get("side_width"))
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None

    def save_side_width(self, width: int) -> None:
        if self.root is None:
            return
        width = int(width)
        if width <= 0:
            return
        ui = self._bucket.setdefault("ui", {})
        if ui.get("side_width") == width:
            return
        ui["side_width"] = width
        self._mark()
        self.flush()

    # ---------- Markdown 预览 ----------
    # 预览不再跨文件记忆（每次打开都从编辑态开始），这里不再提供读写入口。

    def forget_path(self, path: Path) -> None:
        rel = self._relative(path)
        if rel is None:
            return
        prefix = rel + "/"
        self._bucket["recent"] = [
            entry
            for entry in self._recent_entries()
            if not (
                isinstance(entry, dict)
                and isinstance(entry.get("path"), str)
                and (entry["path"] == rel or entry["path"].startswith(prefix))
            )
        ]
        self._bucket["favorites"] = [
            item for item in self._favorite_entries() if item != rel and not item.startswith(prefix)
        ]
        positions = self._bucket.get("positions", {})
        if isinstance(positions, dict):
            self._bucket["positions"] = {
                key: value
                for key, value in positions.items()
                if key != rel and not key.startswith(prefix)
            }
        self._mark()
