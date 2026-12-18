# ABOUTME: Streams the append-only audit ledger as canonical JSON Lines.
# ABOUTME: Supplies independently readable legal evidence beside database backups.
import datetime as dt
import json

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.audit.models import AuditLog


def _utc_iso(value):
    return value.astimezone(dt.UTC).isoformat().replace("+00:00", "Z")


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
        for row in rows:
            if cutoff is not None and row["at"] >= cutoff:
                break
            row["at"] = _utc_iso(row["at"])
            payload = json.dumps(
                row,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            self.stdout.write(payload)
