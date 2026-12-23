"""邮件纯解析：主题、收发人、正文 HTML、附件清单，不依赖 Qt。"""

from __future__ import annotations

import email
import email.policy
import email.utils
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

MAX_ATTACHMENTS = 20


@dataclass
class Message:
    subject: str = "（无主题）"
    sender_name: str = ""
    sender_addr: str = ""
    to: str = ""
    cc: str = ""
    date: str = ""
    body_html: str = ""
    attachments: list[tuple[str, int]] = field(default_factory=list)

    @property
    def avatar_text(self) -> str:
        source = self.sender_name or self.sender_addr or "?"
        return source.strip()[:1].upper()


def parse_eml(path: Path) -> Message:
    raw = path.read_bytes()
    try:
        msg = email.message_from_bytes(raw, policy=email.policy.default)
    except Exception as exc:
        raise ValueError(f"邮件格式无法解析：{exc}") from exc

    sender_name, sender_addr = email.utils.parseaddr(str(msg.get("From", "")))
    message = Message(
        subject=str(msg.get("Subject", "") or "（无主题）"),
        sender_name=sender_name.strip() or sender_addr.strip() or "未知发件人",
        sender_addr=sender_addr.strip(),
        to=str(msg.get("To", "")),
        cc=str(msg.get("Cc", "")),
        date=_display_date(str(msg.get("Date", ""))),
    )
    plain = ""
    for part in msg.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        disposition = part.get_content_disposition()
        if filename or disposition == "attachment":
            try:
                size = len(part.get_payload(decode=True) or b"")
            except Exception:
                size = 0
            if len(message.attachments) < MAX_ATTACHMENTS:
                message.attachments.append((str(filename or "未命名附件"), size))
            continue
        ctype = part.get_content_type()
        if ctype not in ("text/html", "text/plain"):
            continue
        try:
            content = part.get_content()
        except Exception:
            continue
        if not isinstance(content, str):
            continue
        if ctype == "text/html" and not message.body_html:
            message.body_html = content
        elif ctype == "text/plain" and not plain:
            plain = content
    if not message.body_html:
        message.body_html = f"<div style='white-space:pre-wrap'>{escape(plain)}</div>"
    return message


def _display_date(raw: str) -> str:
    if not raw:
        return ""
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return raw


def render_eml(path: Path) -> tuple[str, str]:
    """保留旧的 HTML 渲染入口（供外部/测试调用）。"""
    message = parse_eml(path)
    rows = "".join(
        f"<tr><th style='width:5em'>{label}</th><td>{escape(value)}</td></tr>"
        for label, value in (
            ("发件人", message.sender_name),
            ("收件人", message.to),
            ("抄送", message.cc),
            ("日期", message.date),
        )
        if value
    )
    headers = f"<table>{rows}</table>" if rows else ""
    attach_html = ""
    if message.attachments:
        items = "".join(
            f"<li>{escape(name)} <span class='note'>{_size(size)}</span></li>"
            for name, size in message.attachments
        )
        attach_html = f"<h3>附件</h3><ul>{items}</ul>"
    html = f"<h2>{escape(message.subject)}</h2>{headers}{message.body_html}{attach_html}"
    return html, _info(message)


def _info(message: Message) -> str:
    return f"邮件 · {len(message.attachments)} 个附件" if message.attachments else "邮件 · 无附件"


def _size(num: int) -> str:
    if num < 1024:
        return f"{num} B"
    if num < 1024 * 1024:
        return f"{num / 1024:.1f} KB"
    return f"{num / 1024 / 1024:.1f} MB"
