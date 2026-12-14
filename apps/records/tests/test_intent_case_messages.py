"""Request intent reads the whole conversation on a case, not only its first email.

A requester often narrows or explains a request in a later message, and a
merge brings a second email onto the case of record. Intent proposes the
search, so it has to see those messages. The original description stays the
legal record of what was asked (compliance rule 9); later messages travel
beside it, never in place of it.
"""

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from apps.api.identity import apply_staff_roles
from apps.api.models import StaffRole
from apps.correspondence.models import (
    ClarificationCycle,
    Correspondence,
    InboundCorrespondenceReceipt,
)
from apps.records.advisory_ai import (
    _advisory_system_message,
    _build_advisory_input,
    execute_advisory_run,
)
from apps.records.legacy_timeline import MARKER
from apps.records.models import (
    AdvisoryRun,
    PublicRecordsRequest,
    RecordSystem,
    Requester,
    StatusEvent,
)

RECEIVED = datetime(2026, 1, 5, 17, 0, tzinfo=UTC)


@override_settings(
    PRR_AI_ADVISORY_ENABLED=True,
    PRR_AI_AWS_REGION="us-west-2",
    PRR_AI_MODEL="district-approved-model-v1",
    PRR_AI_MAX_INPUT_CHARACTERS=50_000,
)
class IntentCaseMessagesTests(TestCase):
    def setUp(self):
        self.officer = User.objects.create_user(
            "intent-officer", "officer@psd401.net", "pw", is_staff=True
        )
        apply_staff_roles(self.officer, {StaffRole.RECORDS_OFFICER})
        self.request = PublicRecordsRequest.objects.create(
            requester=Requester.objects.create(email="requester@example.org"),
            description="Records about water damage in district gyms since 2020.",
            received_at=RECEIVED,
            channel="email",
        )
        self._message_number = 0

    def _run(self):
        return AdvisoryRun.objects.create(
            kind=AdvisoryRun.Kind.REQUEST_INTENT,
            request=self.request,
            requested_by=self.officer,
            model_identifier="district-approved-model-v1",
            input_sha256="placeholder",
        )

    def _payload(self):
        return _build_advisory_input(self._run()).payload

    def _inbound(self, body, *, at, subject="Re: records", status=None,
                 match_method=InboundCorrespondenceReceipt.MatchMethod.REPLY_TOKEN,
                 receipt=True, kind=Correspondence.Kind.GENERAL,
                 matched_by=None):
        self._message_number += 1
        message_id = f"case-message-{self._message_number}"
        correspondence = Correspondence.objects.create(
            request=self.request,
            direction=Correspondence.Direction.INBOUND,
            kind=kind,
            status=status or Correspondence.Status.RECEIVED,
            received_subject=subject,
            received_body=body,
            received_sender="Pat Example <pat@example.org>",
            received_recipients=["publicrecords@psd401.net"],
            received_at=at,
            matched_at=at,
            provider="gmail",
            provider_account="publicrecords@psd401.net",
            provider_message_id=message_id,
        )
        if not receipt:
            return correspondence
        InboundCorrespondenceReceipt.objects.create(
            provider="gmail",
            provider_account="publicrecords@psd401.net",
            provider_message_id=message_id,
            received_at=at,
            envelope_recipients=["publicrecords@psd401.net"],
            parsing_status=InboundCorrespondenceReceipt.ParsingStatus.PARSED,
            matching_status=InboundCorrespondenceReceipt.MatchingStatus.MATCHED,
            match_method=match_method,
            matched_request=self.request,
            matched_correspondence=correspondence,
            matched_by=matched_by,
            matched_at=at,
            quarantined=False,
            raw_message_size=128,
            raw_message_sha256="a" * 64,
            payload_sha256="b" * 64,
            idempotency_key=f"gmail:poll:{message_id}",
            submitted_by=self.officer,
            completed_at=at,
        )
        return correspondence

    def _outbound(self, body, *, at, status=Correspondence.Status.SENT,
                  kind=Correspondence.Kind.GENERAL):
        sent = status == Correspondence.Status.SENT
        return Correspondence.objects.create(
            request=self.request,
            direction=Correspondence.Direction.OUTBOUND,
            kind=kind,
            status=status,
            draft_subject="Your request",
            draft_body=body,
            approved_subject="Your request" if sent else "",
            approved_body=body if sent else "",
            created_by=self.officer,
            approved_by=self.officer if sent else None,
            queued_by=self.officer if sent else None,
            approved_at=at if sent else None,
            queued_at=at if sent else None,
            sent_at=at if sent else None,
        )

    def test_a_follow_up_email_on_the_case_reaches_intent(self):
        self._inbound(
            "Please limit this to the gymnasium at the high school.",
            at=RECEIVED + timedelta(days=3),
        )

        messages = self._payload()["case_messages"]

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["direction"], "received")
        self.assertEqual(messages[0]["date"], "2026-01-08")
        self.assertEqual(messages[0]["subject"], "Re: records")
        self.assertIn("gymnasium at the high school", messages[0]["text"])

    def test_the_case_opening_email_is_not_repeated(self):
        # Its body already is the description.
        self._inbound(
            self.request.description,
            at=RECEIVED,
            match_method=InboundCorrespondenceReceipt.MatchMethod.EMAIL_INTAKE,
        )

        self.assertEqual(self._payload()["case_messages"], [])

    def test_quarantined_mail_is_left_out(self):
        self._inbound(
            "Quarantined content.",
            at=RECEIVED + timedelta(days=1),
            status=Correspondence.Status.QUARANTINED,
            receipt=False,
        )

        self.assertEqual(self._payload()["case_messages"], [])

    def test_sent_district_mail_is_included_and_drafts_are_not(self):
        self._outbound(
            "Did you mean every gym, or only the high school?",
            at=RECEIVED + timedelta(days=2),
        )
        self._outbound(
            "Unsent draft wording.",
            at=RECEIVED + timedelta(days=2),
            status=Correspondence.Status.DRAFT,
        )

        messages = self._payload()["case_messages"]

        self.assertEqual([m["direction"] for m in messages], ["sent"])
        self.assertIn("only the high school", messages[0]["text"])

    def test_migrated_requester_and_district_messages_are_included(self):
        StatusEvent.objects.create(
            request=self.request,
            occurred_at=RECEIVED + timedelta(days=4),
            note=(
                f"{MARKER} Message from requester by Pat (source request 26-1)."
                "\n\nOnly the 2024 pipe burst, please."
            ),
        )
        StatusEvent.objects.create(
            request=self.request,
            occurred_at=RECEIVED + timedelta(days=5),
            note=(
                f"{MARKER} Message to requester by Staff (source request 26-1)."
                "\n\nWe will search for the 2024 pipe burst."
            ),
        )
        StatusEvent.objects.create(
            request=self.request,
            occurred_at=RECEIVED + timedelta(days=6),
            note=f"{MARKER} Invoice sent - $0.40 by Staff (source request 26-1).",
        )

        messages = self._payload()["case_messages"]

        self.assertEqual(
            [m["direction"] for m in messages], ["received", "sent"]
        )
        self.assertIn("2024 pipe burst, please", messages[0]["text"])

    def test_a_resolved_clarification_carries_the_officers_reading(self):
        question = self._outbound(
            "Which buildings?", at=RECEIVED + timedelta(days=1),
            kind=Correspondence.Kind.CLARIFICATION_REQUEST,
        )
        answer = self._inbound(
            "Just the middle schools.", at=RECEIVED + timedelta(days=2),
            kind=Correspondence.Kind.CLARIFICATION_RESPONSE,
        )
        ClarificationCycle.objects.create(
            request=self.request,
            outbound_correspondence=question,
            inbound_response_correspondence=answer,
            opened_at=RECEIVED + timedelta(days=1),
            responded_at=RECEIVED + timedelta(days=2),
            resolved_at=RECEIVED + timedelta(days=3),
            resolved_by=self.officer,
            resolution_notes="Scope narrowed to the three middle schools.",
        )

        messages = self._payload()["case_messages"]

        self.assertEqual(
            [m["direction"] for m in messages],
            ["sent", "received", "clarification_resolution"],
        )
        self.assertIn("three middle schools", messages[-1]["text"])

    def test_messages_run_oldest_first(self):
        self._inbound("Second note.", at=RECEIVED + timedelta(days=9))
        self._inbound("First note.", at=RECEIVED + timedelta(days=2))

        texts = [m["text"] for m in self._payload()["case_messages"]]

        self.assertEqual(texts, ["First note.", "Second note."])

    @override_settings(PRR_AI_MAX_INPUT_CHARACTERS=1_000)
    def test_a_short_budget_keeps_the_newest_messages_and_says_so(self):
        self._inbound("old " * 300, at=RECEIVED + timedelta(days=2))
        self._inbound("Newest clarification.", at=RECEIVED + timedelta(days=9))

        advisory_input = _build_advisory_input(self._run())
        texts = [m["text"] for m in advisory_input.payload["case_messages"]]

        self.assertEqual(texts, ["Newest clarification."])
        self.assertTrue(advisory_input.truncated)

    def test_a_new_message_changes_the_input_fingerprint(self):
        before = _build_advisory_input(self._run()).fingerprint
        self._inbound("A later clarification.", at=RECEIVED + timedelta(days=2))
        after = _build_advisory_input(self._run()).fingerprint

        self.assertNotEqual(before, after)

    def test_the_instruction_explains_case_messages(self):
        system_message = _advisory_system_message(AdvisoryRun.Kind.REQUEST_INTENT)

        self.assertIn("case_messages", system_message)
        self.assertIn("clarification_resolution", system_message)

    def test_mail_a_merge_moved_onto_the_case_reaches_intent(self):
        self._inbound(
            "Second email: only the middle school gym.",
            at=RECEIVED + timedelta(days=2),
            match_method=InboundCorrespondenceReceipt.MatchMethod.MANUAL,
            matched_by=self.officer,
        )

        messages = self._payload()["case_messages"]

        self.assertEqual(
            [m["text"] for m in messages],
            ["Second email: only the middle school gym."],
        )

    def test_a_migrated_message_with_no_body_sends_nothing(self):
        StatusEvent.objects.create(
            request=self.request,
            occurred_at=RECEIVED + timedelta(days=4),
            note=f"{MARKER} Message from requester by Pat (source request 26-1).",
        )

        self.assertEqual(self._payload()["case_messages"], [])

    @override_settings(PRR_AI_MAX_INPUT_CHARACTERS=1_000)
    def test_long_messages_leave_room_for_the_system_vocabulary(self):
        RecordSystem.objects.update(active=False)
        RecordSystem.objects.create(
            slug="budget-reserve-system",
            name="Budget reserve system",
            triage_keywords=["reserve-keyword-" + str(n) for n in range(10)],
            active=True,
        )
        self._inbound("x " * 400, at=RECEIVED + timedelta(days=2))
        self._inbound("y " * 400, at=RECEIVED + timedelta(days=3))

        payload = self._payload()
        used = (
            len(payload["request_description"])
            + len(json.dumps(payload["case_messages"]))
            + len(json.dumps({
                "available_record_systems": payload["available_record_systems"],
                "district_knowledge": payload["district_knowledge"],
            }))
        )

        self.assertEqual(
            [s["slug"] for s in payload["available_record_systems"]],
            ["budget-reserve-system"],
        )
        self.assertLessEqual(used, 1_000)


