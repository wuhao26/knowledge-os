"""语言表与逐行词法。只依赖标准库，供代码视图与 Markdown 预览共用。"""

from __future__ import annotations

from .langs import (
    CODE_SUFFIXES,
    EXTENSIONS,
    KEYWORDS,
    LANG_TABLE,
    LANGS,
    Lang,
    lang_spec,
    language_for,
    syntax_text_exts,
)
from .lexer import (
    MAX_LINE_CHARS,
    MULTILINE_BASE,
    STATE_BLOCK_COMMENT,
    STATE_NORMAL,
    tokenize_line,
)

__all__ = [
    "CODE_SUFFIXES",
    "EXTENSIONS",
    "KEYWORDS",
    "LANGS",
    "LANG_TABLE",
    "Lang",
    "MAX_LINE_CHARS",
    "MULTILINE_BASE",
    "STATE_BLOCK_COMMENT",
    "STATE_NORMAL",
    "lang_spec",
    "language_for",
    "syntax_text_exts",
    "tokenize_line",
]
