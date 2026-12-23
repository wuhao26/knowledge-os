"""Office 文档纯解析：docx / xlsx / odt / ods / odp 直接读 zip + XML，不依赖 Qt。

只取正文、标题和表格；样式、图片、图表不渲染，超出上限的行列会截断并注明。
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

MAX_ROWS = 200
MAX_COLS = 24
MAX_SHEETS = 4

NS_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml(zf: zipfile.ZipFile, name: str) -> ET.Element:
    try:
        raw = zf.read(name)
    except KeyError as exc:
        raise ValueError(f"文件里找不到 {name}，可能不是标准格式") from exc
    return ET.fromstring(raw)


def _text_of(el: ET.Element) -> str:
    return "".join(node.text or "" for node in el.iter() if _local(node.tag) == "t")


# ---------- docx ----------
def _docx_paragraph(p: ET.Element) -> str:
    texts = []
    for node in p.iter():
        kind = _local(node.tag)
        if kind == "t":
            texts.append(escape(node.text or ""))
        elif kind == "tab":
            texts.append("    ")
        elif kind == "br":
            texts.append("<br>")
    body = "".join(texts).strip()
    if not body:
        return ""
    style = p.find(f"{NS_W}pPr/{NS_W}pStyle")
    level = 0
    if style is not None:
        val = style.get(f"{NS_W}val", "")
        match = re.search(r"(?:Heading|heading|标题)\s*(\d)", val)
        if match:
            level = min(4, max(1, int(match.group(1))))
        elif val.lower() in ("title", "标题"):
            level = 1
    if level:
        return f"<h{level}>{body}</h{level}>"
    return f"<p>{body}</p>"


def _docx_table(tbl: ET.Element) -> str:
    rows = []
    for tr in tbl.iter(f"{NS_W}tr"):
        cells = []
        for tc in tr.iter(f"{NS_W}tc"):
            parts = []
            for p in tc.iter(f"{NS_W}p"):
                line = _text_of(p).strip()
                if line:
                    parts.append(line)
            cells.append("<br>".join(escape(part) for part in parts))
        if cells:
            rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    if not rows:
        return ""
    return "<table>" + "".join(rows) + "</table>"


def render_docx(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as zf:
        root = _xml(zf, "word/document.xml")
    body = root.find(f"{NS_W}body")
    if body is None:
        raise ValueError("Word 文档没有正文")
    out = []
    for child in body:
        kind = _local(child.tag)
        if kind == "p":
            out.append(_docx_paragraph(child))
        elif kind == "tbl":
            out.append(_docx_table(child))
    html = "".join(out) or "<p class='note'>（空白文档）</p>"
    return html, f"Word · {len([x for x in out if x])} 段内容"


# ---------- xlsx ----------
def _col_index(ref: str, fallback: int) -> int:
    letters = re.match(r"[A-Z]+", ref or "")
    if not letters:
        return fallback
    index = 0
    for ch in letters.group(0):
        index = index * 26 + (ord(ch) - 64)
    return index - 1


def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
    try:
        root = _xml(zf, "xl/sharedStrings.xml")
    except ValueError:
        return []
    result = []
    for si in root:
        result.append("".join(node.text or "" for node in si.iter() if _local(node.tag) == "t"))
    return result


def _xlsx_sheet_rows(
    zf: zipfile.ZipFile, target: str, shared: list[str]
) -> tuple[list[list[str]], int, bool]:
    sheet = _xml(zf, target)
    data = sheet.find(f"{NS_S}sheetData")
    if data is None:
        return [], 0, False
    rows: list[list[str]] = []
    truncated = False
    total_rows = 0
    for row in data.findall(f"{NS_S}row"):
        total_rows += 1
        if len(rows) >= MAX_ROWS:
            truncated = True
            continue
        cells: list[str] = []
        next_index = 0
        for cell in row.findall(f"{NS_S}c"):
            index = _col_index(cell.get("r", ""), next_index)
            if index >= MAX_COLS:
                truncated = True
                continue
            while len(cells) < index:
                cells.append("")
            kind = cell.get("t", "")
            value = ""
            if kind == "inlineStr":
                value = "".join(n.text or "" for n in cell.iter() if _local(n.tag) == "t")
            else:
                v = cell.find(f"{NS_S}v")
                raw = v.text if v is not None else ""
                if kind == "s":
                    try:
                        value = shared[int(raw)]
                    except (ValueError, IndexError):
                        value = raw
                elif kind == "b":
                    value = "TRUE" if raw == "1" else "FALSE"
                else:
                    value = raw
            cells.append(value)
            next_index = index + 1
        rows.append(cells)
    return rows, total_rows, truncated


def parse_xlsx(path: Path) -> list[dict]:
    """返回 [{name, rows, total_rows, truncated}]，供表格视图按工作表切换。"""
    with zipfile.ZipFile(path) as zf:
        wb = _xml(zf, "xl/workbook.xml")
        rels = _xml(zf, "xl/_rels/workbook.xml.rels")
        targets = {rel.get("Id"): rel.get("Target", "") for rel in rels}
        shared = _shared_strings(zf)

        sheets = wb.find(f"{NS_S}sheets")
        entries = list(sheets) if sheets is not None else []
        result = []
        for sheet in entries[:MAX_SHEETS]:
            name = sheet.get("name", "Sheet")
            rid = sheet.get(f"{NS_R}id")
            target = targets.get(rid, "")
            if not target:
                continue
            if target.startswith("/"):
                target = target.lstrip("/")
            else:
                target = posixpath.normpath(posixpath.join("xl", target))
            rows, total_rows, truncated = _xlsx_sheet_rows(zf, target, shared)
            result.append(
                {"name": name, "rows": rows, "total_rows": total_rows, "truncated": truncated}
            )
    if not result:
        raise ValueError("工作簿里没有可显示的工作表")
    return result


def render_xlsx(path: Path) -> tuple[str, str]:
    sheets = parse_xlsx(path)
    out = []
    for sheet in sheets:
        rows = "".join(
            "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>"
            for row in sheet["rows"]
        )
        note = f"（只显示前 {MAX_ROWS} 行）" if sheet["truncated"] else ""
        out.append(
            f"<div class='sheet-title'>{escape(sheet['name'])} {note}</div><table>{rows}</table>"
        )
    return "".join(out), f"Excel · {len(sheets)} 个工作表"


# ---------- ODF ----------
NS_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
NS_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
NS_DRAW = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"


def _odf_paragraph(el: ET.Element) -> str:
    body = "".join(node.text or "" for node in el.iter() if _local(node.tag) == "t" and node.text)
    body = body.strip()
    if not body:
        return ""
    if _local(el.tag) == "h":
        level = el.get(f"{NS_TEXT}outline-level", "1")
        try:
            level = min(4, max(1, int(level)))
        except ValueError:
            level = 1
        return f"<h{level}>{escape(body)}</h{level}>"
    return f"<p>{escape(body)}</p>"


def _odf_table_html(table: ET.Element) -> str:
    rows = []
    for row in table.iter(f"{NS_TABLE}table-row"):
        cells = []
        for cell in row.iter(f"{NS_TABLE}table-cell"):
            text = " ".join(
                "".join(n.text or "" for n in p.iter() if _local(n.tag) == "t")
                for p in cell.iter(f"{NS_TEXT}p")
            ).strip()
            cells.append(f"<td>{escape(text)}</td>")
            if len(cells) >= MAX_COLS:
                break
        if cells:
            rows.append("<tr>" + "".join(cells) + "</tr>")
        if len(rows) >= MAX_ROWS:
            break
    return "<table>" + "".join(rows) + "</table>" if rows else ""


def _odf_walk(el: ET.Element, out: list[str]) -> None:
    for child in el:
        kind = _local(child.tag)
        if kind == "table":
            out.append(_odf_table_html(child))
        elif kind in ("p", "h"):
            out.append(_odf_paragraph(child))
        else:
            _odf_walk(child, out)


def _odf_text_body(root: ET.Element, kind: str) -> str:
    if kind in ("ods", "odp"):
        blocks = [el for el in root.iter() if _local(el.tag) in ("table", "page")]
        out = []
        for block in blocks:
            title = block.get(f"{NS_TABLE}name") or block.get(f"{NS_DRAW}name") or ""
            if title:
                out.append(f"<div class='sheet-title'>{escape(title)}</div>")
            if _local(block.tag) == "table":
                out.append(_odf_table_html(block))
            else:
                for el in block.iter():
                    if _local(el.tag) in ("p", "h"):
                        out.append(_odf_paragraph(el))
        return "".join(out)
    out: list[str] = []
    body = root.find(f".//{NS_TEXT}text")
    _odf_walk(body if body is not None else root, out)
    return "".join(out)


def render_odf(path: Path, kind: str) -> tuple[str, str]:
    with zipfile.ZipFile(path) as zf:
        root = _xml(zf, "content.xml")
    html = _odf_text_body(root, kind) or "<p class='note'>（没有可显示的正文）</p>"
    labels = {"odt": "ODT 文档", "ods": "ODS 表格", "odp": "ODP 演示"}
    return html, labels.get(kind, "OpenDocument")


def render_odt(path: Path) -> tuple[str, str]:
    return render_odf(path, "odt")


def render_ods(path: Path) -> tuple[str, str]:
    return render_odf(path, "ods")


def render_odp(path: Path) -> tuple[str, str]:
    return render_odf(path, "odp")