@override_settings(
    PRR_AI_ADVISORY_ENABLED=True,
    PRR_AI_AWS_REGION="us-west-2",
    PRR_AI_MODEL="district-approved-model-v1",
    PRR_AI_MAX_INPUT_CHARACTERS=50_000,
)
class IntentOutputLimitsTests(TestCase):
    def setUp(self):
        self.officer = User.objects.create_user(
            "limits-officer", "officer@psd401.net", "pw", is_staff=True
        )
        apply_staff_roles(self.officer, {StaffRole.RECORDS_OFFICER})
        self.request = PublicRecordsRequest.objects.create(
            requester=Requester.objects.create(email="requester@example.org"),
            description="Records about water damage in district gyms.",
        )

    def test_the_instruction_states_the_list_limits(self):
        system_message = _advisory_system_message(AdvisoryRun.Kind.REQUEST_INTENT)

        self.assertIn("at most 5 required_search_terms", system_message)
        self.assertIn("at most 19 search_terms", system_message)

    @patch("apps.records.advisory_ai.invoke_advisory_model")
    def test_a_rejected_list_records_its_shape_never_its_content(self, invoke):
        import hashlib

        from apps.records.advisory_ai import _build_advisory_input, _canonical_json

        invoke.return_value = {
            "summary": "Water damage records.",
            "required_search_terms": [f"secret-anchor-{n}" for n in range(6)],
            "search_terms": ["flood"],
            "record_system_slugs": [],
            "clarification_questions": [],
            "complexity_flags": [],
            "date_range": {"start": None, "end": None},
            "narrowing_options": [],
        }
        run = AdvisoryRun.objects.create(
            kind=AdvisoryRun.Kind.REQUEST_INTENT,
            request=self.request,
            requested_by=self.officer,
            model_identifier="district-approved-model-v1",
            input_sha256="placeholder",
        )
        advisory_input = _build_advisory_input(run)
        run.input_sha256 = hashlib.sha256(
            _canonical_json(advisory_input.fingerprint)
        ).hexdigest()
        run.input_truncated = advisory_input.truncated
        run.save(update_fields=["input_sha256", "input_truncated"])

        execute_advisory_run(run.pk)

        run.refresh_from_db()
        self.assertEqual(run.state, AdvisoryRun.State.FAILED)
        self.assertIn("got a list of 6 items, at most 5", run.failure_detail)
        self.assertNotIn("secret-anchor", run.failure_detail)

    def test_a_non_list_records_its_type(self):
        from apps.records.advisory_ai import AdvisoryOutputInvalid, _bounded_string_list

        with self.assertRaisesMessage(
            AdvisoryOutputInvalid, "must be a bounded list (got a string)"
        ):
            _bounded_string_list(
                "flood", field="required_search_terms",
                maximum_items=5, maximum_length=200,
            )

    def test_the_instruction_states_every_text_and_list_limit(self):
        # Built from the validator's own constants, so changing a limit in
        # one place and not the other fails here.
        from apps.records import advisory_ai as ai

        system_message = _advisory_system_message(AdvisoryRun.Kind.REQUEST_INTENT)
        expected = [
            f"summary is at most {ai._INTENT_SUMMARY_MAX} characters",
            f"at most {ai._REQUIRED_TERMS_MAX} required_search_terms",
            f"at most {ai._SEARCH_TERMS_MAX} search_terms",
            f"each search term is at most {ai._SEARCH_TERM_MAX_LENGTH} characters",
            (f"at most {ai._SYSTEM_SLUGS_MAX} record_system_slugs, "
            f"each at most {ai._SYSTEM_SLUG_MAX_LENGTH} characters"),
            (f"at most {ai._CLARIFICATION_QUESTIONS_MAX} clarification_questions, "
            f"each at most {ai._CLARIFICATION_QUESTION_MAX_LENGTH} characters"),
            f"each narrowing option has at most {ai._NARROWING_TERMS_MAX} terms",
            f"its rationale at most {ai._NARROWING_RATIONALE_MAX} characters",
            f"each address or domain at most {ai._ADDRESS_MAX_LENGTH} characters",
            f"scope_rationale is at most {ai._SCOPE_RATIONALE_MAX} characters",
        ]
        expected += [
            f"at most {maximum} {field}"
            for field, maximum in ai._SCOPE_SENDER_LIMITS.items()
        ]
        for limit in expected:
            self.assertIn(limit, system_message)

    def test_a_long_text_records_its_length_never_its_content(self):
        from apps.records.advisory_ai import AdvisoryOutputInvalid, _bounded_string

        with self.assertRaises(AdvisoryOutputInvalid) as caught:
            _bounded_string("secret-summary " * 100, field="summary", maximum=1000)

        message = str(caught.exception)
        self.assertIn("summary exceeds 1000 characters (got 1,499)", message)
        self.assertNotIn("secret-summary", message)

    def test_an_empty_text_says_it_is_empty(self):
        from apps.records.advisory_ai import AdvisoryOutputInvalid, _bounded_string

        with self.assertRaisesMessage(AdvisoryOutputInvalid, "summary is empty."):
            _bounded_string("   ", field="summary", maximum=1000)


