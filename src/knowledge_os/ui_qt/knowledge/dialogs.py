"""知识库的新建 / 重命名输入框。

自绘的对话框基类换成原生 QDialog + QDialogButtonBox，行为不变：
`exec()` 返回是否有结果，结果放在 `payload` 里；空名与非法字符在 `validate()` 里挡掉，
提示写在对话框自己的状态行，不再弹浮条。
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QVBoxLayout,
)

from ...design.widgets import hint_label, subtitle_label

INVALID_CHARS = '\\/:*?"<>|'


class NameDialog(QDialog):
    """新建 / 重命名用的小输入框。"""

    def __init__(self, parent=None, title: str = "名称", placeholder: str = "", initial: str = ""):
        super().__init__(parent)
        self.payload: str | None = None
        self.setWindowTitle(title)
        self.setMinimumWidth(380)

        box = QVBoxLayout(self)
        box.addWidget(subtitle_label(self, title))

        self.line = QLineEdit(self)
        self.line.setPlaceholderText(placeholder)
        self.line.setText(initial)
        self.line.selectAll()
        box.addWidget(self.line)

        self.hint = hint_label(self)
        self.hint.setWordWrap(True)
        box.addWidget(self.hint)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=self)
        buttons.button(QDialogButtonBox.Ok).setText("确定")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

        self.line.setFocus()

    def validate(self) -> bool:
        """名称合法返回 True；不合法时把原因写在对话框的状态行里。"""
        text = self.line.text().strip()
        if not text:
            self.hint.setText("名称不能为空")
            return False
        if any(ch in text for ch in INVALID_CHARS):
            self.hint.setText('文件名里不能出现 \\ / : * ? " < > |')
            return False
        self.payload = text
        return True

    def _accept_if_valid(self) -> None:
        if self.validate():
            self.accept()


__all__ = ["NameDialog"]
