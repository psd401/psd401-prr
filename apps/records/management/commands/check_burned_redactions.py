# ABOUTME: Read-only check that every redaction is black in the redacted file on record.
# ABOUTME: Lists each file where one is not, and whether it was already released.
"""Until December 2026 a page both rotated and cropped was burned in the wrong
place, so the text under the box stayed readable. This finds those files. It
changes nothing: an officer re-renders an unreleased file, and a person decides
what a released one calls for.
"""
from collections import Counter
from typing import Any

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.configuration import runtime
from apps.records import pdf_engine
from apps.records.models import RecordItem
from apps.records.storage import load_verified_object


class Command(BaseCommand):
    help = "List redacted PDFs in which a redaction box is not solid black. Read-only."

    def add_arguments(self, parser):
        parser.add_argument("--request", help="Check one request number only.")

    def handle(self, *args, **options):
        items: Any = (
            RecordItem.objects.filter(redacted_content_type="application/pdf")
            .exclude(redacted_storage_key="")
            .select_related("request")
            .prefetch_related("redactions", "installments")
            .order_by("pk")
        )
        if options["request"]:
            items = items.filter(request__number=options["request"])
        dpi = runtime.get("PRR_REDACTION_DPI")
        counts = Counter()
        for item in items.iterator(chunk_size=50):
            boxes = [
                (r.page_number, r.x0, r.y0, r.x1, r.y1)
                for r in item.redactions.all()
                if r.voided_at is None
            ]
            if not boxes:
                continue
            counts["checked"] += 1
            name = f"request {item.request.number}, record {item.pk}"
            try:
                pages = pdf_engine.pages_not_black(self._artifact(item), boxes, dpi=dpi)
            except (ValidationError, OSError) as exc:
                counts["unread"] += 1
                self.stdout.write(f"NOT CHECKED {name}: {type(exc).__name__}")
                continue
            if pages:
                counts["exposed"] += 1
                released = any(i.released_at for i in item.installments.all())
                self.stdout.write(
                    f"{'RELEASED' if released else 'not released'} {name}: "
                    f"page {', '.join(map(str, pages))}"
                )
        self.stdout.write(
            f"{counts['checked']} redacted PDFs, {counts['exposed']} with a box "
            f"that is not black, {counts['unread']} not checked."
        )
        if counts["exposed"] or counts["unread"]:
            raise CommandError("Some redacted files need a person to look at them.")

    @staticmethod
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
