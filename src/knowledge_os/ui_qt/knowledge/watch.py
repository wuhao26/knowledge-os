"""知识库目录与当前文档的外部变化监听。"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from ...services.knowledge import directory_signature


class KnowledgeWatcher(QObject):
    """监听根目录、已加载目录和当前文件；目录事件合并后发一次。

    目录事件先与内容快照比对：`.DS_Store`、目录 mtime 这类噪声不会改变快照，
    直接丢弃，避免文件树被无意义地整棵重建。
    """

    directoryChanged = Signal(object)
    fileChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._on_directory_changed)
        self._watcher.fileChanged.connect(self._on_file_changed)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self._flush_directories)
        self._pending: set[Path] = set()
        self._current_file: Path | None = None
        self._ignore_file_until = 0.0
        self._ignore_dirs_until: dict[Path, float] = {}
        self._signatures: dict[Path, tuple] = {}

    # ---------- 注册 ----------
    def reset(self, root: Path | None, directories: list[Path], current_file: Path | None) -> None:
        existing = self._watcher.directories() + self._watcher.files()
        if existing:
            self._watcher.removePaths(existing)
        self._pending.clear()
        self._timer.stop()
        self._signatures.clear()
        self._current_file = Path(current_file) if current_file else None
        paths: list[str] = []
        if root and root.exists():
            paths.append(str(root))
        for directory in directories:
            text = str(directory)
            if text not in paths and Path(text).is_dir():
                paths.append(text)
        if paths:
            self._watcher.addPaths(paths)
            for text in paths:
                self._remember(Path(text))
        if self._current_file and self._current_file.is_file():
            self._watcher.addPath(str(self._current_file))
            self._ignore_file_until = time.monotonic() + 0.8

    def watch_directory(self, directory: Path) -> None:
        text = str(directory)
        if Path(directory).is_dir() and text not in self._watcher.directories():
            self._watcher.addPath(text)
            self._remember(Path(directory))

    def _remember(self, directory: Path) -> None:
        self._signatures[Path(directory)] = directory_signature(Path(directory))

    def watch_file(self, path: Path | None) -> None:
        if self._current_file:
            old = str(self._current_file)
            if old in self._watcher.files():
                self._watcher.removePath(old)
        self._current_file = Path(path) if path else None
        if self._current_file and self._current_file.is_file():
            self._watcher.addPath(str(self._current_file))
            self._ignore_file_until = time.monotonic() + 0.8

    def ignore_file(self, path: Path, seconds: float = 1.2) -> None:
        if self._current_file and Path(path) == self._current_file:
            self._ignore_file_until = time.monotonic() + seconds
        self._ignore_dirs_until[Path(path).parent] = time.monotonic() + seconds
        for text in self._watcher.directories():
            directory = Path(text)
            if directory == Path(path).parent or directory in Path(path).parents:
                self._ignore_dirs_until[directory] = time.monotonic() + seconds

    # ---------- 事件 ----------
    def _on_directory_changed(self, path: str) -> None:
        directory = Path(path)
        if time.monotonic() < self._ignore_dirs_until.get(directory, 0):
            return
        if not directory.exists() or directory in self._pending:
            return
        signature = directory_signature(directory)
        if self._signatures.get(directory) == signature:
            return
        self._signatures[directory] = signature
        self._pending.add(directory)
        self._timer.start()

    def _flush_directories(self) -> None:
        pending = sorted(self._pending, key=lambda path: len(path.parts))
        self._pending.clear()
        for directory in pending:
            self.directoryChanged.emit(directory)

    def _on_file_changed(self, path: str) -> None:
        if time.monotonic() < self._ignore_file_until:
            return
        self.fileChanged.emit(Path(path))
        current = self._current_file
        if current and current.exists() and str(current) not in self._watcher.files():
            self._watcher.addPath(str(current))

    def directory_paths(self) -> list[Path]:
        return [Path(path) for path in self._watcher.directories()]

    def file_path(self) -> Path | None:
        return self._current_file
