# ABOUTME: The weekday morning summary for the records team: one branded email
# ABOUTME: listing what is due, late, stalled, or waiting, instead of one per case.
"""Morning summary.

The routine watchdogs (statutory response due, estimated completion dates,
stalled cases, email waiting to be filed) used to send one email per case per
run. With ``PRR_STAFF_DAILY_DIGEST_ENABLED`` on they send nothing
themselves (``notifications.DIGEST_SIGNALS``) and this job sends one summary
each weekday morning, read fresh from the database, so nothing is lost when a
watchdog's own alert is held back.

The summary is internal staff mail only. It never reaches a requester and has
no effect on any case.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field

from django.utils import timezone

from apps.configuration import runtime

from . import notifications
from .deadlines import business_days_between
from .models import (
    AdvisoryRun,
    CollectionSuggestion,
    CollectionTask,
    PublicRecordsRequest,
    RecordUploadInvite,
    awaiting_initial_response,
)
from .services import CLOSED_STATUSES


@dataclass
class Row:
    number: str
    title: str
    detail: str


@dataclass
class Section:
    heading: str
    explanation: str
    rows: list[Row] = field(default_factory=list)
    urgent: bool = False


def _titles(requests: Sequence[PublicRecordsRequest]) -> dict:
    titles = {}
    runs = AdvisoryRun.objects.filter(
        request__in=requests,
        kind=AdvisoryRun.Kind.CASE_TITLE,
        state=AdvisoryRun.State.COMPLETE,
        record_item__isnull=True,
    ).order_by("request_id", "-created_at")
    for request_id, proposal in runs.values_list("request_id", "proposal"):
        titles.setdefault(request_id, str((proposal or {}).get("title") or ""))
    return titles


def _title(request, titles) -> str:
    title = titles.get(request.pk) or " ".join(request.description.split())
    return title[:90] + ("…" if len(title) > 90 else "")


def _open_requests():
    return PublicRecordsRequest.objects.public_records().exclude(status__in=CLOSED_STATUSES).filter(
        merged_into__isnull=True
    )


def build_sections(*, today=None) -> list[Section]:
    from .tasks import _stall_activity_queryset

    today = today or timezone.localdate()
    response = Section(
        "Initial responses due",
        "RCW 42.56.520 five-business-day responses not yet sent.",
        urgent=True,
    )
    awaiting = list(
        awaiting_initial_response(_open_requests())
        .filter(statutory_response_due__isnull=False)
        .order_by("statutory_response_due")
    )
    estimates = Section(
        "Estimated completion dates",
        "Produce the records or send a revised estimate before the date passes.",
    )
    estimate_rows = list(
        _open_requests().filter(estimated_completion__isnull=False).order_by("estimated_completion")
    )
    threshold = timezone.now() - dt.timedelta(days=runtime.get("STALL_THRESHOLD_DAYS"))
    stalled_requests = []
    for prr in _stall_activity_queryset():
        last = max(
            filter(None, [prr.latest_event_at, prr.latest_collection_activity_at, prr.received_at])
        )
        if last < threshold:
            stalled_requests.append((prr, last))
    titles = _titles(
        [*awaiting, *estimate_rows, *(prr for prr, _ in stalled_requests)]
    )

    for prr in awaiting:
        due = prr.statutory_response_due
        if today > due:
            detail = f"OVERDUE since {due:%a %b} {due.day}"
        else:
            days = business_days_between(today, due)
            if days > 2:
                continue
            detail = "Due TODAY" if days == 0 else f"Due {due:%a %b} {due.day} ({days} business day{'s' if days != 1 else ''})"
        response.rows.append(Row(prr.number, _title(prr, titles), detail))

    for prr in estimate_rows:
        when = prr.estimated_completion
        if today > when:
            detail = f"Estimate passed {when:%a %b} {when.day}"
        elif business_days_between(today, when) <= 3:
            detail = f"Estimate {when:%a %b} {when.day}"
        else:
            continue
        estimates.rows.append(Row(prr.number, _title(prr, titles), detail))

    stalled = Section(
        "Stalled cases",
        f"No substantive activity in {runtime.get('STALL_THRESHOLD_DAYS')} days.",
    )
    for prr, last in sorted(stalled_requests, key=lambda pair: pair[1]):
        stalled.rows.append(
            Row(prr.number, _title(prr, titles), f"Last activity {timezone.localdate(last):%b} {timezone.localdate(last).day}")
        )

    collection = Section(
        "Collection",
        "Searches and upload requests that are past due, and systems waiting for your approval.",
    )
    for task in (
        CollectionTask.objects.filter(
            kind=CollectionTask.Kind.MANUAL,
            due_date__lt=today,
            request__in=_open_requests(),
        )
        .exclude(state__in=[CollectionTask.State.COMPLETE, CollectionTask.State.FAILED])
        .select_related("request", "system", "assigned_to")
        .order_by("due_date")
    ):
        who = task.assigned_to.get_full_name() if task.assigned_to else "unassigned"
        collection.rows.append(
            Row(task.request.number, task.system.name if task.system else "Records search",
                f"Search due {task.due_date:%b} {task.due_date.day} · {who}")
        )
    for invite in (
        RecordUploadInvite.objects.filter(
            state=RecordUploadInvite.State.OPEN, due_date__lt=today, request__in=_open_requests()
        )
        .select_related("request")
        .order_by("due_date")
    ):
        collection.rows.append(
            Row(invite.request.number, f"Upload from {invite.name or invite.email}",
                f"Asked {invite.created_at:%b} {invite.created_at.day}, due {invite.due_date:%b} {invite.due_date.day}")
        )
    waiting = (
        CollectionSuggestion.objects.filter(
            state=CollectionSuggestion.State.SUGGESTED, request__in=_open_requests()
        )
        .values_list("request__number", flat=True)
        .distinct()
    )
    for number in sorted(waiting):
        collection.rows.append(Row(number, "Suggested collection tasks", "Approve or dismiss"))

    email = Section("Email waiting to be filed", "Messages in the Email page that are not on a case yet.")
    waiting_email = _waiting_email_count()
    if waiting_email:
        email.rows.append(Row("", f"{waiting_email} message{'s' if waiting_email != 1 else ''}", "Open Email to file them"))

    return [s for s in (response, estimates, collection, stalled, email) if s.rows]


def _waiting_email_count() -> int:
    from apps.work_queue.models import WorkItem
    from apps.work_queue.triage_alerts import TRIAGE_KINDS

    return WorkItem.objects.filter(
        source_type=WorkItem.SourceType.INBOUND_RECEIPT,
        work_kind__in=TRIAGE_KINDS,
        disposition=WorkItem.Disposition.NEEDS_ATTENTION,
    ).count()


def render_text(sections: list[Section], *, base_url: str) -> str:
    lines = ["Good morning. Here is what needs the records team today.", ""]
    for section in sections:
        lines.append(f"{section.heading.upper()} ({len(section.rows)})")
        for row in section.rows:
            prefix = f"{row.number}  " if row.number else ""
            lines.append(f"- {prefix}{row.title} — {row.detail}")
        lines.append("")
    lines.append(f"Open Requests: {base_url}/requests")
    return "\n".join(lines)


def render_html(sections: list[Section], *, base_url: str, today) -> str:
    from apps.correspondence.branded_email import (
        BUTTON,
        MUTED,
        NAVY,
        RULE,
        button,
        esc,
        shell,
    )

    day = esc(f"{today:%A, %B} {today.day}")
    parts = [f'<p style="margin:0 0 20px;">Good morning. Here is what needs the records team on {day}.</p>']
    for section in sections:
        accent = "#B3261E" if section.urgent else NAVY
        parts.append(
            f'<h2 style="margin:24px 0 4px;font-size:16px;color:{accent};">{esc(section.heading)} '
            f'<span style="color:{MUTED};font-weight:400;">({len(section.rows)})</span></h2>'
            f'<p style="margin:0 0 8px;font-size:13px;color:{MUTED};">{esc(section.explanation)}</p>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="border-collapse:collapse;border-top:1px solid {RULE};">'
        )
        for row in section.rows:
            link = (
                f'<a href="{esc(base_url)}/requests/{esc(row.number)}" style="color:{BUTTON};'
                f'font-weight:600;text-decoration:none;white-space:nowrap;">{esc(row.number)}</a>'
                if row.number
                else ""
            )
            parts.append(
                f'<tr><td style="padding:8px 10px 8px 0;border-bottom:1px solid {RULE};vertical-align:top;font-size:13px;width:120px;">{link}</td>'
                f'<td style="padding:8px 10px 8px 0;border-bottom:1px solid {RULE};vertical-align:top;font-size:14px;color:{NAVY};">{esc(row.title)}</td>'
                f'<td style="padding:8px 0;border-bottom:1px solid {RULE};vertical-align:top;font-size:13px;color:{accent if section.urgent else MUTED};text-align:right;">{esc(row.detail)}</td></tr>'
            )
        parts.append("</table>")
    parts.append(button("Open Requests", f"{base_url}/requests"))
    return shell(title="Records morning summary", body_html="".join(parts), eyebrow="Public Records · Morning summary")


def send_daily_digest(*, today=None):
    """Send the summary to the records team. Returns the delivery result or a reason."""
    if not runtime.get("PRR_STAFF_DAILY_DIGEST_ENABLED"):
        return "disabled"
    today = today or timezone.localdate()
    sections = build_sections(today=today)
    if not sections:
        return "nothing"
    base_url = str(runtime.get("PORTAL_BASE_URL") or "").rstrip("/")
    total = sum(len(s.rows) for s in sections)
    urgent = sum(len(s.rows) for s in sections if s.urgent)
    subject = f"Records morning summary — {total} item{'s' if total != 1 else ''}" + (
        f", {urgent} response{'s' if urgent != 1 else ''} due" if urgent else ""
    )
    return notifications.enqueue_staff_notification(
        signal_type="staff.daily_digest",
        request=None,
        recipients=notifications._records_team_recipients(include_supervisor=True),
        subject=subject,
        template_name="notifications/daily_digest.txt",
        context={"digest_text": render_text(sections, base_url=base_url)},
        condition_key=today.isoformat(),
        html_body=render_html(sections, base_url=base_url, today=today),
        eyebrow="Public Records · Morning summary",
    )
