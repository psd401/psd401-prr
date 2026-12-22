# ABOUTME: Untrusted PDFs and images are opened by pdf_tool in the renderer sandbox,
# ABOUTME: never in the application, and its answers are checked before use.
import importlib.util
import io
import json
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pymupdf as fitz
from botocore.exceptions import ClientError
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.audit.models import AuditLog, audit
from apps.integrations.gmail import client as gmail_client
from apps.records import (
    burned_redactions,
    converter_sandbox,
    notifications,
    pdf_engine,
    pdf_tool,
)
from apps.records.converter_sandbox import SandboxResult
from apps.records.models import (
    ExemptionCitation,
    Installment,
    MatterKind,
    PublicRecordsRequest,
    RecordItem,
    Redaction,
    Requester,
)
from apps.records.storage import ObjectIntegrityError
from apps.records.tasks import check_burned_redactions
from config.celery import app

ROOT = Path(settings.BASE_DIR)
PNG = b"\x89PNG\r\n\x1a\n"


def _pdf(*texts, rotation=0, crop=None):
    with fitz.open() as document:
        for text in texts:
            page = document.new_page(width=300, height=200)
            page.insert_text((60, 105), text, fontsize=14)
            if crop:
                page.set_cropbox(fitz.Rect(crop))
            page.set_rotation(rotation)
        return document.tobytes()


def _png():
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 30))
    pixmap.set_rect(pixmap.irect, (200, 40, 40))
    return pixmap.tobytes("png")


