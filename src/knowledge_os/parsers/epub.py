"""EPUB 纯解析：安全解包、按 OPF spine 生成章节列表，不依赖 Qt。"""

from __future__ import annotations

import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS_CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"
NS_OPF = "{http://www.idpf.org/2007/opf}"


def _safe_extract(zf: zipfile.ZipFile, target: Path) -> None:
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/"):
            continue
        path = target / name
        if info.is_dir():
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(path, "wb") as dst:
            dst.write(src.read())


def _chapter_title(html_text: str, fallback: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.S | re.I)
    title = re.sub(r"<[^>]+>", "", match.group(1)).strip() if match else ""
    return title or fallback


def parse_epub(path: Path, workdir: Path) -> list[tuple[str, Path]]:
    with zipfile.ZipFile(path) as zf:
        _safe_extract(zf, workdir)
        container = ET.fromstring(zf.read("META-INF/container.xml"))
        rootfile = container.find(f".//{NS_CONTAINER}rootfile")
        if rootfile is None:
            raise ValueError("EPUB 缺少 container.xml 里的 rootfile")
        opf_path = rootfile.get("full-path", "")
        if not opf_path:
            raise ValueError("EPUB 的 OPF 路径为空")
        opf = ET.fromstring(zf.read(opf_path))

    base = posixpath.dirname(opf_path)
    manifest = {}
    for item in opf.iter(f"{NS_OPF}item"):
        manifest[item.get("id")] = item.get("href", "")
    spine = [ref.get("idref") for ref in opf.iter(f"{NS_OPF}itemref")]

    chapters = []
    for ref in spine:
        href = manifest.get(ref, "")
        if not href:
            continue
        rel = posixpath.normpath(posixpath.join(base, href))
        file = workdir / rel
        if not file.exists():
            continue
        try:
            text = file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            text = ""
        chapters.append((_chapter_title(text, file.stem), file))
    if not chapters:
        for href in manifest.values():
            if href.lower().endswith((".xhtml", ".html", ".htm")):
                rel = posixpath.normpath(posixpath.join(base, href))
                file = workdir / rel
                if file.exists():
                    chapters.append((file.stem, file))
    if not chapters:
        raise ValueError("EPUB 里没有可显示的章节")
    return chapters
