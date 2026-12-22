# ABOUTME: Checks that every redaction is black in the redacted files already on record,
# ABOUTME: and emails the records team about any file where one is not.
"""Until December 2026 a page both rotated and cropped was burned in the wrong
place, so the text under the box stayed readable (``pdf_tool.redact``). This
finds those files without anyone running a command on the server.

The audit log remembers each file checked, so a file is checked once and a run
picks up where the last one stopped. Nothing about a record is changed: an
officer renders an unreleased file again, and a person decides what a released
one calls for.
"""
from __future__ import annotations

import hashlib
import logging
import time
from typing import Any

from django.core.exceptions import ValidationError

from apps.audit.models import AuditLog, audit
from apps.configuration import runtime

from . import notifications, pdf_engine
from .models import RecordItem
from .storage import load_verified_object

logger = logging.getLogger(__name__)

ACTION = "record.redaction_checked"
BUDGET_SECONDS = 120


def _key(item) -> str:
    return f"{item.pk}:{item.redacted_sha256}"


def _artifact(item) -> bytes:
    source = load_verified_object(
        item.redacted_storage_key,
        expected_size=item.redacted_content_length,
        expected_sha256=item.redacted_sha256,
    )
    try:
        return source.read()
    finally:
        source.close()


def _problem(item, boxes, dpi) -> str:
    """What is wrong with this redacted file, in words, or an empty string."""
    try:
        pages = pdf_engine.pages_not_black(_artifact(item), boxes, dpi=dpi)
    except pdf_engine.PdfEngineUnavailable:
        raise
    except ValidationError:
        return "could not be checked"
    return f"check page {', '.join(map(str, pages))}" if pages else ""


def check_burned_redactions(*, budget_seconds: int = BUDGET_SECONDS) -> int:
    """Check redacted PDFs not checked before. Returns how many it checked."""
    checked = set(
        AuditLog.objects.filter(action=ACTION).values_list("target", flat=True)
    )
    items: Any = (
        RecordItem.objects.filter(redacted_content_type="application/pdf")
        .exclude(redacted_storage_key="")
        .select_related("request")
        .prefetch_related("redactions", "installments")
        .order_by("pk")
    )
    dpi = runtime.get("PRR_REDACTION_DPI")
    started = time.monotonic()
    count, findings = 0, []
    for item in items.iterator(chunk_size=50):
        if _key(item) in checked:
            continue
        if time.monotonic() - started >= budget_seconds:
            break
        boxes = [
            (r.page_number, r.x0, r.y0, r.x1, r.y1)
            for r in item.redactions.all()
            if r.voided_at is None
        ]
        try:
            problem = _problem(item, boxes, dpi) if boxes else ""
        except pdf_engine.PdfEngineUnavailable:
            break  # The renderer is down; the next run carries on from here.
        except Exception:
            logger.warning("Redacted file of record %s could not be read", item.pk, exc_info=True)
            continue
        count += 1
        if problem:
            findings.append((item, problem))
        else:
            audit(ACTION, target=_key(item), result="black")
    if findings:
        _report(findings)
    return count


def _report(findings) -> None:
    """Email the records team, and only then record the files as checked."""
    rows = [
        {
            "request": item.request.number,
            "record": item.pk,
            "link": f"{runtime.get('PORTAL_BASE_URL')}/requests/{item.request.number}/records?item={item.pk}",
            "problem": problem,
            "released": any(i.released_at for i in item.installments.all()),
        }
        for item, problem in findings
    ]
    keys = ",".join(_key(item) for item, _problem_text in findings)
    if (
        notifications.notify_inbound_mailbox(
            signal_type="record.redaction_not_black",
            subject="[URGENT] Text may be showing in redacted files",
            template_name="notifications/redaction_not_black.txt",
            context={"rows": rows},
            condition_key=f"redaction:{hashlib.sha256(keys.encode()).hexdigest()}",
            include_supervisor=True,
            immediate=True,
        )
        is False
    ):
        return  # Not sent, so the next run finds and reports them again.
    for (item, problem), row in zip(findings, rows, strict=True):
        audit(ACTION, target=_key(item), result=problem, released=row["released"])
