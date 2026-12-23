"""Markdown → HTML（Qt 富文本子集）：给只读预览用，不引入第三方依赖。

只处理预览需要的 CommonMark/GFM 子集：标题、段落、引用、有序 / 无序 / 任务列表、
围栏代码块、表格、分隔线、图片、行内格式与 `[[双向链接]]`。输出的是 QTextBrowser
能吃的 HTML，配色通过 inline style 注入，避免依赖 Qt 对 CSS 类的支持程度。
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Iterable

DEFAULT_COLORS = {
    "code_bg": "#f2f3f5",
    "code_fg": "#24292f",
    "quote": "#6b7280",
    "link": "#2563eb",
    "wiki": "#7c3aed",
    "border": "#e5e7eb",
    "muted": "#8a8f98",
}

_FENCE = re.compile(r"^(\s*)(```+|~~~+)\s*([\w+#.-]*)\s*$")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_TASK = re.compile(r"^\[([ xX])\]\s+(.*)$")
_QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
_TABLE_SPLIT = re.compile(r"(?<!\\)\|")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")

_CODE = re.compile(r"`([^`]+)`")
_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_WIKI = re.compile(r"\[\[([^\]]+)\]\]")
_BOLD = re.compile(r"(\*\*|__)(.+?)\1")
_STRIKE = re.compile(r"~~(.+?)~~")
_ITALIC = re.compile(r"(?<![\w*])\*(?!\*)([^*\n]+?)\*(?!\*)")

# 标题相对正文的倍率：Qt 默认 h1 是 2 倍，正文 12.5pt 时太大，自己收敛
HEADING_RATIOS = (1.55, 1.3, 1.12, 1.0, 1.0, 1.0)
HEADING_BASE_PT = 12.5


def _heading_pt(level: int, base_pt: float) -> float:
    ratio = HEADING_RATIOS[max(1, min(level, len(HEADING_RATIOS))) - 1]
    return round(base_pt * ratio, 1)


# ---------- 行内 ----------
def _image_src(src: str, base: Path | None) -> str:
    """相对图片路径换成绝对 file:// 地址，QTextBrowser 才找得到本机文件。"""
    if not base or re.match(r"^[a-zA-Z][\w+.-]*:", src) or src.startswith("//"):
        return src
    try:
        path = (base / src).resolve()
    except OSError:
        return src
    return path.as_uri() if path.exists() else src


def inline(text: str, colors: dict | None = None, base: Path | None = None) -> str:
    c = colors or DEFAULT_COLORS
    # 防御：预览是只读界面，上游万一传错（历史上传入过缩进整数），
    # 宁可少解析图片也不许在这里抛异常把整个打开流程打断。
    if base is not None and not isinstance(base, Path):
        base = Path(base) if isinstance(base, str) else None
    out = html.escape(text, quote=False)
    out = _IMAGE.sub(
        lambda m: f'<img src="{_image_src(m.group(2), base)}" alt="{m.group(1)}">',
        out,
    )
    out = _CODE.sub(
        lambda m: (
            f'<span style="font-family:Consolas,monospace;'
            f'background-color:{c["code_bg"]};color:{c["code_fg"]};">'
            f"&nbsp;{m.group(1)}&nbsp;</span>"
        ),
        out,
    )
    out = _WIKI.sub(
        lambda m: f'<span style="color:{c["wiki"]};">{m.group(1).split("|", 1)[-1]}</span>',
        out,
    )
    out = _LINK.sub(
        lambda m: f'<a href="{m.group(2)}" style="color:{c["link"]};">{m.group(1)}</a>',
        out,
    )
    out = _BOLD.sub(lambda m: f"<b>{m.group(2)}</b>", out)
    out = _STRIKE.sub(lambda m: f"<s>{m.group(1)}</s>", out)
    out = _ITALIC.sub(lambda m: f"<i>{m.group(1)}</i>", out)
    return out


def _code_block(code: str, lang: str, colors: dict) -> str:
    body = html.escape(code.rstrip("\n"), quote=False).replace(" ", "&nbsp;")
    if not body:
        body = "&nbsp;"
    label = (
        f'<div style="color:{colors["muted"]}; font-size:9pt;">{html.escape(lang)}</div>'
        if lang
        else ""
    )
    return (
        f'<table width="96%" cellspacing="0" cellpadding="8" '
        f'bgcolor="{colors["code_bg"]}"><tr><td>'
        f'{label}<pre style="margin:0; font-family:Consolas,monospace; '
        f'color:{colors["code_fg"]};">{body}</pre></td></tr></table>'
    )


def _table(rows: list[list[str]], colors: dict, base: Path | None = None) -> str:
    if not rows:
        return ""
    head = rows[0]
    body = rows[1:]
    cells = "".join(
        f'<th align="left" bgcolor="{colors["code_bg"]}">{inline(cell, colors, base)}</th>'
        for cell in head
    )
    out = [
        f'<table width="100%" border="1" cellspacing="0" cellpadding="6" '
        f'style="border-color:{colors["border"]};">',
        f"<tr>{cells}</tr>",
    ]
    for row in body:
        tds = "".join(f'<td align="left">{inline(cell, colors, base)}</td>' for cell in row)
        out.append(f"<tr>{tds}</tr>")
    out.append("</table>")
    return "".join(out)


def _split_row(line: str) -> list[str]:
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    return [part.strip() for part in _TABLE_SPLIT.split(text)]


