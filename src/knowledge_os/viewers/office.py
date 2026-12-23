"""Office 表格视图：Excel 式只读网格，数据来自 parsers.office。"""

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QTabBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..design.tokens import SPACE_XS
from ..design.widgets import hint_label
from ..parsers.office import parse_xlsx
from .base import FormatView


class XlsxView(FormatView, QWidget):
    """Excel 式布局：顶部工作表标签，主体只读网格，底部状态行。"""

    modified = Signal()

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName("xlsxView")
        self.path: Path | None = None
        self._sheets: list[dict] = []

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(SPACE_XS)

        self.tabs = QTabBar(self)
        self.tabs.setObjectName("officeTabs")
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self._load_sheet)
        box.addWidget(self.tabs)

        self.table = QTableWidget(self)
        self.table.setObjectName("officeTable")
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.horizontalHeader().setDefaultSectionSize(112)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        box.addWidget(self.table, 1)

        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(SPACE_XS)
        self.info = hint_label(self)
        bar.addWidget(self.info, 1)
        box.addLayout(bar)
        self._apply_style()

    def _apply_style(self) -> None:
        """底色、标签页与网格的规则见全局表的 `xlsx` / `office*` 四条。"""

    def open_path(self, path: Path) -> tuple[bool, str]:
        self.path = path
        try:
            self._sheets = parse_xlsx(path)
        except (zipfile.BadZipFile, KeyError, ValueError, ET.ParseError) as exc:
            if isinstance(exc, zipfile.BadZipFile):
                return False, "Excel 文件已损坏，或不是有效的 .xlsx 文档"
            return False, f"Excel 解析失败：{exc}"
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for sheet in self._sheets:
            self.tabs.addTab(sheet["name"])
        self.tabs.blockSignals(False)
        self.tabs.setCurrentIndex(0)
        self._load_sheet(0)
        return True, ""

    def _load_sheet(self, index: int) -> None:
        if not (0 <= index < len(self._sheets)):
            return
        sheet = self._sheets[index]
        rows = sheet["rows"]
        cols = max((len(row) for row in rows), default=0)
        # 补齐空白行列，让只读网格填满视口，接近 Excel 的观感
        show_rows = max(len(rows), 30)
        show_cols = max(cols, 8)
        self.table.clear()
        self.table.setRowCount(show_rows)
        self.table.setColumnCount(show_cols)
        self.table.setHorizontalHeaderLabels([_col_label(i) for i in range(show_cols)])
        self.table.setVerticalHeaderLabels([str(i + 1) for i in range(show_rows)])
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                self.table.setItem(r, c, item)
        note = f" · 原表 {sheet['total_rows']} 行，已截断" if sheet["truncated"] else ""
        self.info.setText(
            f"Excel · {len(self._sheets)} 个工作表 · 当前「{sheet['name']}」"
            f"{len(rows)} 行 × {cols} 列{note}"
        )

    def save(self) -> tuple[bool, str]:
        return False, "只读预览，不支持保存"

    def is_dirty(self) -> bool:
        return False

    def apply_theme(self) -> None:
        self._apply_style()
        index = self.tabs.currentIndex()
        if index >= 0:
            self._load_sheet(index)


def _col_label(index: int) -> str:
    label = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        label = chr(65 + rem) + label
    return label
