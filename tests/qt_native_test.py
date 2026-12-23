"""界面只剩 Qt 原生：运行期不带皮肤库，窗口是真窗口，图标来自系统。

方案 02 的 A4 / A5 / A8 / A9 / A10 在这里落地。分工是：
`test_architecture.py` 查源码里的 import（A1），这个用例查跑起来之后的事实——
`sys.modules` 里有没有混进皮肤库、窗口是不是带系统标题栏的真窗口、控件上有没有
被塞样式表、文件图标是不是系统给的。

    python tests/qt_native_test.py
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import finish, mkdtemp, ui_kb  # noqa: E402

import knowledge_os.config as config  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-qt-native-"))
config.APP_ROOT = tmp
config.DEFAULT_DATA_DIR = tmp / "data"
KB = ui_kb(tmp)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from knowledge_os.ui_qt import theme  # noqa: E402
from knowledge_os.ui_qt.main_window import MainQtWindow  # noqa: E402

app = QApplication(sys.argv[:1])
theme.setup(app)
cfg = config.load()
window = MainQtWindow(cfg)
window.show()
app.processEvents()

# A4：运行期没把皮肤库拉进来（源码查过之后，还要确认它不是被别的包顺带 import 的）
for name in ("qfluentwidgets", "qframelesswindow", "darkdetect", "win32api", "win32gui"):
    assert name not in sys.modules, f"{name} 被拉进运行期了"
print("运行期依赖: 只有 Qt")

# A5：真窗口，不是自绘无边框窗口；标题取自配置
flags = window.windowFlags()
assert flags & Qt.WindowTitleHint, flags
assert not (flags & Qt.FramelessWindowHint), flags
assert window.windowTitle() == cfg.window_title, window.windowTitle()
print("窗口: 系统标题栏，标题", window.windowTitle())

# A8：全应用没有样式表
assert QApplication.instance().styleSheet() == ""
for widget in (window, window.doc_bar, window.knowledge_page, window.knowledge_page.sidebar):
    assert widget.styleSheet() == "", widget.__class__.__name__
print("样式表: 全空")

# A9：旧控件名在源码里一个不留（含注释）。
# 每条是正则：前面不许紧贴字母，免得把 QPlainTextEdit / QTreeWidget 误判成旧控件
OLD_NAMES = (
    r"qfluentwidgets",
    r"(?<![A-Za-z])TreeWidget\(",
    r"RoundMenu",
    r"MessageBoxBase",
    r"SmoothScrollArea",
    r"(?<![A-Za-z])CardWidget",
    r"CaptionLabel",
    r"StrongBodyLabel",
    r"SubtitleLabel",
    r"TransparentToolButton",
    r"TransparentPushButton",
    r"SearchLineEdit",
    r"(?<![A-Za-z])PlainTextEdit\(",
    r"(?<![A-Za-z])ListWidget\(",
    r"InfoBar",
    r"FluentIcon",
    r"setTheme",
    r"setThemeColor",
    r"isDarkTheme",
    r"qconfig",
    r"systemTitleBarRect",
    r"setMicaEffectEnabled",
    r"DwmSetWindowAttribute",
)
hits: list[str] = []
for path in (Path(__file__).resolve().parents[1] / "src").rglob("*.py"):
    text = path.read_text(encoding="utf-8")
    for pattern in OLD_NAMES:
        if re.search(pattern, text):
            hits.append(f"{path.name}: {pattern}")
assert not hits, hits
print("旧控件名: 零命中")

# A10：文件图标来自系统（8 个样例格式各有一个非空图标），没往 assets 里加图标
from knowledge_os.design.widgets import file_icon, folder_icon  # noqa: E402

for name in (
    "读书笔记.md",
    "想法碎片.txt",
    "样例.py",
    "示意图.png",
    "产品手册.pdf",
    "书.epub",
    "邮件示例.eml",
    "表格.xlsx",
):
    icon = file_icon(KB / name)
    assert not icon.isNull(), name
assert not folder_icon().isNull()
assets_icons = list((Path(__file__).resolve().parents[1] / "assets").glob("*.png"))
assert all("icon" not in path.name for path in assets_icons), assets_icons
print("图标: 系统关联图标")

# A7：深浅色没有开关可点，侧栏两个入口都能显隐
from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton,
    QLabel,
    QLineEdit,
)

THEME_WORDS = ("主题", "深色", "浅色", "外观", "配色")
labels: list[str] = []
for page in (window.knowledge_page, window.about_page):
    for cls in (QAbstractButton, QLabel, QLineEdit, QAction):
        for item in page.findChildren(cls):
            text = getattr(item, "text", None)
            text = text() if callable(text) else text
            if text:
                labels.append(str(text))
for word in THEME_WORDS:
    assert not [t for t in labels if word in t], (word, [t for t in labels if word in t])
print("主题开关: 界面文案里没有")

side = window.knowledge_page.side
assert not side.isHidden()
window.shortcut_side.activated.emit()  # Ctrl+Shift+B
app.processEvents()
assert side.isHidden(), "Ctrl+Shift+B 没收起侧栏"
window.shortcut_side.activated.emit()
app.processEvents()
assert not side.isHidden(), "Ctrl+Shift+B 没恢复侧栏"
window.title_nav_knowledge.click()  # 工具条上的「知识库」
app.processEvents()
app.processEvents()
assert side.isHidden(), "工具条「知识库」没收起侧栏"
window.title_nav_knowledge.click()
app.processEvents()
assert not side.isHidden(), "工具条「知识库」没恢复侧栏"
print("侧栏显隐: 快捷键与工具条按钮都生效")

window.close()
finish("Qt 原生界面自检通过")
