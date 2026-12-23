"""Qt 原生控件小工具。

替换旧皮肤库里那几类「自带皮肤」的小部件：标签、工具按钮、主按钮、
提示与确认框。实现只用 Qt 自带控件与系统图标，颜色取自系统调色板，字号字重
用 QFont 表达，深浅色与高对比度交给操作系统，不写任何自定义样式表。

放在 `design/` 而不是 `ui_qt/`：viewers 也要用这一层，而架构守卫不允许 viewers
反过来依赖 `ui_qt`。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFileInfo, Qt
from PySide6.QtGui import QFont, QIcon, QPalette
from PySide6.QtWidgets import (
    QFileIconProvider,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QToolButton,
    QWidget,
)

_PROVIDER = QFileIconProvider()
_FILE_ICONS: dict[str, QIcon] = {}


def file_icon(path: str | Path | None) -> QIcon:
    """按真实路径取系统关联图标；同一后缀只问一次系统，避免逐行查表。

    树、搜索结果里的路径都真实存在，`QFileIconProvider` 会给出资源管理器里
    同一个图标；路径为空时退回通用文件图标。
    """
    suffix = Path(str(path)).suffix.lower() if path else ""
    icon = _FILE_ICONS.get(suffix)
    if icon is not None:
        return icon
    if path:
        icon = _PROVIDER.icon(QFileInfo(str(path)))
    else:
        icon = QIcon()
    if icon.isNull():
        icon = _PROVIDER.icon(QFileIconProvider.IconType.File)
    _FILE_ICONS[suffix] = icon
    return icon


def folder_icon() -> QIcon:
    """目录图标（系统文件夹图标）。"""
    return _PROVIDER.icon(QFileIconProvider.IconType.Folder)


def _scaled(label: QLabel, delta: float = 0.0, bold: bool = False) -> QLabel:
    font = label.font()
    if delta:
        font.setPointSizeF(max(6.0, font.pointSizeF() + delta))
    if bold:
        font.setWeight(QFont.DemiBold)
    label.setFont(font)
    return label


def hint_label(parent: QWidget | None = None, text: str = "") -> QLabel:
    """次要说明文字：小一号，颜色用调色板的「占位」角色（深浅色都由系统给）。"""
    label = QLabel(text, parent)
    _scaled(label, -1.0)
    label.setForegroundRole(QPalette.PlaceholderText)
    return label


def strong_label(parent: QWidget | None = None, text: str = "") -> QLabel:
    """需要强调的字段名 / 标题行。"""
    return _scaled(QLabel(text, parent), 0.0, bold=True)


def subtitle_label(parent: QWidget | None = None, text: str = "") -> QLabel:
    """小节标题。"""
    label = QLabel(text, parent)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() + 3.0)
    font.setWeight(QFont.DemiBold)
    label.setFont(font)
    return label


def tool_button(
    parent: QWidget | None = None,
    text: str = "",
    tip: str = "",
    checkable: bool = False,
) -> QToolButton:
    """工具条按钮：只显文字，平时无边框、悬停才起（系统 ToolButton 观感）。

    状态（已收藏 / 已开预览 / 侧栏展开）一律用 `setCheckable` + `setChecked`
    交给系统画，不再手工给图标染强调色。
    """
    button = QToolButton(parent)
    button.setText(text)
    button.setToolButtonStyle(Qt.ToolButtonTextOnly)
    button.setAutoRaise(True)
    button.setCheckable(checkable)
    if tip:
        button.setToolTip(tip)
    return button


def primary_button(text: str, parent: QWidget | None = None) -> QPushButton:
    """空状态 / 对话框里的主操作：系统默认按钮，回车即可触发。"""
    button = QPushButton(text, parent)
    button.setDefault(True)
    return button


def toast(widget: QWidget | None, message: str, timeout: int = 3000) -> None:
    """非阻断提示：写到所在窗口的状态栏。

    浮条式提示（贴在窗口顶部自己飘走的那种）没有原生对应物，这里用最接近的系统设施：
    主窗口状态栏。没有状态栏的场合（对话框、离屏测试里的裸控件）退到工具提示，
    信息不丢但也不打扰。
    """
    window = widget.window() if widget is not None else None
    handler = getattr(window, "show_toast", None)
    if callable(handler):
        handler(message, timeout)
        return
    status = getattr(window, "statusBar", None)
    if callable(status):
        status().showMessage(message, timeout)
        return
    if widget is not None:
        widget.setToolTip(message)


def confirm(
    parent: QWidget | None,
    title: str,
    text: str,
    ok: str = "确定",
    cancel: str = "取消",
) -> bool:
    """需要用户点头的确认框；默认落在「取消」上，误按回车不会毁数据。"""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Warning)
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.button(QMessageBox.Yes).setText(ok)
    box.button(QMessageBox.No).setText(cancel)
    box.setDefaultButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes


def notice(parent: QWidget | None, title: str, text: str) -> None:
    """只需要看一眼的告知框。"""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Information)
    box.setStandardButtons(QMessageBox.Ok)
    box.exec()


def ask_text(
    parent: QWidget | None,
    title: str,
    label: str,
    default: str = "",
) -> str | None:
    """单行输入（新建文件 / 文件夹、内联改名之外的命名入口）。

    用户取消返回 None，输入空串也返回 None——调用方一律按「取消」处理。
    """
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.Normal, default)
    if not ok or not text.strip():
        return None
    return text.strip()


__all__ = [
    "ask_text",
    "confirm",
    "file_icon",
    "folder_icon",
    "hint_label",
    "notice",
    "primary_button",
    "strong_label",
    "subtitle_label",
    "toast",
    "tool_button",
]
