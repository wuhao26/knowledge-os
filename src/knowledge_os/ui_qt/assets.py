"""随包资源定位：开发态读仓库里的 `assets/`，打包后读 PyInstaller 解出的同一份。"""

from __future__ import annotations

import sys
from pathlib import Path


def assets_dir() -> Path:
    """资源目录。onedir / onefile 下 PyInstaller 都把它挂在 `sys._MEIPASS/assets`。"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "assets"
    # src/knowledge_os/ui_qt/assets.py -> [3] 是项目根
    return Path(__file__).resolve().parents[3] / "assets"


def asset_file(name: str) -> Path | None:
    path = assets_dir() / name
    return path if path.is_file() else None