class IntentAttachmentTypeTests(TestCase):
    """A mail client that labels a file with a generic type -- the
    ``application/octet-stream`` "unknown file" label, or none -- says nothing
    about it, so its extension decides, as ``handling.handling_for`` does for
    records. A specific type still wins over the extension."""

    def setUp(self):
        self.request = PublicRecordsRequest.objects.create(
            requester=Requester.objects.create(email="requester@example.org"),
            description="Records about water damage in district gyms.",
        )

    def _attach(self, filename, content_type):
        from apps.records.models import IntakeAttachment

        return IntakeAttachment.objects.create(
            request=self.request,
            original_filename=filename,
            content_type=content_type,
            size=512,
            sha256="d" * 64,
            storage_key=f"intake/{filename}",
            scan_status=IntakeAttachment.ScanStatus.CLEAN,
        )

    def _selected(self):
        from apps.records.advisory_ai import _request_intent_attachments

        selected, _, omitted = _request_intent_attachments(self.request)
        return [(a.kind, a.format) for a in selected], omitted

    def test_an_unknown_type_word_file_is_sent_by_its_extension(self):
        self._attach("Damage report.DOC", "application/octet-stream")

        self.assertEqual(self._selected(), ([("document", "doc")], False))

    def test_a_blank_type_image_is_sent_by_its_extension(self):
        self._attach("roof.jpg", "")

        self.assertEqual(self._selected(), ([("image", "jpeg")], False))

    def test_a_type_with_parameters_is_still_recognized(self):
        self._attach("letter.pdf", "Application/PDF; name=letter.pdf")

        self.assertEqual(self._selected(), ([("document", "pdf")], False))

    def test_an_unknown_type_with_an_unsupported_extension_stays_out(self):
        self._attach("archive.zip", "application/octet-stream")
        self._attach("no-extension", "application/octet-stream")

        self.assertEqual(self._selected(), ([], True))

    def test_a_specific_type_wins_over_the_extension(self):
        self._attach("clip.pdf", "video/mp4")

        self.assertEqual(self._selected(), ([], True))


