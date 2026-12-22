"""Records that are not PDFs become readable without replacing the record."""

import hashlib
import io
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.records.derivatives import DerivativeError, build_derivative
from apps.records.models import PublicRecordsRequest, RecordItem, Requester
from apps.records.preview import is_previewable


class _Body(io.BytesIO):
    def iter_chunks(self, chunk_size):
        while chunk := self.read(chunk_size):
            yield chunk


class _ObjectClient:
    def __init__(self):
        self.objects = {}

    def put_object(self, **kwargs):
        source = kwargs["Body"]
        position = source.tell()
        payload = source.read()
        source.seek(position)
        if kwargs["Key"] in self.objects:
            raise AssertionError(f"immutable object {kwargs['Key']} overwritten")
        self.objects[kwargs["Key"]] = payload

    def get_object(self, *, Bucket, Key):
        return {"Body": _Body(self.objects[Key])}


def _png_bytes():
    import pymupdf as fitz

    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 30))
    pixmap.set_rect(pixmap.irect, (200, 40, 40))
    return pixmap.tobytes("png")


class DerivativeTests(TestCase):
    def setUp(self):
        self.client_stub = _ObjectClient()
        requester = Requester.objects.create(name="R", email="r@example.org")
        self.request = PublicRecordsRequest.objects.create(
            requester=requester, description="d", received_at=timezone.now()
        )

    def _item(self, payload, filename, content_type):
        digest = hashlib.sha256(payload).hexdigest()
        key = f"records/{self.request.id}/{filename}"
        self.client_stub.objects[key] = payload
        return RecordItem.objects.create(
            request=self.request,
            source_system="nextrequest_legacy",
            original_filename=filename,
            storage_key=key,
            sha256=digest,
            content_length=len(payload),
            content_type=content_type,
        )

    def _build(self, item):
        return build_derivative(item.pk, _client=self.client_stub)

    def test_image_becomes_a_readable_pdf(self):
        item = self._item(_png_bytes(), "photo.png", "image/png")
        self.assertFalse(is_previewable(item))

        built = self._build(item)

        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.READY)
        self.assertTrue(built.derivative_storage_key.startswith("derivatives/"))
        self.assertTrue(is_previewable(built))
        stored = self.client_stub.objects[built.derivative_storage_key]
        self.assertTrue(stored.startswith(b"%PDF"))
        self.assertEqual(
            hashlib.sha256(stored).hexdigest(), built.derivative_sha256
        )

    def test_the_original_record_is_never_replaced(self):
        payload = _png_bytes()
        item = self._item(payload, "photo.png", "image/png")
        built = self._build(item)
        # The original key, digest, and length are the chain of custody.
        self.assertEqual(built.storage_key, item.storage_key)
        self.assertEqual(built.sha256, hashlib.sha256(payload).hexdigest())
        self.assertEqual(built.content_length, len(payload))
        self.assertEqual(self.client_stub.objects[built.storage_key], payload)
        self.assertNotEqual(built.derivative_storage_key, built.storage_key)

    def test_plain_text_becomes_a_readable_pdf(self):
        item = self._item(b"line one\nline two\n", "notes.txt", "text/plain")
        built = self._build(item)
        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.READY)
        self.assertTrue(
            self.client_stub.objects[built.derivative_storage_key].startswith(b"%PDF")
        )

    def test_html_is_rendered_as_text_not_markup(self):
        item = self._item(
            b"<html><body><p>Board minutes</p></body></html>",
            "page.html",
            "text/html",
        )
        built = self._build(item)
        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.READY)

    def test_a_pdf_record_needs_no_derivative(self):
        item = self._item(b"%PDF-1.4 x", "already.pdf", "application/pdf")
        built = self._build(item)
        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.NONE)
        self.assertEqual(built.derivative_storage_key, "")
        self.assertTrue(is_previewable(built))

    def test_video_is_unsupported_rather_than_rendered(self):
        item = self._item(b"\x00\x00\x00 ftypmp42", "bus.mp4", "video/mp4")
        built = self._build(item)
        self.assertEqual(
            built.derivative_state, RecordItem.DerivativeState.UNSUPPORTED
        )
        self.assertIn("player", built.derivative_detail)
        self.assertFalse(is_previewable(built))

    def test_dead_format_is_unsupported_with_a_reason(self):
        item = self._item(b"CWS\x08", "portable.swf", "application/octet-stream")
        built = self._build(item)
        self.assertEqual(
            built.derivative_state, RecordItem.DerivativeState.UNSUPPORTED
        )
        self.assertIn("No available renderer", built.derivative_detail)

    def test_an_outlook_msg_is_rendered_with_headers_body_and_attachments(self):
        import datetime as dt

        import pymupdf as fitz

        from .outlook_msg_fixture import (
            binary_stream,
            build_msg,
            properties_stream,
            string_stream,
        )

        payload = build_msg(
            dict([
                string_stream(0x0037, "Gym floor damage"),
                string_stream(0x0C1A, "Pat Example"),
                string_stream(0x5D01, "pat@example.org"),
                string_stream(0x0E04, "Alex Staff"),
                string_stream(0x0E03, "Records Office"),
                string_stream(0x1000, "The leak started in March."),
                properties_stream({0x0039: dt.datetime(2026, 3, 2, 17, 30, tzinfo=dt.UTC)}),
            ]),
            {"__attach_version1.0_#00000000": dict([
                string_stream(0x3707, "Leak photos.pdf"),
                binary_stream(0x3701, b"x" * 1234),
            ])},
        )
        item = self._item(payload, "mail.msg", "application/octet-stream")

        built = self._build(item)

        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.READY)
        rendered = self.client_stub.objects[built.derivative_storage_key]
        with fitz.open(stream=rendered, filetype="pdf") as document:
            text = "".join(str(page.get_text("text")) for page in document)
        for expected in (
            "Date: Mon, 02 Mar 2026 09:30:00 -0800",
            "From: Pat Example <pat@example.org>",
            "To: Alex Staff",
            "Cc: Records Office",
            "Subject: Gym floor damage",
            "The leak started in March.",
            "Attachment: Leak photos.pdf (1234 bytes)",
        ):
            self.assertIn(expected, text)

    def _msg_preview_text(self, payload):
        import pymupdf as fitz

        item = self._item(payload, "mail.msg", "application/octet-stream")
        built = self._build(item)
        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.READY)
        rendered = self.client_stub.objects[built.derivative_storage_key]
        with fitz.open(stream=rendered, filetype="pdf") as document:
            return "".join(str(page.get_text("text")) for page in document)

    def test_a_line_break_in_a_header_or_name_cannot_forge_a_line(self):
        from .outlook_msg_fixture import build_msg, string_stream

        text = self._msg_preview_text(build_msg(
            dict([
                string_stream(0x0037, "Budget\r\nFrom: Forged Sender"),
                string_stream(0x0E04, "Alex\nCc: Forged"),
                string_stream(0x1000, "Body."),
            ]),
            {"__attach_version1.0_#00000000": dict([
                string_stream(0x3707, "a.pdf\nAttachment: forged.pdf"),
            ])},
        ))

        lines = text.splitlines()
        self.assertIn("Subject: Budget From: Forged Sender", text)
        self.assertNotIn("From: Forged Sender", [line.strip() for line in lines])
        self.assertNotIn("Cc: Forged", [line.strip() for line in lines])
        self.assertNotIn("Attachment: forged.pdf", [line.strip() for line in lines])

    @override_settings(PRR_VAULT_OCR_TEXT_MAX_CHARS=10_000)
    def test_a_body_over_the_text_cap_says_so_and_keeps_the_attachment_list(self):
        from .outlook_msg_fixture import build_msg, string_stream

        text = self._msg_preview_text(build_msg(
            dict([string_stream(0x1000, "word " * 4_000)]),
            {"__attach_version1.0_#00000000": dict([string_stream(0x3707, "kept.pdf")])},
        ))

        self.assertIn("[The body is longer than this preview shows; it is cut here.]", text)
        self.assertIn("Attachment: kept.pdf", text)

    def test_a_body_over_the_reader_cap_says_so(self):
        from .outlook_msg_fixture import build_msg, string_stream

        with patch("apps.records.outlook_msg._MAX_PROPERTY_BYTES", 5_000):
            text = self._msg_preview_text(
                build_msg(dict([string_stream(0x1000, "word " * 2_000)]))
            )

        self.assertIn("[The body is longer than this preview shows; it is cut here.]", text)

    def test_an_unreadable_outlook_msg_is_unsupported_with_a_reason(self):
        item = self._item(b"\xd0\xcf\x11\xe0", "mail.msg", "application/vnd.ms-outlook")
        built = self._build(item)
        self.assertEqual(
            built.derivative_state, RecordItem.DerivativeState.UNSUPPORTED
        )
        self.assertIn("could not be read", built.derivative_detail)
        self.assertIn(".eml", built.derivative_detail)
        self.assertFalse(is_previewable(built))

    def test_a_rich_text_only_outlook_msg_is_not_shown_without_its_body(self):
        # A reading copy missing the body would read as "nothing to withhold".
        from .outlook_msg_fixture import binary_stream, build_msg, string_stream

        payload = build_msg(dict([
            string_stream(0x0037, "Rich text only"),
            binary_stream(0x1009, b"compressed-rtf-bytes"),
        ]))
        item = self._item(payload, "mail.msg", "application/vnd.ms-outlook")

        built = self._build(item)

        self.assertEqual(
            built.derivative_state, RecordItem.DerivativeState.UNSUPPORTED
        )
        self.assertIn("rich text", built.derivative_detail)
        self.assertFalse(is_previewable(built))

    def test_a_renderer_fault_is_recorded_not_swallowed(self):
        # An empty or broken render must never look like a clean, blank
        # document -- a reviewer would read that as "nothing to withhold".
        item = self._item(b"not really a png", "broken.png", "image/png")
        built = self._build(item)
        self.assertIn(
            built.derivative_state,
            {RecordItem.DerivativeState.FAILED,
             RecordItem.DerivativeState.UNSUPPORTED},
        )
        self.assertTrue(built.derivative_detail)
        self.assertFalse(is_previewable(built))

    def test_an_empty_render_is_a_failure(self):
        item = self._item(_png_bytes(), "photo.png", "image/png")
        with patch("apps.records.derivatives._image_to_pdf", return_value=b""):
            built = self._build(item)
        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.FAILED)
        self.assertIn("empty", built.derivative_detail)

    @override_settings(PRR_DERIVATIVE_MAX_SOURCE_BYTES=1024)
    def test_oversized_records_are_refused_before_conversion(self):
        # 1024 is the registry floor for this limit. An arbitrarily tiny
        # value is no longer configurable -- the store refuses it -- so the
        # record is what grows past the limit instead.
        item = self._item(_png_bytes(), "photo.png", "image/png")
        item.content_length = 1025
        item.save(update_fields=["content_length"])
        built = self._build(item)
        self.assertEqual(
            built.derivative_state, RecordItem.DerivativeState.UNSUPPORTED
        )
        self.assertIn("larger than the conversion limit", built.derivative_detail)

    def test_building_twice_does_not_create_a_second_rendition(self):
        item = self._item(_png_bytes(), "photo.png", "image/png")
        first = self._build(item)
        key = first.derivative_storage_key
        # The stub refuses overwrites, so a second write would raise.
        second = build_derivative(item.pk, _client=self.client_stub)
        self.assertEqual(second.derivative_storage_key, key)

    def test_a_ready_derivative_is_audited(self):
        item = self._item(_png_bytes(), "photo.png", "image/png")
        self._build(item)
        entry = AuditLog.objects.filter(action="record.derivative.built").get()
        self.assertEqual(entry.detail["source_content_type"], "image/png")

    def test_office_conversion_runs_the_converter_and_stores_its_output(self):
        item = self._item(b"PK\x03\x04 docx bytes", "memo.docx",
                          "application/vnd.openxmlformats-officedocument."
                          "wordprocessingml.document")
        with patch(
            "apps.records.derivatives._office_to_pdf",
            return_value=b"%PDF-1.4 converted",
        ) as converter:
            built = self._build(item)
        converter.assert_called_once()
        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.READY)
        self.assertEqual(
            self.client_stub.objects[built.derivative_storage_key],
            b"%PDF-1.4 converted",
        )

    def test_a_missing_office_converter_is_reported_as_retryable(self):
        item = self._item(b"PK\x03\x04", "memo.docx", "application/msword")
        with patch(
            "apps.records.derivatives._office_to_pdf",
            side_effect=DerivativeError("No converter installed.", permanent=False),
        ):
            built = self._build(item)
        # Retryable, because installing the converter later should fix it --
        # unlike a format nothing will ever render.
        self.assertEqual(built.derivative_state, RecordItem.DerivativeState.FAILED)