def _list_items(lines: Iterable[str], colors: dict, base_dir: Path | None = None) -> str:
    """一层列表：同级缩进归一组，更深缩进递归成嵌套列表。

    任务列表（`- [ ]`）不走 `<li>`：Qt 会同时画出列表圆点和方框，看起来像两套标记，
    改成带缩进的段落，只留方框。

    `base_dir` 是文档目录（给相对图片路径用），和下面的缩进宽度 `indent_base`
    是两个东西——曾经同名复用，嵌套列表里的图片就拿到了整数，直接崩。
    """
    items: list[tuple[str, str, str]] = []  # (缩进, 标记, 内容)
    for line in lines:
        match = _LIST.match(line)
        if not match:
            if items and line.strip():
                indent, marker, content = items[-1]
                items[-1] = (indent, marker, content + " " + line.strip())
            continue
        items.append((match.group(1).expandtabs(4), match.group(2), match.group(3)))
    if not items:
        return ""
    if all(_TASK.match(content) for _indent, _marker, content in items):
        out = []
        for _indent, _marker, content in items:
            task = _TASK.match(content)
            box = "☑" if task.group(1).lower() == "x" else "☐"
            out.append(
                f'<p style="margin-left:24px; margin-top:0; margin-bottom:2px;">'
                f"{box} {inline(task.group(2), colors, base_dir)}</p>"
            )
        return "".join(out)

    indent_base = min(len(item[0]) for item in items)
    ordered = items[0][1][0].isdigit()
    out = ["<ol>" if ordered else "<ul>"]
    index = 0
    while index < len(items):
        indent, marker, content = items[index]
        if len(indent) > indent_base:
            nested: list[str] = []
            while index < len(items) and len(items[index][0]) > indent_base:
                nested.append(
                    " " * (len(items[index][0]) - indent_base)
                    + items[index][1]
                    + " "
                    + items[index][2]
                )
                index += 1
            out.append("<li>" + _list_items(nested, colors, base_dir) + "</li>")
            continue
        task = _TASK.match(content)
        if task:
            box = "☑" if task.group(1).lower() == "x" else "☐"
            out.append(f"<li>{box} {inline(task.group(2), colors, base_dir)}</li>")
        else:
            out.append(f"<li>{inline(content, colors, base_dir)}</li>")
        index += 1
    out.append("</ol>" if ordered else "</ul>")
    return "".join(out)


# ---------- 块级 ----------
def to_html(
    text: str, colors: dict | None = None, base: Path | None = None, base_pt: float | None = None
) -> str:
    """把 Markdown 原文转成 QTextBrowser 可渲染的 HTML 片段。

    `base_pt` 是预览正文字号（pt）。标题按它乘固定倍率显式给 pt：Qt 内置的
    h1/h2 默认倍率太大，正文放大后会顶到天花板，这里自己收一收。
    """
    c = {**DEFAULT_COLORS, **(colors or {})}
    root_pt = base_pt or HEADING_BASE_PT
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    index = 0
    heading_no = 0

    def blank(index: int) -> bool:
        return not lines[index].strip()

    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue

        fence = _FENCE.match(line)
        if fence:
            marker, lang = fence.group(2), fence.group(3)
            index += 1
            body: list[str] = []
            while index < len(lines) and not lines[index].strip().startswith(marker):
                body.append(lines[index])
                index += 1
            index += 1
            out.append(_code_block("\n".join(body), lang, c))
            continue

        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            heading_no += 1
            out.append(
                f'<a name="h{heading_no}"></a>'
                f'<h{level} style="font-size:{_heading_pt(level, root_pt)}pt;">'
                f"{inline(heading.group(2), c, base)}</h{level}>"
            )
            index += 1
            continue

        if _HR.match(line):
            out.append(f'<hr style="border:0; border-top:1px solid {c["border"]};">')
            index += 1
            continue

        if (
            line.lstrip().startswith("|")
            and index + 1 < len(lines)
            and _TABLE_SEP.match(lines[index + 1])
        ):
            rows = [_split_row(line)]
            index += 2
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append(_split_row(lines[index]))
                index += 1
            out.append(_table(rows, c, base))
            continue

        quote = _QUOTE.match(line)
        if quote:
            body = []
            while index < len(lines):
                matched = _QUOTE.match(lines[index])
                if not matched:
                    break
                body.append(matched.group(1))
                index += 1
            out.append(
                f'<table cellspacing="0" cellpadding="0"><tr>'
                f'<td bgcolor="{c["quote"]}" width="3">&nbsp;</td>'
                f"<td>&nbsp;&nbsp;{inline(' '.join(body), c, base)}</td></tr></table>"
            )
            continue

        if _LIST.match(line):
            block: list[str] = []
            while index < len(lines):
                current = lines[index]
                if _LIST.match(current) or (current[:1] in (" ", "\t") and current.strip()):
                    block.append(current)
                    index += 1
                    continue
                break
            out.append(_list_items(block, c, base))
            continue

        para: list[str] = []
        while index < len(lines):
            current = lines[index]
            if (
                not current.strip()
                or _FENCE.match(current)
                or _HEADING.match(current)
                or _HR.match(current)
                or _LIST.match(current)
                or _QUOTE.match(current)
                or current.lstrip().startswith("|")
            ):
                break
            para.append(current.strip())
            index += 1
        out.append(f"<p>{inline(' '.join(para), c, base)}</p>")

    return "\n".join(out)


def heading_anchor(index: int) -> str:
    """第 index 个标题（从 1 开始）在预览里的锚点名，标题与源码标题顺序一致。"""
    return f"h{index}"


__all__ = ["DEFAULT_COLORS", "heading_anchor", "inline", "to_html"]
