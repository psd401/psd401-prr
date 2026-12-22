# ABOUTME: Tells the records team when one account opens an unusual number of
# ABOUTME: record files in an hour, from the audit log every opening is written to.
"""The volume half of the stolen-credential alarm (security audit M3).

The per-credential ceiling (``apps.api.throttles``) stops a burst. A patient
copy stays under it, one file at a time. Every way of reading a record's
content writes an audit row naming the account, so this counts those rows and
needs no hook in any download path. It never blocks anyone: a deadline may be
why a person is reading so much.
"""
from __future__ import annotations

import datetime as dt
import logging

from django.contrib.auth import get_user_model
from django.db.models import Count
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.configuration import runtime

from . import notifications

logger = logging.getLogger(__name__)

WINDOW = dt.timedelta(hours=1)
#: Every audit action that means "this account was shown a file's content".
#: ``installment.downloaded`` is not here: requesters have no account.
OPENING_ACTIONS = frozenset(
    {
        "record.preview.opened",
        "record.preview.page_rendered",
        "record.text_viewed",
        "record.media_streamed",
        "intake_attachment.downloaded",
        "correspondence_attachment.downloaded",
    }
)


def warn_of_heavy_openers(*, now=None) -> int:
    """Alert once per account, per day, per multiple of the threshold."""
    now = now or timezone.now()
    threshold = int(runtime.get("PRR_FILE_OPENING_ALERT_PER_HOUR"))
    # Each kind of file has its own ids, so count (kind, file) pairs.
    per_action = (
        AuditLog.objects.filter(
            at__gt=now - WINDOW,
            at__lte=now,
            action__in=OPENING_ACTIONS,
            actor__isnull=False,
        )
        .order_by()
        .values_list("actor_id", "action", "target")
        .annotate(rows=Count("pk"))
    )
    opened: dict[int, set[tuple[str, str]]] = {}
    for actor_id, action, target, _rows in per_action.iterator():
        opened.setdefault(actor_id, set()).add((action.split(".", 1)[0], target))
    heavy = {pk: len(files) for pk, files in opened.items() if len(files) > threshold}
    if not heavy:
        return 0
    sent = 0
    today = timezone.localdate(now)
    for user in get_user_model().objects.filter(pk__in=heavy):
        count = heavy[user.pk]
        logger.warning("Unusual file openings: account %s opened %s files", user.pk, count)
        if notifications.notify_inbound_mailbox(
            signal_type="api.unusual_file_openings",
            subject="[URGENT] One account opened an unusual number of records",
            template_name="notifications/unusual_file_openings.txt",
            context={
                "username": user.get_username(),
                "count": count,
                "threshold": threshold,
            },
            condition_key=f"file-openings:{user.pk}:{today}:{count // (threshold + 1)}",
            include_supervisor=True,
            immediate=True,
        ):
            sent += 1
    return sent