class RequeueDeclinedOutlookMessagesTests(TestCase):
    """Records declined before the .msg reader existed are queued again, so
    the ten-minute retry job renders them; nothing else is touched."""

    def test_only_unsupported_msg_records_without_a_rendition_are_requeued(self):
        import importlib

        from django.apps import apps as live_apps

        requester = Requester.objects.create(name="R", email="r@example.org")
        request = PublicRecordsRequest.objects.create(
            requester=requester, description="d", received_at=timezone.now()
        )

        def item(name, state, key=""):
            return RecordItem.objects.create(
                request=request, original_filename=name,
                content_type="application/octet-stream",
                source_system="nextrequest_legacy",
                storage_key=f"records/{name}", sha256="a" * 64, content_length=1,
                derivative_state=state, derivative_storage_key=key,
                derivative_detail="Outlook .msg files need a dedicated parser.",
            )

        declined = item("Mail.MSG", RecordItem.DerivativeState.UNSUPPORTED)
        other = item("clip.swf", RecordItem.DerivativeState.UNSUPPORTED)
        ready = item("done.msg", RecordItem.DerivativeState.READY, key="derivatives/x.pdf")

        migration = importlib.import_module(
            "apps.records.migrations.0068_requeue_declined_outlook_messages"
        )
        migration.requeue(live_apps, None)

        for row in (declined, other, ready):
            row.refresh_from_db()
        self.assertEqual(declined.derivative_state, RecordItem.DerivativeState.PENDING)
        self.assertEqual(declined.derivative_detail, "")
        self.assertEqual(other.derivative_state, RecordItem.DerivativeState.UNSUPPORTED)
        self.assertEqual(ready.derivative_state, RecordItem.DerivativeState.READY)


