"""Read an Outlook ``.msg`` email's headline fields and body as text.

A ``.msg`` file is a Microsoft compound file holding MAPI properties as named
streams ([MS-OXMSG]). This reads what a person needs to understand the email:
subject, sender, recipients, sent time, body, and each attachment's name and
size.
It uses ``olefile`` (BSD) only; the common ``.msg`` libraries are GPL-3.0,
which the district's dependency review refuses in this public repo.

The input is untrusted. Every read is bounded, any parsing failure raises
``OutlookMessageUnreadable``, and nothing is executed or followed. A body
stored only as compressed rich text is reported, not decoded. Attachments
inside the email are listed, not opened.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import struct
from dataclasses import dataclass
from html.parser import HTMLParser

import olefile

#: The largest property stream read; a longer one is cut here.
_MAX_PROPERTY_BYTES = 2 * 1024 * 1024

_SUBJECT = 0x0037
_SUBMIT_TIME = 0x0039
_DELIVERY_TIME = 0x0E06
_SENDER_NAME = 0x0C1A
_SENDER_EMAIL = 0x0C1F
_SENDER_SMTP = 0x5D01
_DISPLAY_TO = 0x0E04
_DISPLAY_CC = 0x0E03
_ATTACH_LONG_FILENAME = 0x3707
_ATTACH_FILENAME = 0x3704
_DISPLAY_NAME = 0x3001
_ATTACH_DATA_BINARY = "__substg1.0_37010102"
_BODY = 0x1000
_RTF_COMPRESSED = 0x1009
_HTML = 0x1013
_PT_SYSTIME = 0x0040
_PROPERTIES = "__properties_version1.0"
_TOP_LEVEL_PROPERTIES_HEADER = 32
_ATTACHMENT_PREFIX = "__attach_version1.0_"
_FILETIME_EPOCH = dt.datetime(1601, 1, 1, tzinfo=dt.UTC)


class OutlookMessageUnreadable(ValueError):
    """The bytes are not an Outlook email this reader can read."""


@dataclass(frozen=True)
class OutlookMessage:
    subject: str
    sender: str
    to: str
    cc: str
    sent: dt.datetime | None
    body: str
    #: Each attachment's name ("unnamed" when it has none) and byte size
    #: (None when it carries no binary data, such as an attached email).
    attachments: tuple[tuple[str, int | None], ...]
    body_is_rich_text_only: bool
    #: The body stream was longer than the read cap, so ``body`` is its start.
    body_truncated: bool = False

    @property
    def attachment_count(self) -> int:
        return len(self.attachments)


def read_outlook_message(data: bytes) -> OutlookMessage:
    if not olefile.isOleFile(data=data):
        raise OutlookMessageUnreadable("Not a compound file.")
    try:
        with olefile.OleFileIO(io.BytesIO(data)) as ole:
            return _read(ole)
    except OutlookMessageUnreadable:
        raise
    except Exception as exc:  # olefile raises many types on damaged input
        raise OutlookMessageUnreadable("The compound file could not be read.") from exc


def _read(ole) -> OutlookMessage:
    top_level = [path for path in ole.listdir(streams=True, storages=True) if len(path) == 1]
    names = {path[0] for path in top_level}
    if _PROPERTIES not in names and not any(name.startswith("__substg1.0_") for name in names):
        raise OutlookMessageUnreadable("The compound file is not an Outlook email.")
    name = _string(ole, _SENDER_NAME)
    address = _string(ole, _SENDER_SMTP) or _string(ole, _SENDER_EMAIL)
    if name and address and address.lower() not in name.lower():
        sender = f"{name} <{address}>"
    else:
        sender = name or address
    body = _string(ole, _BODY)
    body_truncated = _over_cap(ole, _BODY)
    if not body:
        body = _html_text(_string(ole, _HTML))
        body_truncated = _over_cap(ole, _HTML)
    times = _times(ole) if _PROPERTIES in names else {}
    attachment_storages = sorted(
        path[0] for path in top_level
        if path[0].startswith(_ATTACHMENT_PREFIX)
        and ole.get_type(path[0]) == olefile.STGTY_STORAGE
    )
    return OutlookMessage(
        subject=_string(ole, _SUBJECT),
        sender=sender,
        to=_string(ole, _DISPLAY_TO),
        cc=_string(ole, _DISPLAY_CC),
        sent=times.get(_SUBMIT_TIME) or times.get(_DELIVERY_TIME),
        body=body,
        attachments=tuple(_attachment(ole, storage) for storage in attachment_storages),
        body_truncated=body_truncated,
        body_is_rich_text_only=not body and ole.exists(f"__substg1.0_{_RTF_COMPRESSED:04X}0102"),
    )


def _attachment(ole, storage: str) -> tuple[str, int | None]:
    name = (
        _string(ole, _ATTACH_LONG_FILENAME, storage)
        or _string(ole, _ATTACH_FILENAME, storage)
        or _string(ole, _DISPLAY_NAME, storage)
        or "unnamed"
    )
    data = f"{storage}/{_ATTACH_DATA_BINARY}"
    return name, ole.get_size(data) if ole.exists(data) else None


def _over_cap(ole, prop_id: int) -> bool:
    return any(
        ole.exists(name) and ole.get_size(name) > _MAX_PROPERTY_BYTES
        for name in (f"__substg1.0_{prop_id:04X}{t}" for t in ("001F", "001E", "0102"))
    )


def _string(ole, prop_id: int, storage: str = "") -> str:
    prefix = f"{storage}/" if storage else ""
    for prop_type, decode in (
        ("001F", lambda raw: raw.decode("utf-16-le", errors="replace")),
        ("001E", _decode_bytes),
        ("0102", _decode_bytes),
    ):
        name = f"{prefix}__substg1.0_{prop_id:04X}{prop_type}"
        if ole.exists(name):
            with ole.openstream(name) as stream:
                raw = stream.read(_MAX_PROPERTY_BYTES)
            return decode(raw).replace("\x00", "").strip()
    return ""


def _decode_bytes(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _times(ole) -> dict[int, dt.datetime]:
    with ole.openstream(_PROPERTIES) as stream:
        raw = stream.read(_MAX_PROPERTY_BYTES)
    found: dict[int, dt.datetime] = {}
    for offset in range(_TOP_LEVEL_PROPERTIES_HEADER, len(raw) - 15, 16):
        tag, _flags, value = struct.unpack_from("<IIQ", raw, offset)
        if tag & 0xFFFF != _PT_SYSTIME or not value:
            continue
        try:
            found[tag >> 16] = _FILETIME_EPOCH + dt.timedelta(microseconds=value // 10)
        except OverflowError:
            continue
    return found


class _TextFromHtml(HTMLParser):
    _SKIP = {"script", "style", "head", "title"}
    _BREAK = {"br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self.skipping += 1
        elif tag in self._BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._SKIP:
            self.skipping = max(0, self.skipping - 1)
        elif tag in self._BREAK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def _html_text(html: str) -> str:
    if not html:
        return ""
    parser = _TextFromHtml()
    parser.feed(html)
    parser.close()
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in "".join(parser.parts).split("\n")]
    return "\n".join(line for line in lines if line)
