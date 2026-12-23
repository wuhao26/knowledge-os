"""知识库双向链接：`[[...]]` 预览渲染与目标文件解析。

索引只维护文件名 / 相对路径别名，用于点击预览里的 `[[...]]` 时定位文件。
出链、反链与标签视图已废弃。
"""

from __future__ import annotations

import re
from pathlib import Path

from . import knowledge

WIKI_RE = re.compile(r"\[\[([^\[\]\n]+)\]\]")
MAX_FILES = 5000


def _frontmatter_end(lines: list[str]) -> int:
    if not lines or lines[0].strip() not in {"---", "..."}:
        return -1
    for index in range(1, min(len(lines), 80)):
        if lines[index].strip() in {"---", "..."}:
            return index
    return -1


def _clean_target(value: str) -> str:
    target = value.split("|", 1)[0].strip().strip("#").strip()
    target = target.split("#", 1)[0].strip()
    if target.lower().endswith(".md"):
        target = target[:-3]
    return target.replace("\\", "/").strip("/")


def _rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return ""


def _scan_files(root: Path) -> list[Path]:
    files: list[Path] = []

    def walk(directory: Path, depth: int) -> None:
        if depth > knowledge.MAX_DEPTH or len(files) >= MAX_FILES:
            return
        for entry in knowledge.list_entries(directory):
            if len(files) >= MAX_FILES:
                return
            path: Path = entry["path"]
            if entry["is_dir"]:
                walk(path, depth + 1)
            elif entry["is_text"]:
                files.append(path)

    if root.exists():
        walk(root, 0)
    return files


class KnowledgeIndex:
    """一个根目录的文件别名索引，只服务 `[[双向链接]]` 跳转。"""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._loaded = False
        self._files: list[Path] = []
        self._aliases: dict[str, set[Path]] = {}

    def invalidate(self) -> None:
        self._loaded = False

    def _build_aliases(self) -> None:
        for path in self._files:
            rel = _rel(self.root, path)
            if not rel:
                continue
            for key in (
                rel.casefold(),
                rel.rsplit(".", 1)[0].casefold(),
                path.name.casefold(),
                path.stem.casefold(),
            ):
                self._aliases.setdefault(key, set()).add(path)

    def _ensure(self) -> None:
        if self._loaded:
            return
        self._files = _scan_files(self.root)
        self._aliases = {}
        self._build_aliases()
        self._loaded = True

    def _resolve_loaded(self, name: str, current: Path | None = None) -> list[Path]:
        target = _clean_target(name)
        if not target:
            return []
        matches = set(self._aliases.get(target.casefold(), set()))
        if target.lower().endswith(".md"):
            matches |= self._aliases.get(target[:-3].casefold(), set())
        if not matches and current is not None:
            local = (current.parent / target).resolve()
            matches = {path for path in self._files if path.resolve() == local}
        parent = current.parent.resolve() if current is not None else None
        return sorted(
            matches,
            key=lambda p: (
                p.parent.resolve() != parent,
                _rel(self.root, p).casefold(),
            ),
        )

    def resolve(self, name: str, current: Path | None = None) -> list[Path]:
        self._ensure()
        return self._resolve_loaded(name, current)


def strip_frontmatter(text: str) -> str:
    """预览时隐藏文件开头的 YAML frontmatter，只留正文。"""
    lines = (text or "").splitlines(True)
    end = _frontmatter_end([line.rstrip("\r\n") for line in lines])
    if end < 0:
        return text
    return "".join(lines[end + 1 :]).lstrip("\r\n")


def preview_with_wiki_links(text: str, path: Path | None = None) -> str:
    """把预览 Markdown 里的 [[...]] 换成 QTextBrowser 能识别的链接。"""
    lines: list[str] = []
    in_fence = False
    for line in (text or "").splitlines(True):
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            lines.append(line)
            continue
        if in_fence:
            lines.append(line)
            continue

        def replace(match: re.Match) -> str:
            raw = match.group(1)
            target = _clean_target(raw)
            label = raw.split("|", 1)[1].strip() if "|" in raw else target
            if not target:
                return match.group(0)
            return f"[{label}](wiki:{target})"

        pieces = re.split(r"(`[^`]*`)", line)
        converted = [
            piece if piece.startswith("`") else WIKI_RE.sub(replace, piece) for piece in pieces
        ]
        lines.append("".join(converted))
    return "".join(lines)


__all__ = ["KnowledgeIndex", "preview_with_wiki_links", "strip_frontmatter"]