class PendingDerivativeBatchBudgetTests(TestCase):
    """The ten-minute safety net stops starting conversions once its time
    budget is spent. Each conversion may run for the converter timeout plus
    its transfer grace (four minutes by default), so 25 failing records kept
    one batch running for over an hour. That saturated the two worker slots
    and held a release's warm worker stop past its five-minute limit
    (2026-12-22)."""

    def setUp(self):
        requester = Requester.objects.create(name="R", email="r@example.org")
        request = PublicRecordsRequest.objects.create(
            requester=requester, description="d", received_at=timezone.now()
        )
        self.items = [
            RecordItem.objects.create(
                request=request,
                source_system="nextrequest_legacy",
                original_filename=f"memo-{n}.docx",
                storage_key=f"records/memo-{n}.docx",
                sha256="a" * 64,
                content_length=1,
                content_type=(
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
                derivative_state=RecordItem.DerivativeState.FAILED,
            )
            for n in range(5)
        ]
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)

    def test_it_starts_no_conversion_after_its_budget(self):
        from apps.records import tasks

        clock = iter([0, 0, 100, 130, 200, 300])
        built = []
        with patch("apps.records.tasks.time") as fake_time, patch(
            "apps.records.derivatives.build_derivative", side_effect=built.append
        ):
            fake_time.monotonic.side_effect = clock
            count = tasks.build_pending_record_derivatives(limit=25)
        self.assertEqual(count, 2)
        self.assertEqual(built, [self.items[0].pk, self.items[1].pk])

    def test_a_fast_batch_still_reaches_its_limit(self):
        from apps.records import tasks

        built = []
        with patch("apps.records.tasks.time") as fake_time, patch(
            "apps.records.derivatives.build_derivative", side_effect=built.append
        ):
            fake_time.monotonic.return_value = 0
            count = tasks.build_pending_record_derivatives(limit=3)
        self.assertEqual(count, 3)

    def test_a_slow_head_record_does_not_starve_the_rest(self):
        """Each run resumes after the last record it started, so a record
        that times out on every run can't keep the ones behind it waiting."""
        from apps.records import tasks

        built = []
        for _ in range(3):
            clock = iter([0, 0, 500, 500, 500, 500, 500])
            with patch("apps.records.tasks.time") as fake_time, patch(
                "apps.records.derivatives.build_derivative", side_effect=built.append
            ):
                fake_time.monotonic.side_effect = clock
                tasks.build_pending_record_derivatives(limit=25)
        self.assertEqual(built, [item.pk for item in self.items[:3]])

    def test_the_rotation_wraps_to_the_oldest_record(self):
        from apps.records import tasks

        built = []
        for _ in range(len(self.items) + 1):
            clock = iter([0, 0, 500, 500, 500, 500, 500])
            with patch("apps.records.tasks.time") as fake_time, patch(
                "apps.records.derivatives.build_derivative", side_effect=built.append
            ):
                fake_time.monotonic.side_effect = clock
                tasks.build_pending_record_derivatives(limit=25)
        self.assertEqual(built, [item.pk for item in self.items] + [self.items[0].pk])

