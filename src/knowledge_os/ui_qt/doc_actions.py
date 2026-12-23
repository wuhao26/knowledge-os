"""工具条右侧的文档动作：收藏 / 分屏预览 / 大纲。

三枚按钮挂在工具条最右边，打开文档时各自按可用性出现：收藏对所有格式可用，
预览与大纲只有 Markdown 可用。状态（已收藏 / 已开预览 / 侧栏展开）走按钮自己的
checked 态，由系统风格画出来，不再手工给图标染强调色。
"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..design.widgets import tool_button


class DocActions(QWidget):
    """收藏 → 分屏预览 → 大纲，横排在工具条右侧。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("docActions")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 4, 0)
        row.setSpacing(2)

        self.favorite = tool_button(self, "收藏", "收藏", checkable=True)
        self.preview = tool_button(self, "预览", "分屏预览", checkable=True)
        self.outline = tool_button(self, "大纲", "大纲")
        for button in self.buttons():
            button.hide()
            row.addWidget(button)

    def buttons(self):
        return (self.favorite, self.preview, self.outline)


__all__ = ["DocActions"]