def _load_server():
    path = ROOT / "docker" / "converter" / "server.py"
    spec = importlib.util.spec_from_file_location("prr_renderer_server", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NothingInTheApplicationParsesARecordTests(SimpleTestCase):
    """H1: MuPDF reads a stranger's file only in pdf_tool."""

    def test_no_application_module_opens_an_existing_document(self):
        # ``fitz.open()`` with no argument starts an empty document of ours.
        opens = re.compile(r"(?:fitz|pymupdf)\.(?:open|Document|Pixmap)\((?!\s*\))")
        for path in (ROOT / "apps").rglob("*.py"):
            if "tests" in path.parts or path.name == "pdf_tool.py":
                continue
            with self.subTest(module=str(path.relative_to(ROOT))):
                self.assertNotRegex(path.read_text(encoding="utf-8"), opens)

    def test_the_tool_imports_nothing_of_the_application(self):
        source = (ROOT / "apps/records/pdf_tool.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"(?m)^\s*(?:from|import) (?:django|apps|\.)")


class PdfToolTests(SimpleTestCase):
    LIMIT = {"max_pages": 10}

    def _refused(self, code, operation, payload, **request):
        with self.assertRaises(pdf_tool.Refused) as caught:
            operation(payload, {**self.LIMIT, **request})
        self.assertEqual(caught.exception.code, code)

    def test_counts_pages_and_refuses_what_is_not_a_usable_pdf(self):
        self.assertEqual(
            pdf_tool.count(_pdf("a", "b"), self.LIMIT), ({"page_count": 2}, None)
        )
        self._refused("not_a_pdf", pdf_tool.count, b"not a pdf")
        self._refused("too_many_pages", pdf_tool.count, _pdf("a", "b"), max_pages=1)

    def test_draws_one_page_within_the_pixel_limit(self):
        request = {**self.LIMIT, "page_number": 1, "dpi": 400, "base_dpi": 72}
        answer, png = pdf_tool.draw(_pdf("a"), {**request, "max_pixels": 600})
        self.assertEqual((answer["width"], answer["height"]), (600, 400))
        self.assertTrue(png.startswith(PNG))
        # The base resolution is a floor, however large the page.
        answer, _ = pdf_tool.draw(_pdf("a"), {**request, "max_pixels": 10})
        self.assertEqual(answer["width"], 300)
        for number in (0, 2, -1):
            self._refused(
                "no_such_page", pdf_tool.draw, _pdf("a"),
                page_number=number, dpi=72, base_dpi=72, max_pixels=600,
            )

    def test_words_are_placed_where_a_reader_sees_them(self):
        answer, _ = pdf_tool.words(_pdf("SECRET", rotation=90), self.LIMIT)
        page = answer["pages"][0]
        self.assertEqual((page["width"], page["height"]), (200, 300))
        x0, y0, x1, y1, text, _block, _line = page["words"][0]
        self.assertEqual(text, "SECRET")
        self.assertGreater(y1 - y0, x1 - x0)  # reads down the turned page

    def test_burn_in_removes_the_text_and_blackens_the_box(self):
        answer, output = pdf_tool.burn_in(
            _pdf("SECRET VALUE", "second"),
            {**self.LIMIT, "dpi": 96, "boxes": [[1, 0.1, 0.3, 0.9, 0.7]]},
        )
        self.assertEqual(answer, {"page_count": 2, "boxes_applied": 1})
        with fitz.open(stream=output, filetype="pdf") as document:
            # Pictures only: no page keeps a text layer. The pixels prove the box.
            self.assertEqual("".join(str(page.get_text()) for page in document.pages()), "")
            pixels = document[0].get_pixmap(dpi=96, alpha=False)
            self.assertLess(max(pixels.pixel(pixels.width // 2, pixels.height // 2)), 30)

    def test_pages_are_packed_as_they_are_drawn(self):
        """Uncompressed, a 300-page record would outgrow the sandbox's memory."""
        held = []
        real = fitz.Document.tobytes

        def write(document, **kwargs):
            held.extend(
                len(document.xref_stream_raw(page.get_images()[0][0]) or b"")
                for page in document.pages()
            )
            return real(document, **kwargs)

        source = _pdf("a", "b")
        with patch.object(fitz.Document, "tobytes", write):
            _, output = pdf_tool.burn_in(
                source, {**self.LIMIT, "dpi": 96, "boxes": []}
            )
        self.assertEqual(len(held), 2)
        self.assertLess(max(held), 400 * 267 * 3 // 10)
        with fitz.open(stream=output, filetype="pdf") as document:
            for page in document.pages():
                image = document.extract_image(page.get_images()[0][0])
                self.assertEqual((image["width"], image["height"]), (400, 267))

    def _burn(self, payload, *boxes):
        return pdf_tool.burn_in(
            payload, {**self.LIMIT, "dpi": 96, "boxes": [[1, *box] for box in boxes]}
        )

    def test_a_box_that_lands_elsewhere_is_not_counted(self):
        """Real MuPDF, with one rectangle sent to the wrong part of the page."""
        real = pdf_tool.redaction_source_rectangle

        def misplace(page, box):
            return real(page, [0.0, 0.0, 0.1, 0.1] if box[0] == 0.2 else box)

        boxes = ([0.2, 0.4, 0.9, 0.6], [0.1, 0.7, 0.3, 0.8])
        self.assertEqual(self._burn(_pdf("SECRET"), *boxes)[0]["boxes_applied"], 2)
        with patch.object(pdf_tool, "redaction_source_rectangle", misplace):
            answer, _ = self._burn(_pdf("SECRET"), *boxes)
            self.assertEqual(answer["boxes_applied"], 1)

    def test_every_shape_of_page_and_box_proves_black(self):
        boxes = (
            [0, 0, 1, 1], [0.2, 0.3, 0.8, 0.31], [0.5, 0.5, 0.504, 0.9],
            [0.9, 0.9, 1, 1], [0.313, 0.477, 0.519, 0.601],
        )
        for rotation in (0, 90, 180, 270):
            for cropped in (False, True):
                payload = _pdf(
                    "SECRET", rotation=rotation,
                    crop=(30, 20, 250, 180) if cropped else None,
                )
                for box in boxes:
                    with self.subTest(rotation=rotation, cropped=cropped, box=box):
                        answer, _ = self._burn(payload, box)
                        self.assertEqual(answer["boxes_applied"], 1)

    def test_empty_and_off_page_boxes_are_refused(self):
        for box in (
            [0.5, 0.1, 0.5, 0.2], [0.6, 0.1, 0.5, 0.2],
            [1.1, 0.1, 1.2, 0.2], [-0.1, 0.1, 0.2, 0.2],
        ):
            with self.subTest(box=box):
                self._refused(
                    "bad_box", pdf_tool.burn_in, _pdf("a"), dpi=96, boxes=[[1, *box]]
                )

    def test_a_page_too_large_to_draw_says_so(self):
        with patch.object(pdf_tool, "MAX_BURN_IN_PIXELS", 1000):
            self._refused(
                "page_too_large", pdf_tool.burn_in, _pdf("a"),
                dpi=96, boxes=[[1, 0.1, 0.1, 0.2, 0.2]],
            )

    def test_a_box_on_a_missing_page_is_refused_not_dropped(self):
        self._refused(
            "no_such_page", pdf_tool.burn_in, _pdf("a"),
            dpi=96, boxes=[[2, 0.1, 0.1, 0.2, 0.2]],
        )

    def test_wraps_an_image_and_refuses_a_broken_one(self):
        _, output = pdf_tool.image_to_pdf(_png(), {"filetype": "png"})
        assert output is not None
        self.assertTrue(output.startswith(b"%PDF-"))
        self._refused("not_an_image", pdf_tool.image_to_pdf, b"nope", filetype="png")

    def _main(self, request, payload):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / n for n in ("request", "input", "answer", "output")]
            paths[0].write_text(json.dumps(request))
            paths[1].write_bytes(payload)
            self.assertEqual(pdf_tool.main([str(p) for p in paths]), 0)
            produced = paths[3].read_bytes() if paths[3].exists() else None
            return json.loads(paths[2].read_text()), produced

    def test_a_run_answers_in_files(self):
        answer, produced = self._main(
            {"operation": "count", "max_pages": 5}, _pdf("a")
        )
        self.assertEqual((answer, produced), ({"page_count": 1}, None))
        answer, _ = self._main({"operation": "count", "max_pages": 5}, b"junk")
        self.assertEqual(answer["error"], "not_a_pdf")
        answer, _ = self._main({"operation": "count"}, _pdf("a"))
        self.assertEqual(answer["error"], "failed")
        _, produced = self._main(
            {"operation": "image_to_pdf", "filetype": "png"}, _png()
        )
        assert produced is not None
        self.assertTrue(produced.startswith(b"%PDF-"))


class PdfEngineTests(TestCase):
    def _answering(self, answer, output=b"", returncode=0):
        return patch.object(
            converter_sandbox,
            "run_tool",
            return_value=SandboxResult(
                returncode=returncode,
                stdout=b"",
                stderr=b"",
                outputs={
                    "answer.json": json.dumps(answer).encode(),
                    "output.bin": output,
                },
            ),
        )

    def test_each_refusal_has_words_for_a_reviewer(self):
        with self.assertRaisesMessage(ValidationError, "not a valid PDF"):
            pdf_engine.page_count(b"junk")
        with override_settings(PRR_RECORD_PREVIEW_MAX_PAGES=1), self._answering(
            {"error": "too_many_pages"}
        ), self.assertRaisesMessage(ValidationError, "page limit"):
            pdf_engine.page_count(b"")

    def test_a_crash_of_the_parser_is_a_refused_record(self):
        for answer, code in (({"page_count": 1}, -11), ([], 0), ({}, 0), ({"page_count": True}, 0)):
            with self.subTest(answer=answer, code=code), self._answering(
                answer, returncode=code
            ), self.assertRaisesMessage(ValidationError, "could not be opened"):
                pdf_engine.page_count(b"")

    def test_an_outage_is_not_a_verdict_on_the_record(self):
        for fault in (
            converter_sandbox.SandboxUnavailable("down"),
            FileNotFoundError("pdf_tool"),
        ):
            with self.subTest(fault=fault), patch.object(
                converter_sandbox, "run_tool", side_effect=fault
            ), self.assertRaises(pdf_engine.PdfEngineUnavailable):
                pdf_engine.page_count(b"")

    def test_a_hung_parser_is_reported(self):
        with patch.object(
            converter_sandbox,
            "run_tool",
            side_effect=subprocess.TimeoutExpired("pdf_tool", 60),
        ), self.assertRaisesMessage(ValidationError, "too long"):
            pdf_engine.page_count(b"")

    def test_a_lost_redaction_never_looks_finished(self):
        box = (1, 0.1, 0.1, 0.2, 0.2)
        with self._answering(
            {"page_count": 1, "boxes_applied": 1}, b"%PDF-1.7"
        ), self.assertRaisesMessage(ValidationError, "Not every redaction"):
            pdf_engine.burn_in(b"", [box, box], dpi=96)

    def test_a_file_of_the_wrong_kind_is_refused(self):
        with self._answering(
            {"page_count": 1, "width": 1, "height": 1}, b"<script>"
        ), self.assertRaisesMessage(ValidationError, "could not be drawn"):
            pdf_engine.draw_page(
                b"", page_number=1, dpi=96, base_dpi=96, max_pixels=100
            )

    def test_an_empty_word_list_is_refused(self):
        with self._answering({"pages": []}), self.assertRaises(ValidationError):
            pdf_engine.words_by_page(b"")

    def test_an_image_fault_names_the_image(self):
        with self._answering(
            {"error": "failed", "detail": "bad"}
        ), self.assertRaisesMessage(
            pdf_engine.UnreadableImage, "could not be rendered to PDF: bad"
        ):
            pdf_engine.image_to_pdf(b"", filetype="png")


class RendererSandboxTests(TestCase):
    """The real server, the real tool, and the real client, over HTTP."""

    def setUp(self):
        server = _load_server()
        self.assertEqual(
            server.offered_tools("pdf_tool"),
            {"pdf_tool": server.DEFAULT_TOOLS["pdf_tool"]},
        )
        self.assertEqual(server.offered_tools(""), server.DEFAULT_TOOLS)
        _python, *arguments = server.DEFAULT_TOOLS["pdf_tool"]
        script = str(ROOT / "apps/records/pdf_tool.py")
        self.assertEqual(arguments, ["-I", "/app/apps/records/pdf_tool.py"])
        self.httpd = server.make_server(
            "127.0.0.1", 0,
            tools={"pdf_tool": [sys.executable, "-I", script]},
            max_body_bytes=8 * 1024 * 1024,
            max_concurrent_jobs=1,
        )
        thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def test_records_are_opened_in_the_renderer(self):
        # The converter's address is dead: MuPDF must not be sent there.
        with override_settings(
            PRR_RENDERER_SANDBOX_URL=self.url,
            PRR_CONVERTER_SANDBOX_URL="http://127.0.0.1:9",
        ):
            self.assertEqual(pdf_engine.page_count(_pdf("a", "b")), 2)
            page = pdf_engine.draw_page(
                _pdf("a"), page_number=1, dpi=72, base_dpi=72, max_pixels=6000
            )
            self.assertEqual((page.width, page.height), (300, 200))
            self.assertTrue(page.content.startswith(PNG))
            burned = pdf_engine.burn_in(_pdf("a"), [(1, 0, 0, 1, 1)], dpi=72)
            self.assertTrue(burned.startswith(b"%PDF-"))
            with self.assertRaisesMessage(ValidationError, "does not exist"):
                pdf_engine.draw_page(
                    _pdf("a"), page_number=9, dpi=72, base_dpi=72, max_pixels=6000
                )

    def test_a_renderer_that_is_down_never_falls_back_to_this_process(self):
        with override_settings(
            PRR_RENDERER_SANDBOX_URL="http://127.0.0.1:9"
        ), self.assertRaises(pdf_engine.PdfEngineUnavailable):
            pdf_engine.page_count(_pdf("a"))


class CheckBurnedRedactionsTests(TestCase):
    """The search for files burned in before the placement fix."""

    BOX = [0.313, 0.477, 0.519, 0.601]

    def setUp(self):
        self.source = _pdf("SECRET", rotation=90, crop=(30, 20, 250, 180))

    def _old_burn_in(self):
        """What production did: redact while the page is still turned."""
        with fitz.open(stream=self.source, filetype="pdf") as document, fitz.open() as out:
            page = document[0]
            page.add_redact_annot(
                pdf_tool.redaction_source_rectangle(page, self.BOX), fill=(0, 0, 0)
            )
            page.apply_redactions()
            target = out.new_page(width=page.rect.width, height=page.rect.height)
            target.insert_image(target.rect, pixmap=page.get_pixmap(dpi=200))
            return out.tobytes()

    def test_it_tells_a_misplaced_box_from_a_good_one(self):
        box = (1, *self.BOX)
        good = pdf_engine.burn_in(self.source, [box], dpi=200)
        self.assertEqual(pdf_engine.pages_not_black(good, [box], dpi=200), [])
        self.assertEqual(
            pdf_engine.pages_not_black(self._old_burn_in(), [box], dpi=200), [1]
        )
        self.assertEqual(
            pdf_engine.pages_not_black(good, [box, (7, *self.BOX)], dpi=200), [7]
        )

    def _record(self, number, *, released=False, kind=MatterKind.PUBLIC_RECORDS):
        request = PublicRecordsRequest.objects.create(
            requester=Requester.objects.create(email=f"r{number}@example.org"),
            description="Board records.",
            matter_kind=kind,
        )
        item = RecordItem.objects.create(
            request=request,
            storage_key=f"records/{number}.pdf",
            sha256=f"{number:064x}",
            content_length=1,
            content_type="application/pdf",
            review_state=RecordItem.ReviewState.RESPONSIVE,
            redacted_storage_key=f"redacted/{number}.pdf",
            redacted_sha256=f"{number + 100:064x}",
            redacted_content_length=1,
            redacted_content_type="application/pdf",
            redacted_manifest_sha256="f" * 64,
        )
        Redaction.objects.create(
            record_item=item,
            page_number=1,
            x0=self.BOX[0], y0=self.BOX[1], x1=self.BOX[2], y1=self.BOX[3],
            exemption=ExemptionCitation.objects.get_or_create(
                citation="RCW 42.56.230(3)", short_name="Personnel"
            )[0],
        )
        if released:
            Installment.objects.create(
                request=request, sequence=1, released_at=timezone.now()
            ).items.add(item)
        return item

    def _check(self, files, *, sent=True, **kwargs):
        def artifact(item):
            content = files[item.pk]
            if isinstance(content, Exception):
                raise content
            return content

        def deliver(**alert):
            if sent:
                audit(
                    "staff_notification.sent",
                    signal_type=alert["signal_type"],
                    condition_key=alert["condition_key"],
                )
            return True  # Queued counts as true whether or not it ever goes out.

        with patch.object(burned_redactions, "_artifact", artifact), patch.object(
            notifications, "notify_inbound_mailbox", side_effect=deliver
        ) as notify:
            return burned_redactions.check_burned_redactions(**kwargs), notify

    def _good(self):
        return pdf_engine.burn_in(self.source, [(1, *self.BOX)], dpi=200)

    def test_a_bad_file_is_reported_once_and_whether_it_went_out(self):
        out, held, good = self._record(1, released=True), self._record(2), self._record(3)
        files = {
            out.pk: self._old_burn_in(), held.pk: self._old_burn_in(),
            good.pk: self._good(),
        }
        count, notify = self._check(files)
        self.assertEqual(count, 3)
        context = notify.call_args.kwargs["context"]
        self.assertEqual(
            {r["record"]: (r["problem"], r["released"]) for r in context["readable"]},
            {out.pk: ("check page 1", True), held.pk: ("check page 1", False)},
        )
        self.assertEqual(context["unchecked"], [])
        count, notify = self._check(files)
        self.assertEqual(count, 0)
        notify.assert_not_called()

    def test_a_sandbox_that_dies_is_not_a_verdict_on_the_file(self):
        """Tried again, and after three tries the email says only that."""
        item = self._record(1)
        checked = AuditLog.objects.filter(action=burned_redactions.ACTION)
        died = SandboxResult(returncode=-9, stdout=b"", stderr=b"", outputs={})
        with patch.object(converter_sandbox, "run_tool", return_value=died) as run:
            for _ in range(2):
                self._check({item.pk: b"x"})[1].assert_not_called()
                self.assertFalse(checked.exists())
            _, notify = self._check({item.pk: b"x"}, sent=False)
            self.assertFalse(checked.exists())
            # Not run a fourth time while its email waits to go out.
            _, notify = self._check({item.pk: b"x"})
            self.assertEqual(run.call_count, 3)
        context = notify.call_args.kwargs["context"]
        text = render_to_string("notifications/redaction_not_black.txt", context)
        self.assertNotIn("may be readable", text)
        self.assertIn("could not", text)
        self.assertEqual(checked.count(), 1)

    def test_a_sandbox_that_recovers_gives_the_real_answer(self):
        item = self._record(1)
        with patch.object(
            converter_sandbox,
            "run_tool",
            side_effect=subprocess.TimeoutExpired("pdf_tool", 300),
        ):
            self._check({item.pk: b"x"})
        self._check({item.pk: self._good()})[1].assert_not_called()
        self.assertEqual(self._check({})[0], 0)

    def test_a_file_rendered_again_is_checked_again(self):
        item = self._record(1)
        self._check({item.pk: self._old_burn_in()})
        item.redacted_sha256 = "9" * 64
        item.save(update_fields=["redacted_sha256"])
        count, notify = self._check({item.pk: self._good()})
        self.assertEqual(count, 1)
        notify.assert_not_called()

    def test_a_queued_email_that_fails_is_reported_again(self):
        """Gmail refuses the alert, and so does every retry of the queued copy."""
        item = self._record(1)
        checked = AuditLog.objects.filter(action=burned_redactions.ACTION)
        sent = SimpleNamespace(message_id="m", thread_id="t")
        down = gmail_client.GmailUnavailable("down", category="provider_unavailable", status_code=503)
        with patch.object(
            burned_redactions, "_artifact", lambda _item: self._old_burn_in()
        ), patch.object(
            notifications, "_block_notification", return_value=None
        ), patch.object(
            notifications, "_records_team_recipients", return_value=("r@example.org",)
        ), patch.object(notifications.deliver_staff_notification, "delay") as queued:
            with patch.object(gmail_client, "send_raw", side_effect=down):
                check_burned_redactions()
            queued.assert_called_once()
            self.assertFalse(checked.exists())
            cache.clear()  # The repeat-alert window has passed.
            with patch.object(gmail_client, "send_raw", return_value=sent) as send:
                check_burned_redactions()
                check_burned_redactions()
            send.assert_called_once()
        row = checked.get()
        self.assertEqual(str(row.target), f"{item.pk}:{item.redacted_sha256}")

    def test_a_queued_email_that_arrives_later_is_not_sent_twice(self):
        item = self._record(1)
        files = {item.pk: self._old_burn_in()}
        _, notify = self._check(files, sent=False)
        audit(
            "staff_notification.sent",
            signal_type=burned_redactions.SIGNAL,
            condition_key=notify.call_args.kwargs["condition_key"],
        )
        self._check(files)[1].assert_not_called()
        self.assertEqual(self._check(files)[0], 0)

    def test_every_matter_kind_is_checked(self):
        for number, kind in enumerate(MatterKind, start=1):
            with self.subTest(kind=kind):
                item = self._record(number, kind=kind)
                self.assertEqual(self._check({item.pk: self._good()})[0], 1)

    def test_a_file_the_renderer_always_refuses_does_not_block_the_rest(self):
        self._record(1)
        self._record(2)
        first, second = RecordItem.objects.order_by("pk")
        files = {first.pk: b"refused", second.pk: self._good()}
        real = pdf_engine.pages_not_black

        def refuse(payload, boxes, *, dpi):
            if payload == b"refused":
                raise pdf_engine.PdfEngineUnavailable("413")
            return real(payload, boxes, dpi=dpi)

        with patch.object(pdf_engine, "pages_not_black", refuse):
            runs = [self._check(files) for _ in range(3)]
            self.assertEqual([count for count, _notify in runs], [0, 0, 0])
            row = runs[-1][1].call_args.kwargs["context"]["unchecked"][0]
            self.assertEqual(row["problem"], burned_redactions.UNANSWERED)
            self.assertEqual(self._check(files)[0], 1)

    def _after_three_tries(self, fault):
        item = self._record(1)
        for _ in range(2):
            self._check({item.pk: fault})[1].assert_not_called()
        _, notify = self._check({item.pk: fault})
        context = notify.call_args.kwargs["context"]
        self.assertEqual(context["readable"], [])
        self.assertEqual([row["record"] for row in context["unchecked"]], [item.pk])
        self._check({item.pk: fault})[1].assert_not_called()  # Told once.
        return render_to_string("notifications/redaction_not_black.txt", context)

    def test_a_missing_file_is_reported(self):
        text = self._after_three_tries(
            ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        )
        self.assertIn("missing or could not be read", text)

    def test_a_file_that_was_altered_is_reported_as_that(self):
        text = self._after_three_tries(ObjectIntegrityError("digest"))
        self.assertIn("may be damaged or altered", text)
        self.assertNotIn("nothing is wrong", text)
        self.assertNotIn("does not mean", text)

    def test_a_storage_outage_does_not_flag_every_file(self):
        items = [self._record(number) for number in range(1, 5)]
        self._check({item.pk: OSError("storage") for item in items})
        failed = AuditLog.objects.filter(action=burned_redactions.FAILED_ACTION)
        self.assertEqual(failed.count(), 1)
        self.assertEqual(self._check({item.pk: self._good() for item in items})[0], 4)

    def test_a_run_stops_at_its_budget(self):
        item = self._record(1)
        self.assertEqual(self._check({item.pk: b""}, budget_seconds=0)[0], 0)

    def test_the_email_says_what_to_do(self):
        item = self._record(1, released=True)
        with patch.object(
            burned_redactions, "_artifact", lambda _item: self._old_burn_in()
        ), patch.object(
            notifications, "_schedule_payload", return_value=True
        ) as schedule, patch.object(
            notifications, "_block_notification", return_value=None
        ), patch.object(
            notifications,
            "_records_team_recipients",
            return_value=("records@example.org",),
        ):
            self.assertEqual(check_burned_redactions(), 1)
        text = str(schedule.call_args)
        self.assertIn(f"Request {item.request.number}", text)
        self.assertIn("ALREADY RELEASED", text)
        self.assertIn(f"item={item.pk}", text)

    def test_it_runs_on_a_schedule(self):
        self.assertIn(
            "apps.records.tasks.check_burned_redactions",
            {entry["task"] for entry in app.conf.beat_schedule.values()},
        )

    def test_the_file_is_read_against_its_digest(self):
        item = self._record(1)
        with patch.object(
            burned_redactions, "load_verified_object", return_value=io.BytesIO(b"x")
        ) as load:
            self.assertEqual(burned_redactions._artifact(item), b"x")
        self.assertEqual(load.call_args.kwargs["expected_sha256"], item.redacted_sha256)
