"""邮件阅读视图：Outlook 式主题 / 收发信息 / 附件 / 正文，数据来自 parsers.eml。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..design.tokens import SPACE_M, SPACE_S
from ..design.widgets import hint_label, strong_label, subtitle_label
from ..parsers.eml import MAX_ATTACHMENTS, Message, _info, _size, parse_eml
from .base import FormatView
from .rich_text import html_document


class EmlView(FormatView, QWidget):
    """Outlook 阅读窗格：上方主题与收发信息，中间附件，下面正文。"""

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName("emlView")
        self.path: Path | None = None
        self.message: Message | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header = QWidget(self)
        self.header.setObjectName("emlHeader")
        head = QVBoxLayout(self.header)
        head.setContentsMargins(32, 22, 32, 18)
        head.setSpacing(10)

        self.subject = subtitle_label(self.header)
        self.subject.setObjectName("emlSubject")
        self.subject.setWordWrap(True)
        head.addWidget(self.subject)

        sender_row = QHBoxLayout()
        sender_row.setSpacing(SPACE_M)
        self.avatar = QLabel(self.header)
        self.avatar.setObjectName("emlAvatar")
        self.avatar.setFixedSize(34, 34)
        self.avatar.setFrameShape(QFrame.StyledPanel)
        self.avatar.setAlignment(Qt.AlignCenter)
        sender_row.addWidget(self.avatar, 0, Qt.AlignTop)

        who = QVBoxLayout()
        who.setSpacing(1)
        self.sender = strong_label(self.header)
        who.addWidget(self.sender)
        self.sender_detail = hint_label(self.header)
        who.addWidget(self.sender_detail)
        sender_row.addLayout(who, 1)

        self.date = hint_label(self.header)
        self.date.setAlignment(Qt.AlignRight | Qt.AlignTop)
        sender_row.addWidget(self.date, 0, Qt.AlignTop)
        head.addLayout(sender_row)

        self.recipients = hint_label(self.header)
        self.recipients.setWordWrap(True)
        head.addWidget(self.recipients)

        self.attach_area = QWidget(self)
        self.attach_area.setObjectName("emlAttach")
        self.attach_grid = QGridLayout(self.attach_area)
        self.attach_grid.setContentsMargins(32, 10, 32, 10)
        self.attach_grid.setHorizontalSpacing(SPACE_S)
        self.attach_grid.setVerticalSpacing(6)
        head.addWidget(self.attach_area)
        self.attach_area.hide()

        self.divider = QFrame(self)
        self.divider.setObjectName("emlDivider")
        self.divider.setFrameShape(QFrame.HLine)
        outer.addWidget(self.header, 0)
        outer.addWidget(self.divider, 0)

        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        self.browser = QTextBrowser(self)
        self.browser.setObjectName("emlBrowser")
        self.browser.setOpenExternalLinks(True)
        self.browser.setFrameShape(QTextBrowser.NoFrame)
        body_row.addWidget(self.browser)
        outer.addLayout(body_row, 1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(32, 4, 32, 8)
        self.info = hint_label(self)
        bottom.addWidget(self.info, 1)
        outer.addLayout(bottom)
        self._apply_style()

    def _apply_style(self) -> None:
        """邮件页的配色全部来自系统调色板，这里没有需要重算的颜色。"""

    def _clear_attachments(self) -> None:
        while self.attach_grid.count():
            item = self.attach_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _fill(self) -> None:
        message = self.message
        if message is None:
            return
        self.subject.setText(message.subject)
        self.avatar.setText(message.avatar_text)
        self.sender.setText(message.sender_name)
        self.sender_detail.setText(message.sender_addr)
        self.date.setText(message.date)
        recips = []
        if message.to:
            recips.append(f"收件人：{message.to}")
        if message.cc:
            recips.append(f"抄送：{message.cc}")
        self.recipients.setText("    ".join(recips))

        self._clear_attachments()
        if message.attachments:
            for index, (name, size) in enumerate(message.attachments):
                chip = QLabel(f"{name}    {_size(size)}", self.attach_area)
                chip.setObjectName("emlChip")
                chip.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
                chip.setTextInteractionFlags(Qt.TextSelectableByMouse)
                self.attach_grid.addWidget(
                    chip, index // 2, index % 2, Qt.AlignLeft | Qt.AlignVCenter
                )
            self.attach_grid.setColumnStretch(2, 1)
            if len(message.attachments) == MAX_ATTACHMENTS:
                note = hint_label(self.attach_area, "附件过多，只列出前 20 个。")
                self.attach_grid.addWidget(note, len(message.attachments) // 2 + 1, 0, 1, 2)
            self.attach_area.show()
        else:
            self.attach_area.hide()

        self.browser.setHtml(html_document(message.body_html))
        self.info.setText(_info(message))

    def open_path(self, path: Path) -> tuple[bool, str]:
        self.path = path
        try:
            self.message = parse_eml(path)
        except Exception as exc:
            return False, str(exc).strip() or "邮件已损坏或格式不受支持"
        self._fill()
        return True, ""

    def save(self) -> tuple[bool, str]:
        return False, "只读预览，不支持保存"

    def is_dirty(self) -> bool:
        return False

    def apply_theme(self) -> None:
        self._apply_style()
        if self.message is not None:
            self._fill()
