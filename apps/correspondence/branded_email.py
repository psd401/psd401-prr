# ABOUTME: Peninsula School District branded HTML for every email the system sends,
# ABOUTME: built from the plain-text body, which stays the message of record.
"""Branded HTML email.

Every message keeps its plain-text body exactly as written and approved:
that text is the record of what the district said. This module adds an HTML
alternative beside it in the district's look, the same shell the district's
other workflow emails use: a 600-pixel card on a warm
background, the district logo over a sage rule, a heading, the message, and
a footer. Mail clients that show HTML show this; the rest show the text.

The HTML is derived from the text, never the other way round, so it can
never say something the text does not: every character of the text is
escaped, paragraphs and lines are kept, web addresses become links, and an
"Open ...: <address>" line becomes a button. Inline styles only, because
mail clients strip ``<style>`` blocks.
"""
from __future__ import annotations

import html
import re

from apps.configuration import runtime

# District palette (psd-brand-guidelines).
NAVY = "#25424C"
SAGE = "#6CA18A"
BUTTON = "#2E7D5B"
PAGE = "#f8f7f4"
RULE = "#e8e3d8"
MUTED = "#8a8f8d"

LOGO_PATH = "/static/app/brand/psd_logo-white-horizontal.png"
_URL = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)\]]")
#: A line such as "Open the staff workspace: https://..." becomes a button.
_ACTION_LINE = re.compile(r"^(?P<label>[A-Z][^:\n]{2,60}):\s*(?P<url>https?://\S+)\s*$")


def _base_url() -> str:
    return str(runtime.get("PORTAL_BASE_URL") or "").rstrip("/")


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def button(label: str, url: str) -> str:
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:12px 0 8px;">'
        f'<tr><td style="background-color:{BUTTON};border-radius:6px;">'
        f'<a href="{esc(url)}" style="display:inline-block;padding:12px 26px;color:#ffffff;'
        f'text-decoration:none;font-weight:600;font-size:15px;">{esc(label)}</a>'
        "</td></tr></table>"
    )


def _linkify(escaped_line: str) -> str:
    def link(match):
        url = match.group(0)
        return f'<a href="{url}" style="color:{BUTTON};">{url}</a>'

    return _URL.sub(link, escaped_line)


def text_to_html(text: str) -> str:
    """The plain-text body as HTML paragraphs, escaped, with links and buttons."""
    blocks = re.split(r"\n\s*\n", str(text or "").strip())
    parts = []
    for block in blocks:
        lines = block.split("\n")
        if len(lines) == 1:
            action = _ACTION_LINE.match(lines[0].strip())
            if action:
                parts.append(button(action.group("label"), action.group("url")))
                continue
        rendered = "<br>".join(_linkify(esc(line)) for line in lines)
        parts.append(f'<p style="margin:0 0 16px;">{rendered}</p>')
    return "".join(parts)


def shell(*, title: str, body_html: str, eyebrow: str = "Public Records", footer_note: str = "") -> str:
    """The district email card around ``body_html`` (already safe HTML)."""
    base = _base_url()
    logo = (
        f'<img src="{esc(base + LOGO_PATH)}" alt="Peninsula School District" width="220" '
        'style="display:block;max-width:220px;height:auto;border:0;">'
        if base
        else '<div style="color:#ffffff;font-size:18px;font-weight:700;">Peninsula School District</div>'
    )
    note = (
        f'<p style="margin:24px 0 0;font-size:13px;color:{MUTED};">{esc(footer_note)}</p>'
        if footer_note
        else ""
    )
    return "".join(
        [
            "<!DOCTYPE html><html><head><meta charset=\"utf-8\">",
            '<meta name="viewport" content="width=device-width,initial-scale=1"></head>',
            f'<body style="margin:0;padding:0;background-color:{PAGE};',
            'font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif;">',
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:{PAGE};padding:24px 0;">',
            '<tr><td align="center">',
            '<table role="presentation" width="600" cellpadding="0" cellspacing="0" ',
            f'style="max-width:600px;width:100%;background-color:#ffffff;border-radius:8px;overflow:hidden;border:1px solid {RULE};">',
            f'<tr><td style="padding:22px 32px 18px;background-color:{NAVY};border-bottom:4px solid {SAGE};">',
            logo,
            f'<div style="font-size:11px;color:#cfe3da;letter-spacing:1px;margin-top:10px;text-transform:uppercase;font-weight:600;">{esc(eyebrow)}</div>',
            "</td></tr>",
            f'<tr><td style="padding:28px 32px;color:{NAVY};font-size:15px;line-height:1.6;">',
            f'<h1 style="margin:0 0 18px;color:{NAVY};font-size:20px;line-height:1.3;font-weight:700;">{esc(title)}</h1>',
            body_html,
            note,
            "</td></tr>",
            f'<tr><td style="padding:16px 32px;background-color:{PAGE};border-top:1px solid {RULE};',
            'text-align:center;font-size:12px;color:#888888;">',
            "Peninsula School District No. 401 &middot; Public Records &middot; ",
            f'<a href="https://psd401.net" style="color:{SAGE};text-decoration:none;">psd401.net</a>',
            "</td></tr></table></td></tr></table></body></html>",
        ]
    )


def branded_html_from_text(*, subject: str, text: str, eyebrow: str = "Public Records") -> str:
    """The HTML alternative for a plain-text message."""
    title = re.sub(r"^\[[^\]]{1,40}\]\s*", "", str(subject or "")).strip() or "Peninsula School District"
    return shell(title=title, body_html=text_to_html(text), eyebrow=eyebrow)


def add_branded_alternative(message, *, subject: str, text: str, eyebrow: str = "Public Records", html_body: str = "") -> None:
    """Add the HTML alternative to an ``EmailMessage`` whose text is already set."""
    message.add_alternative(
        html_body or branded_html_from_text(subject=subject, text=text, eyebrow=eyebrow),
        subtype="html",
    )
