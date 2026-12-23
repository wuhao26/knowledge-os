"""Markdown 标题解析：给大纲面板使用，跳过围栏代码块。"""

from __future__ import annotations

import re

HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")


def headings(text: str) -> list[tuple[int, str, int]]:
    """返回 (标题层级, 标题文字, 行号)，行号从 0 开始。"""
    result: list[tuple[int, str, int]] = []
    fence: str | None = None
    for line_no, line in enumerate(text.splitlines()):
        stripped = line.lstrip()
        marker = stripped[:3]
        if stripped.startswith("```") or stripped.startswith("~~~"):
            token = marker
            if fence is None:
                fence = token
            elif fence == token:
                fence = None
            continue
        if fence is not None:
            continue
        match = HEADING.match(line)
        if not match:
            continue
        result.append((len(match.group(1)), match.group(2).strip(), line_no))
    return result