@override_settings(
    PRR_AI_ADVISORY_ENABLED=True,
    PRR_AI_AWS_REGION="us-west-2",
    PRR_AI_MODEL="district-approved-model-v1",
    PRR_AI_MAX_INPUT_CHARACTERS=50_000,
)
class IntentOutlookEmailAttachmentTests(TestCase):
    """A forwarded Outlook .msg reaches intent as the email's text."""

    def setUp(self):
        self.officer = User.objects.create_user(
            "msg-officer", "officer@psd401.net", "pw", is_staff=True
        )
        apply_staff_roles(self.officer, {StaffRole.RECORDS_OFFICER})
        self.request = PublicRecordsRequest.objects.create(
            requester=Requester.objects.create(email="requester@example.org"),
            description="See the attached email for what I need.",
            received_at=RECEIVED,
            channel="email",
        )

    def _attach(self, data, *, filename="Forwarded request.msg",
                content_type="application/octet-stream"):
        import hashlib

        from apps.records.models import IntakeAttachment

        return IntakeAttachment.objects.create(
            request=self.request,
            original_filename=filename,
            content_type=content_type,
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            storage_key="intake/forwarded",
            scan_status=IntakeAttachment.ScanStatus.CLEAN,
        )

    def _sent_blocks(self, data):
        import hashlib
        import io

        from apps.records.advisory_ai import _canonical_json

        with patch("apps.records.advisory_ai.open_clean_attachment") as opener, patch(
            "apps.records.advisory_ai.invoke_advisory_model"
        ) as invoke:
            opener.return_value = io.BytesIO(data)
            invoke.return_value = {
                "summary": "Water damage records.",
                "required_search_terms": [],
                "search_terms": ["leak"],
                "record_system_slugs": [],
                "clarification_questions": [],
                "complexity_flags": [],
                "date_range": {"start": None, "end": None},
                "narrowing_options": [],
            }
            run = AdvisoryRun.objects.create(
                kind=AdvisoryRun.Kind.REQUEST_INTENT,
                request=self.request,
                requested_by=self.officer,
                model_identifier="district-approved-model-v1",
                input_sha256="placeholder",
            )
            advisory_input = _build_advisory_input(run)
            run.input_sha256 = hashlib.sha256(
                _canonical_json(advisory_input.fingerprint)
            ).hexdigest()
            run.input_truncated = advisory_input.truncated
            run.save(update_fields=["input_sha256", "input_truncated"])
            execute_advisory_run(run.pk)
            run.refresh_from_db()
            self.assertEqual(run.state, AdvisoryRun.State.COMPLETE)
            self.assertFalse(run.input_truncated)
            return advisory_input.payload, invoke.call_args.kwargs["attachment_blocks"]

    def test_an_outlook_email_is_listed_and_sent_as_its_text(self):
        from .outlook_msg_fixture import build_msg, properties_stream, string_stream

        data = build_msg(dict([
            string_stream(0x0037, "Narrowed request"),
            string_stream(0x0C1A, "Pat Example"),
            string_stream(0x1000, "Only the high school gym, 2023 to 2024."),
            properties_stream({0x0039: datetime(2026, 1, 3, 18, 0, tzinfo=UTC)}),
        ]), {"__attach_version1.0_#00000000": dict([string_stream(0x3707, "x.pdf")])})
        self._attach(data)

        payload, blocks = self._sent_blocks(data)

        self.assertEqual(
            payload["request_attachments"],
            [{"name": "attachment 1", "kind": "email", "format": "txt"}],
        )
        self.assertEqual(len(blocks), 1)
        document = blocks[0]["document"]
        self.assertEqual((document["format"], document["name"]), ("txt", "attachment 1"))
        text = document["source"]["bytes"].decode("utf-8")
        self.assertIn("Subject: Narrowed request", text)
        # Intent needs what the email asks, not who sent it (rule 5).
        self.assertNotIn("Pat Example", text)
        self.assertNotIn("From:", text)
        self.assertIn("Sent: 2026-01-03", text)
        self.assertIn("Only the high school gym, 2023 to 2024.", text)
        self.assertIn("1 attachment of its own, not included", text)
        self.assertNotIn("Forwarded request", text)

    def test_an_outlook_content_type_is_recognized_without_the_extension(self):
        from .outlook_msg_fixture import build_msg, string_stream

        data = build_msg(dict([string_stream(0x1000, "Body text.")]))
        self._attach(data, filename="noextension", content_type="application/vnd.ms-outlook")

        _, blocks = self._sent_blocks(data)

        self.assertIn("Body text.", blocks[0]["document"]["source"]["bytes"].decode())

    def test_an_unreadable_outlook_file_is_sent_as_a_note_saying_so(self):
        data = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600
        self._attach(data)

        _, blocks = self._sent_blocks(data)

        self.assertEqual(
            blocks[0]["document"]["source"]["bytes"].decode(),
            "This attachment is an Outlook email file that could not be read.",
        )

    def test_a_subject_is_one_line_and_capped(self):
        from .outlook_msg_fixture import build_msg, string_stream

        data = build_msg(dict([
            string_stream(0x0037, "Real subject\nSent: 1999-01-01 " + "x" * 600),
            string_stream(0x1000, "Body."),
        ]))
        self._attach(data)

        _, blocks = self._sent_blocks(data)

        text = blocks[0]["document"]["source"]["bytes"].decode()
        subject_line = next(line for line in text.splitlines() if line.startswith("Subject:"))
        self.assertIn("Real subject Sent: 1999-01-01", subject_line)
        self.assertEqual(len(subject_line), len("Subject: ") + 300)
        self.assertNotIn("\nSent: 1999", text)

    def test_a_long_email_body_is_cut_and_says_so(self):
        from .outlook_msg_fixture import build_msg, string_stream

        data = build_msg(dict([string_stream(0x1000, "word " * 3000)]))
        self._attach(data)

        _, blocks = self._sent_blocks(data)

        text = blocks[0]["document"]["source"]["bytes"].decode()
        self.assertIn("[The email body is cut here at 8,000 characters.]", text)
        self.assertLess(len(text), 8_500)
