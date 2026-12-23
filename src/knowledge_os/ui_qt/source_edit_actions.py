"""原文编辑器的改写规则：包裹、链接、列表续行、整段缩进。

全是字符串进、字符串出，不碰 Qt，方便直接单测；编辑器只负责把结果套回光标。
"""

from __future__ import annotations

import re

INDENT_UNIT = "    "

# 行首列表符号：`- ` `* ` `+ ` `1. ` `1) `，后面可选复选框
_LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])(\s+)(\[[ xX]\]\s+)?")


def wrap_selection(
    text: str,
    start: int,
    end: int,
    marker: str,
) -> tuple[int, int, str, int, int]:
    """给选区套上 marker；本来就套着就拆掉。

    返回 `(起, 止, 替换文本, 新选区起, 新选区止)`，调用方按这个换掉 [起, 止)。
    """
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    inner = text[start:end]
    width = len(marker)
    if (
        inner
        and text[max(0, start - width) : start] == marker
        and text[end : end + width] == marker
    ):
        return start - width, end + width, inner, start - width, start - width + len(inner)
    if not inner:
        return start, end, marker * 2, start + width, start + width
    return start, end, marker + inner + marker, start + width, start + width + len(inner)


def link_selection(
    text: str,
    start: int,
    end: int,
    url: str,
) -> tuple[int, int, str, int, int]:
    """把选区包成 `[文字](url)`；没有 url 时留 `https://` 占位并选中它。"""
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    label = text[start:end].strip() or "链接"
    target = url.strip() or "https://"
    replaced = "[%s](%s)" % (label, target)
    label_start = start + 1
    if url.strip():
        return start, end, replaced, label_start, label_start + len(label)
    url_start = label_start + len(label) + 2
    return start, end, replaced, url_start, url_start + len(target)


def continue_list(block_text: str) -> str | None:
    """回车后该自动补的前缀；空列表项（只剩符号）返回 None，表示退出列表。"""
    match = _LIST_ITEM.match(block_text)
    if not match:
        return None
    indent, marker, space, task = (
        match.group(1),
        match.group(2),
        match.group(3),
        match.group(4) or "",
    )
    if not block_text[match.end() :].strip():
        return None
    if marker[0].isdigit():
        marker = "%d%s" % (int(marker[:-1]) + 1, marker[-1])
    return indent + marker + space + task


def is_list_item(block_text: str) -> bool:
    return _LIST_ITEM.match(block_text) is not None


def indent_block(text: str, outdent: bool = False, unit: str = INDENT_UNIT) -> str:
    """多行文本整体加 / 减一个缩进单位；空行不加，免得留下无意义的空格。"""
    lines = text.split("\n")
    if outdent:
        return "\n".join(_dedent(line, unit) for line in lines)
    return "\n".join(line if not line.strip() else unit + line for line in lines)


def _dedent(line: str, unit: str) -> str:
    if line.startswith(unit):
        return line[len(unit) :]
    if line.startswith("\t"):
        return line[1:]
    stripped = line.lstrip(" ")
    removed = min(len(line) - len(stripped), len(unit))
    return line[removed:]


__all__ = [
    "INDENT_UNIT",
    "continue_list",
    "indent_block",
    "is_list_item",
    "link_selection",
    "wrap_selection",
]
