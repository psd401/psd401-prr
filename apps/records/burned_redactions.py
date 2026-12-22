# ABOUTME: Checks that every redaction is black in the redacted files already on record,
# ABOUTME: and emails the records team about any file where one is not.
"""Until December 2026 a page both rotated and cropped was burned in the wrong
place, so the text under the box stayed readable (``pdf_tool.redact``). This
finds those files without anyone running a command on the server.

It covers every matter kind (rule 13): review, redaction, and production are
shared by all of them, and a readable redaction is as wrong in a litigation or
FERPA production as in a public records one. The email goes to staff only and
applies no statute or clock.

The audit log remembers each file checked, so a file is checked once and a run
picks up where the last one stopped. A bad file is remembered only once the
email about it was really sent; until then every run finds it again. A file that
could not be checked, for any reason, is tried in ``MAX_TRIES`` runs, and then the
email gives the reason without claiming its text shows. Nothing about a record is changed: an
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
from .storage import ObjectIntegrityError, load_verified_object

logger = logging.getLogger(__name__)

ACTION = "record.redaction_checked"
FAILED_ACTION = "record.redaction_check_failed"
MAX_TRIES = 3
#: Why a file could not be checked, in the words the email uses.
UNFINISHED = "The check did not finish"
CHANGED = (
    "The stored file does not match the one on record, so it may be damaged or altered"
)
UNREAD = "The stored file is missing or could not be read"
UNANSWERED = "The service that opens PDFs did not answer"
REASONS = frozenset({UNFINISHED, CHANGED, UNREAD, UNANSWERED})
#: Reasons that may be an outage, not this file: they end the run, so an outage
#: spends one file's try and not everyone's, and one bad file never blocks the rest.
OUTAGES = frozenset({UNREAD, UNANSWERED})
SIGNAL = "record.redaction_not_black"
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
        return UNANSWERED
    except ObjectIntegrityError:
        return CHANGED
    except ValidationError:
        return UNFINISHED
    except Exception:
        logger.warning("Redacted file of record %s could not be read", item.pk, exc_info=True)
        return UNREAD
    return f"check page {', '.join(map(str, pages))}" if pages else ""


def check_burned_redactions(*, budget_seconds: int = BUDGET_SECONDS) -> int:
    """Check redacted PDFs not checked before. Returns how many it checked."""
    checked = set(
        AuditLog.objects.filter(action=ACTION).values_list("target", flat=True)
    )
    failures: dict[str, list[str]] = {}
    for target, detail in (
        AuditLog.objects.filter(action=FAILED_ACTION)
        .order_by("at", "pk")
        .values_list("target", "detail")
    ):
        failures.setdefault(target, []).append(detail["reason"])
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
        key = _key(item)
        reasons = failures.get(key, [])
        if len(reasons) >= MAX_TRIES:
            findings.append((item, reasons[-1]))  # Its email has yet to go out.
            continue
        problem = _problem(item, boxes, dpi) if boxes else ""
        if problem in REASONS:
            audit(FAILED_ACTION, target=key, reason=problem)
            if len(reasons) + 1 >= MAX_TRIES:
                findings.append((item, problem))
            if problem in OUTAGES:
                break
            continue
        count += 1
        if problem:
            findings.append((item, problem))
        else:
            audit(ACTION, target=_key(item), result="black" if boxes else "no redactions")
    if findings:
        _report(findings)
    return count


def _report(findings) -> None:
    """Email the records team, and record the files once that email was sent.

    A queued email can still fail, so being queued is not enough. The next run
    then reports the same files again, or records them if it went out since.
    """
    rows = [
        {
            "request": item.request.number,
            "record": item.pk,
            "link": f"{runtime.get('PORTAL_BASE_URL')}/requests/{item.request.number}/records?item={item.pk}",
            "problem": problem,
            "checked": problem not in REASONS,
            "released": any(i.released_at for i in item.installments.all()),
        }
        for item, problem in findings
    ]
    keys = ",".join(_key(item) for item, _problem_text in findings)
    condition = f"redaction:{hashlib.sha256(keys.encode()).hexdigest()}"
    if not notifications.was_sent(SIGNAL, condition):
        notifications.notify_inbound_mailbox(
            signal_type=SIGNAL,
            subject="[URGENT] Redacted files need a person to look at them",
            template_name="notifications/redaction_not_black.txt",
            context={
                "readable": [row for row in rows if row["checked"]],
                "unchecked": [row for row in rows if not row["checked"]],
            },
            condition_key=condition,
            include_supervisor=True,
            immediate=True,
        )
        if not notifications.was_sent(SIGNAL, condition):
            return
    for (item, problem), row in zip(findings, rows, strict=True):
        audit(ACTION, target=_key(item), result=problem, released=row["released"])
