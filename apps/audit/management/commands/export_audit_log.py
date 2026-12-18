# ABOUTME: Streams the append-only audit ledger as canonical JSON Lines.
# ABOUTME: Supplies independently readable legal evidence beside database backups.
import datetime as dt
import json

from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone

from apps.audit.models import AuditLog


def _utc_iso(value):
    return value.astimezone(dt.UTC).isoformat().replace("+00:00", "Z")


#: Slack between a row's Python-side ``at`` stamp and its sequence id.
OPEN_TRANSACTION_MARGIN = dt.timedelta(seconds=60)


def oldest_open_write_start():
    """When the oldest still-open write transaction began, or ``None``.

    A row inserted by an open transaction is invisible here but already holds
    its id, and its ``at`` is no earlier than that transaction's start. So
    nothing stamped before this moment can still be in flight. PostgreSQL
    only; the test database has no concurrent writers.
    """
    if connection.vendor != "postgresql":
        return None
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT min(xact_start) FROM pg_stat_activity "
            "WHERE backend_xid IS NOT NULL AND pid <> pg_backend_pid()"
        )
        row = cursor.fetchone()
    return row[0] if row else None


class Command(BaseCommand):
    help = "Export the complete append-only audit ledger as canonical JSON Lines."

    def add_arguments(self, parser):
        parser.add_argument(
            "--after-id",
            type=int,
            default=0,
            help="Only rows with a larger id (the 15-minute off-host stream).",
        )
        parser.add_argument(
            "--settle-seconds",
            type=int,
            default=0,
            help=(
                "Stop at the first row newer than this. Ids are taken at insert "
                "but rows appear at commit, so a fresh row may still have a "
                "lower-id neighbour in flight; stopping there keeps the "
                "stream's cursor from stepping over it."
            ),
        )

    def handle(self, *args, **options):
        rows = (
            AuditLog.objects.filter(pk__gt=options["after_id"])
            .order_by("pk")
            .values(
                "id",
                "at",
                "actor_id",
                "action",
                "target",
                "detail",
                "ip_address",
            )
            .iterator(chunk_size=2_000)
        )
        cutoff = None
        if options["settle_seconds"] > 0:
            cutoff = timezone.now() - dt.timedelta(seconds=options["settle_seconds"])
            # A transaction can stay open longer than any fixed window; never
            # ship a row stamped after the oldest one still open began.
            open_since = oldest_open_write_start()
            if open_since is not None:
                cutoff = min(cutoff, open_since - OPEN_TRANSACTION_MARGIN)
        held_since = None
        for row in rows:
            if cutoff is not None and row["at"] >= cutoff:
                held_since = row["at"]
                break
            row["at"] = _utc_iso(row["at"])
            payload = json.dumps(
                row,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            self.stdout.write(payload)
        if options["settle_seconds"] > 0:
            # How long the oldest row still held back has waited; the ship job
            # publishes it so a stream stuck behind an open transaction alarms.
            lag = 0
            if held_since is not None:
                lag = max(0, int((timezone.now() - held_since).total_seconds()))
            self.stderr.write(f"audit-stream-lag-seconds={lag}")
