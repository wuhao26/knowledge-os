"""逐行词法：把一行切成 (起, 止, 类别)，并带出跨行状态。

顺序敏感：注释与字符串互斥，进入其中一种后整段吃掉，里面的引号 / `#` 不再参与判定。
这是「多条正则依次覆盖」做不到的，也是这里保留手写扫描器的原因。
"""

from __future__ import annotations

from .langs import Lang, lang_spec

STATE_NORMAL = 0
STATE_BLOCK_COMMENT = 1
MULTILINE_BASE = 2  # 2, 3, ... 对应 spec.multiline 的第 0, 1, ... 个定界符

MAX_LINE_CHARS = 2000


def tokenize_line(
    lang: str,
    text: str,
    start_state: int = 0,
) -> tuple[list[tuple[int, int, str]], int]:
    """返回 (spans, 行末状态)。spans 里 kind 取 comment/string/number/keyword/
    function/type/annotation。"""
    spec: Lang = lang_spec(lang)
    spans: list[tuple[int, int, str]] = []
    length = len(text)
    if length > MAX_LINE_CHARS:
        return spans, STATE_NORMAL

    index = 0
    if start_state == STATE_BLOCK_COMMENT:
        close = spec.block_close
        end = text.find(close) if close else -1
        if end < 0:
            return [(0, length, "comment")], STATE_BLOCK_COMMENT
        spans.append((0, end + len(close), "comment"))
        index = end + len(close)
    elif start_state >= MULTILINE_BASE:
        slot = start_state - MULTILINE_BASE
        close = spec.multiline[slot] if slot < len(spec.multiline) else ""
        end = text.find(close) if close else -1
        if end < 0:
            return [(0, length, "string")], start_state
        spans.append((0, end + len(close), "string"))
        index = end + len(close)

    while index < length:
        char = text[index]

        if spec.line_comments and _starts(text, index, spec.line_comments):
            spans.append((index, length, "comment"))
            return spans, STATE_NORMAL

        if spec.block_open and text.startswith(spec.block_open, index):
            end = text.find(spec.block_close, index + len(spec.block_open))
            if end < 0:
                spans.append((index, length, "comment"))
                return spans, STATE_BLOCK_COMMENT
            spans.append((index, end + len(spec.block_close), "comment"))
            index = end + len(spec.block_close)
            continue

        hit = _multiline_at(spec, text, index)
        if hit is not None:
            slot, quote = hit
            end = text.find(quote, index + len(quote))
            if end < 0:
                spans.append((index, length, "string"))
                return spans, MULTILINE_BASE + slot
            spans.append((index, end + len(quote), "string"))
            index = end + len(quote)
            continue

        if char in spec.quotes:
            end = _scan_string(text, index, char, spec.escape)
            spans.append((index, end, "string"))
            index = end
            continue

        if spec.markup and char == "<":
            end = text.find(">", index + 1)
            end = length if end < 0 else end + 1
            spans.append((index, end, "type"))
            index = end
            continue

        if char.isdigit():
            index = _scan_number(text, index, spans)
            continue

        if spec.decorator and char == spec.decorator:
            cursor = index + 1
            while cursor < length and (text[cursor].isalnum() or text[cursor] in "_."):
                cursor += 1
            if cursor > index + 1:
                spans.append((index, cursor, "annotation"))
                index = cursor
                continue

        if char.isalpha() or char == "_":
            cursor = index
            while cursor < length and (text[cursor].isalnum() or text[cursor] == "_"):
                cursor += 1
            kind = _word_kind(spec, text, index, cursor)
            if kind is not None:
                spans.append((index, cursor, kind))
            index = cursor
            continue

        index += 1

    return spans, STATE_NORMAL


def _starts(text: str, index: int, prefixes: tuple) -> bool:
    return any(text.startswith(prefix, index) for prefix in prefixes)


def _multiline_at(spec: Lang, text: str, index: int):
    for slot, quote in enumerate(spec.multiline):
        if text.startswith(quote, index):
            return slot, quote
    return None


def _scan_string(text: str, index: int, quote: str, escape: bool) -> int:
    length = len(text)
    cursor = index + 1
    while cursor < length:
        if escape and text[cursor] == "\\":
            cursor += 2
            continue
        if text[cursor] == quote:
            return cursor + 1
        cursor += 1
    return length


def _scan_number(text: str, index: int, spans: list) -> int:
    length = len(text)
    cursor = index
    if text.startswith(("0x", "0X", "0b", "0B"), index):
        cursor += 2
        while cursor < length and (text[cursor].isalnum() or text[cursor] == "_"):
            cursor += 1
    else:
        while cursor < length and (text[cursor].isdigit() or text[cursor] in "._"):
            cursor += 1
        if cursor < length and text[cursor] in "eE":
            cursor += 1
            if cursor < length and text[cursor] in "+-":
                cursor += 1
            while cursor < length and text[cursor].isdigit():
                cursor += 1
    spans.append((index, cursor, "number"))
    return cursor


def _word_kind(spec: Lang, text: str, start: int, end: int):
    word = text[start:end]
    probe = word.lower() if spec.case_insensitive else word
    if probe in spec.keywords:
        return "keyword"
    after = text[end : end + 1]
    if after == "(":
        return "function"
    if spec.key_value and after in (":", "=") and not text[:start].strip():
        return "keyword"
    if spec.types and word[:1].isupper():
        return "type"
    return None


__all__ = [
    "MULTILINE_BASE",
    "MAX_LINE_CHARS",
    "STATE_BLOCK_COMMENT",
    "STATE_NORMAL",
    "tokenize_line",
]
