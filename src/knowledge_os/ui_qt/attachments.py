"""粘贴图片落盘：统一存到知识库根目录的 `src/`，返回可插入的 Markdown。

文件名带时间戳便于排序，带内容哈希前 8 位用于去重：同样的图粘两次只留一个文件。
"""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage

FOLDER = "src"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def attachment_dir(root: Path) -> Path:
    """知识库根目录下的 src/，不存在就建。"""
    target = Path(root) / FOLDER
    target.mkdir(parents=True, exist_ok=True)
    return target


def _digest(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:8]


def _existing(folder: Path, digest: str) -> Path | None:
    for item in folder.glob(f"*-{digest}.*"):
        if item.is_file():
            return item
    return None


def _save_bytes(folder: Path, data: bytes, suffix: str, stamp: str) -> Path:
    digest = _digest(data)
    found = _existing(folder, digest)
    if found is not None:
        return found
    target = folder / f"截图-{stamp}-{digest}{suffix}"
    target.write_bytes(data)
    return target


def save_image(image: QImage, root: Path) -> Path | None:
    """把剪贴板里的位图存成 PNG，返回落盘路径。"""
    if image is None or image.isNull():
        return None
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    raw = bytes(data)
    if not raw:
        return None
    return _save_bytes(attachment_dir(root), raw, ".png", time.strftime("%Y%m%d-%H%M%S"))


def save_file(source: Path, root: Path) -> Path | None:
    """把外部图片文件复制进 src/，保持原格式；同名内容复用。"""
    source = Path(source)
    if not source.is_file() or source.suffix.lower() not in IMAGE_SUFFIXES:
        return None
    try:
        raw = source.read_bytes()
    except OSError:
        return None
    return _save_bytes(
        attachment_dir(root), raw, source.suffix.lower(), time.strftime("%Y%m%d-%H%M%S")
    )


def markdown_for(note_path: Path | None, image_path: Path) -> str:
    """生成 `![截图](相对路径)`：相对笔记所在目录，预览侧不用额外配置。"""
    target = Path(image_path).resolve()
    if note_path is None:
        return "![截图](%s)" % target.as_posix()
    base = Path(note_path).resolve().parent
    try:
        rel = os.path.relpath(str(target), str(base))
    except ValueError:  # Windows 下跨盘符
        return "![截图](%s)" % target.as_posix()
    return "![截图](%s)" % Path(rel).as_posix()


__all__ = [
    "FOLDER",
    "IMAGE_SUFFIXES",
    "attachment_dir",
    "markdown_for",
    "save_file",
    "save_image",
]
