"""Group acceptance of redaction proposals with a sampled check (issue #40).

Pending proposals on a case are grouped by exemption and pattern. Accepting
a group follows the same sampled-QA rule as record batches: every sampled
proposal must be accepted before the rest are, and each acceptance is its own
create_redaction with its own exemption citation (rule 3), and one action
builds the redacted PDFs for every record that is ready.
"""

import hashlib
import shutil
import tempfile

import pymupdf as fitz
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.api import service_tokens
from apps.api.identity import apply_staff_roles
from apps.api.models import StaffRole
from apps.audit.models import AuditLog
from apps.records.advisory_ai import advisory_input_sha256
from apps.records.models import (
    AdvisoryRun,
    ExemptionCitation,
    PublicRecordsRequest,
    RecordItem,
    RedactionBatch,
    RedactionProposal,
    RedactionProposalDecision,
    Requester,
)
from apps.records.production import _artifact_for_item
from apps.records.redaction_batches import (
    MAX_SELECTED_PROPOSALS,
    build_ready_redacted_records,
    create_redaction_batch,
    decide_redaction_batch,
    decide_selected_proposals,
    group_proposals,
    pending_proposal_count,
    proposal_groups,
    records_with_redactions,
)
from apps.records.review import void_redaction
from apps.secure_files import _FilesystemObjectStore

STORE = tempfile.mkdtemp(prefix="prr-redaction-batches-")


def _pdf(text):
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_text((72, 96), text, fontsize=12)
    payload = document.tobytes()
    document.close()
    return payload


@override_settings(
    PRR_E2E_FILESYSTEM_OBJECT_STORE=STORE,
    PRR_TEST_FIXTURE_SEED_ENABLED=True,
    PRR_AI_ADVISORY_ENABLED=True,
    PRR_AI_AWS_REGION="us-west-2",
    PRR_AI_MODEL="district-approved-model-v1",
    PRR_AI_MAX_INPUT_CHARACTERS=50_000,
    PRR_TRUST_REDACTION_MODE="batch",
    PRR_TRUST_BATCH_SAMPLE_SIZE=2,
)
class RedactionBatchTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(STORE, ignore_errors=True)

    def setUp(self):
        self.reviewer = get_user_model().objects.create(
            username="redact-batch-reviewer", email="rbr@psd401.net", is_staff=True,
        )
        apply_staff_roles(self.reviewer, [StaffRole.REVIEWER])
        self.prr = PublicRecordsRequest.objects.create(
            requester=Requester.objects.create(email="redact@example.org"),
            description="Synthetic redaction request.",
        )
        self.phone = ExemptionCitation.objects.create(
            citation="RCW 42.56.250(4)", short_name="Employee personal phone",
        )
        self.ferpa = ExemptionCitation.objects.create(
            citation="FERPA 20 U.S.C. 1232g", short_name="Student PII",
            requires_second_review=True,
        )
        self._n = 0

    def _proposal(self, exemption, pattern):
        self._n += 1
        pdf = _pdf(f"Synthetic record {self._n}: call 555-0100 for details.")
        key = f"records/{self.prr.pk}/batch-{self._n}.pdf"
        _FilesystemObjectStore(STORE).put_object(
            Bucket=settings.OBJECT_STORE["bucket"], Key=key, Body=_bytes(pdf),
        )
        item = RecordItem.objects.create(
            request=self.prr,
            original_filename=f"batch-{self._n}.pdf",
            storage_key=key,
            content_length=len(pdf),
            content_type="application/pdf",
            sha256=hashlib.sha256(pdf).hexdigest(),
            review_state=RecordItem.ReviewState.RESPONSIVE,
            reviewed_by=self.reviewer,
        )
        run = AdvisoryRun(
            kind=AdvisoryRun.Kind.RECORD_REDACTIONS, request=self.prr, record_item=item,
            model_identifier="synthetic", input_sha256="", state=AdvisoryRun.State.COMPLETE,
            requested_by=self.reviewer,
        )
        run.input_sha256 = advisory_input_sha256(run)
        run.save()
        return RedactionProposal.objects.create(
            advisory_run=run, record_item=item, page_number=1,
            x0=0.1, y0=0.1, x1=0.4, y1=0.16, exemption=exemption, pattern=pattern,
            confidence=0.9, rationale="A personal phone number.",
            source_span_ids=["p1s1"], source_text_sha256="0" * 64,
        )

    def test_pending_proposals_are_grouped_by_exemption_and_pattern(self):
        for _ in range(3):
            self._proposal(self.phone, "phone")
        self._proposal(self.ferpa, "student_identifier")

        groups = {(g["exemption_id"], g["pattern"]): g for g in proposal_groups(self.prr)}

        self.assertEqual(groups[(self.phone.pk, "phone")]["pending"], 3)
        self.assertEqual(groups[(self.phone.pk, "phone")]["records"], 3)
        self.assertEqual(groups[(self.ferpa.pk, "student_identifier")]["pending"], 1)
        self.assertEqual(groups[(self.phone.pk, "phone")]["pattern_label"], "Phone number")

    def test_accepting_the_sample_accepts_the_group_one_redaction_each(self):
        proposals = [self._proposal(self.phone, "phone") for _ in range(4)]
        batch = create_redaction_batch(
            self.prr, exemption_id=self.phone.pk, pattern="phone", actor=self.reviewer,
        )
        self.assertEqual(len(batch.sample_ids), 2)
        self.assertFalse(RedactionProposalDecision.objects.exists())

        decided = decide_redaction_batch(
            batch.pk, actor=self.reviewer,
            judgments={pk: {"accept": True} for pk in batch.sample_ids},
        )

        self.assertEqual(decided.outcome, RedactionBatch.Outcome.APPLIED)
        self.assertEqual(decided.accepted_count, 4)
        for proposal in proposals:
            decision = RedactionProposalDecision.objects.get(proposal=proposal)
            self.assertEqual(decision.outcome, RedactionProposalDecision.Outcome.ACCEPTED)
            self.assertEqual(decision.redaction.exemption, self.phone)
            self.assertEqual(decision.decided_by, self.reviewer)
        self.assertEqual(proposal_groups(self.prr), [])
        self.assertTrue(AuditLog.objects.filter(action="redaction.batch_decided").exists())

    def test_one_rejection_blocks_the_group_and_keeps_the_sample_decisions(self):
        for _ in range(4):
            self._proposal(self.phone, "phone")
        batch = create_redaction_batch(
            self.prr, exemption_id=self.phone.pk, pattern="phone", actor=self.reviewer,
        )
        rejected, accepted = batch.sample_ids
        decided = decide_redaction_batch(
            batch.pk, actor=self.reviewer,
            judgments={
                accepted: {"accept": True},
                rejected: {"accept": False, "reason": "This is the district main line."},
            },
        )

        self.assertEqual(decided.outcome, RedactionBatch.Outcome.BLOCKED)
        self.assertEqual(RedactionProposalDecision.objects.count(), 2)
        self.assertEqual(
            RedactionProposalDecision.objects.get(proposal_id=rejected).outcome,
            RedactionProposalDecision.Outcome.REJECTED,
        )
        self.assertEqual(proposal_groups(self.prr)[0]["pending"], 2)
        # The sampled acceptance is a real redaction and is counted as one.
        self.assertEqual(decided.accepted_count, 1)
        self.assertEqual(
            AuditLog.objects.get(action="redaction.batch_decided").detail["accepted_count"], 1,
        )
        # Blocked means one at a time from here: the group cannot be re-batched.
        with self.assertRaises(ValidationError):
            create_redaction_batch(
                self.prr, exemption_id=self.phone.pk, pattern="phone", actor=self.reviewer,
            )

    def test_a_rejection_needs_a_reason_and_every_sample_needs_a_judgment(self):
        for _ in range(3):
            self._proposal(self.phone, "phone")
        batch = create_redaction_batch(
            self.prr, exemption_id=self.phone.pk, pattern="phone", actor=self.reviewer,
        )
        for judgments in (
            {batch.sample_ids[0]: {"accept": True}},
            {pk: {"accept": False, "reason": "no"} for pk in batch.sample_ids},
        ):
            with self.subTest(judgments=judgments), self.assertRaises(ValidationError):
                decide_redaction_batch(batch.pk, actor=self.reviewer, judgments=judgments)
        self.assertFalse(RedactionProposalDecision.objects.exists())

    def test_every_accepted_record_is_built_without_a_second_review(self):
        phone = [self._proposal(self.phone, "phone") for _ in range(2)]
        ferpa = [self._proposal(self.ferpa, "student_identifier") for _ in range(2)]
        for exemption, pattern in ((self.phone, "phone"), (self.ferpa, "student_identifier")):
            batch = create_redaction_batch(
                self.prr, exemption_id=exemption.pk, pattern=pattern, actor=self.reviewer,
            )
            decide_redaction_batch(
                batch.pk, actor=self.reviewer,
                judgments={pk: {"accept": True} for pk in batch.sample_ids},
            )
        result = build_ready_redacted_records(self.prr, actor=self.reviewer)

        self.assertEqual(result["built"], 4)
        self.assertNotIn("awaiting_second_review", result)
        for proposal in phone + ferpa:
            proposal.record_item.refresh_from_db()
            self.assertTrue(proposal.record_item.redacted_storage_key)
        # A second run builds nothing new.
        self.assertEqual(build_ready_redacted_records(self.prr, actor=self.reviewer)["built"], 0)

    def test_a_record_that_cannot_be_built_is_counted_and_the_rest_still_build(self):
        good = self._proposal(self.phone, "phone")
        bad = self._proposal(self.phone, "phone")
        batch = create_redaction_batch(
            self.prr, exemption_id=self.phone.pk, pattern="phone", actor=self.reviewer,
        )
        decide_redaction_batch(
            batch.pk, actor=self.reviewer,
            judgments={pk: {"accept": True} for pk in batch.sample_ids},
        )
        # The retained bytes no longer match the record's integrity facts.
        RecordItem.objects.filter(pk=bad.record_item_id).update(content_type="text/plain")

        result = build_ready_redacted_records(self.prr, actor=self.reviewer)

        self.assertEqual((result["built"], result["failed"]), (1, 1))
        [problem] = result["not_built"]
        self.assertEqual(
            (problem["id"], problem["original_filename"]),
            (str(bad.record_item_id), bad.record_item.original_filename),
        )
        self.assertIn("no reviewable rendition", problem["detail"])
        good.record_item.refresh_from_db()
        self.assertTrue(good.record_item.redacted_storage_key)
        self.assertEqual(
            AuditLog.objects.get(action="redaction.ready_records_built").detail["failed"], 1,
        )

    def test_a_record_with_nothing_to_redact_is_not_a_failed_build(self):
        redacted, untouched, undone = (self._proposal(self.phone, "phone") for _ in range(3))
        decide_selected_proposals(
            self.prr, proposal_ids=[redacted.pk, undone.pk], accept=True, actor=self.reviewer,
        )
        void_redaction(
            undone.decision.redaction.pk, actor=self.reviewer, reason="Not a personal number.",
        )

        result = build_ready_redacted_records(self.prr, actor=self.reviewer)

        self.assertEqual(
            result, {"built": 1, "already_current": 0, "failed": 0, "not_built": []},
        )
        self.assertEqual(records_with_redactions(self.prr).count(), 1)
        # A record that needed no redaction ships as its original.
        untouched.record_item.reviewed_at = timezone.now()
        artifact, _ = _artifact_for_item(untouched.record_item, 1)
        self.assertEqual((artifact["included"], artifact["artifact"]), (True, "original"))

    @override_settings(PRR_TRUST_REDACTION_MODE="suggest")
    def test_suggest_mode_allows_no_group_acceptance(self):
        self._proposal(self.phone, "phone")
        with self.assertRaises(ValidationError):
            create_redaction_batch(
                self.prr, exemption_id=self.phone.pk, pattern="phone", actor=self.reviewer,
            )

    def test_a_group_lists_every_pending_proposal_in_it_and_nothing_else(self):
        wanted = [self._proposal(self.phone, "phone") for _ in range(3)]
        self._proposal(self.ferpa, "phone")
        self._proposal(self.phone, "email")

        rows, total = group_proposals(self.prr, exemption_id=self.phone.pk, pattern="phone", limit=100)

        self.assertEqual(total, proposal_groups(self.prr)[0]["pending"])
        self.assertCountEqual([row.pk for row in rows], [p.pk for p in wanted])
        rows, total = group_proposals(self.prr, exemption_id=self.phone.pk, pattern="phone", limit=2)
        self.assertEqual((len(rows), total), (2, 3))

    @override_settings(PRR_TRUST_REDACTION_MODE="suggest")
    def test_selected_proposals_are_accepted_together_one_redaction_each(self):
        chosen = [self._proposal(self.phone, "phone") for _ in range(2)]
        left = self._proposal(self.phone, "phone")

        result = decide_selected_proposals(
            self.prr, proposal_ids=[p.pk for p in chosen], accept=True, actor=self.reviewer,
        )

        self.assertEqual((result["decided"], result["not_decided"]), (2, []))
        for proposal in chosen:
            redaction = RedactionProposalDecision.objects.get(proposal=proposal).redaction
            self.assertEqual(redaction.exemption, self.phone)
            self.assertEqual((redaction.x0, redaction.y1), (proposal.x0, proposal.y1))
            self.assertEqual(redaction.created_by, self.reviewer)
            # The model's rationale would print on the requester's exemption
            # log; only a note a person typed may.
            self.assertEqual(redaction.explanation, "")
        self.assertFalse(RedactionProposalDecision.objects.filter(proposal=left).exists())
        detail = AuditLog.objects.get(action="redaction.selection_decided").detail
        self.assertEqual((detail["outcome"], detail["decided"]), ("accepted", 2))

    def test_a_typed_note_goes_on_every_accepted_redaction(self):
        chosen = [self._proposal(self.phone, "phone") for _ in range(2)]
        decide_selected_proposals(
            self.prr, proposal_ids=[p.pk for p in chosen], accept=True,
            explanation="Personal phone number.", actor=self.reviewer,
        )
        self.assertEqual(
            {d.redaction.explanation for d in RedactionProposalDecision.objects.all()},
            {"Personal phone number."},
        )

    def test_selected_proposals_are_dismissed_together_with_one_reason(self):
        chosen = [self._proposal(self.phone, "phone") for _ in range(2)]
        ids = [p.pk for p in chosen]
        with self.assertRaises(ValidationError):
            decide_selected_proposals(
                self.prr, proposal_ids=ids, accept=False, reason="no", actor=self.reviewer,
            )
        self.assertFalse(RedactionProposalDecision.objects.exists())

        result = decide_selected_proposals(
            self.prr, proposal_ids=ids, accept=False,
            reason="These are the district main line.", actor=self.reviewer,
        )

        self.assertEqual(result["decided"], 2)
        for decision in RedactionProposalDecision.objects.all():
            self.assertEqual(decision.outcome, RedactionProposalDecision.Outcome.REJECTED)
            self.assertEqual(decision.reason, "These are the district main line.")
            self.assertIsNone(decision.redaction)

    def test_a_selected_proposal_that_cannot_be_decided_is_named_and_the_rest_go_through(self):
        good, decided, changed = (self._proposal(self.phone, "phone") for _ in range(3))
        decide_selected_proposals(
            self.prr, proposal_ids=[decided.pk], accept=True, actor=self.reviewer,
        )
        AdvisoryRun.objects.filter(pk=changed.advisory_run_id).update(input_sha256="f" * 64)

        result = decide_selected_proposals(
            self.prr, proposal_ids=[decided.pk, changed.pk, good.pk], accept=True,
            actor=self.reviewer,
        )

        self.assertEqual(result["decided"], 1)
        reasons = {row["id"]: row["detail"] for row in result["not_decided"]}
        self.assertEqual(set(reasons), {str(decided.pk), str(changed.pk)})
        self.assertIn("taxonomy changed", reasons[str(changed.pk)])

    def test_a_selection_is_bounded_and_stays_on_its_own_case(self):
        mine = self._proposal(self.phone, "phone")
        other = PublicRecordsRequest.objects.create(
            requester=self.prr.requester, description="Another synthetic request.",
        )
        for request, ids in (
            (other, [mine.pk]), (self.prr, []), (self.prr, [mine.pk] * (MAX_SELECTED_PROPOSALS + 1)),
        ):
            with self.subTest(request=request.number, n=len(ids)), self.assertRaises(ValidationError):
                decide_selected_proposals(request, proposal_ids=ids, accept=True, actor=self.reviewer)
        self.assertFalse(RedactionProposalDecision.objects.exists())

    def test_deciding_a_selection_needs_a_reviewer(self):
        proposal = self._proposal(self.phone, "phone")
        outsider = get_user_model().objects.create(username="not-a-reviewer", is_staff=True)
        apply_staff_roles(outsider, [StaffRole.LIAISON])
        with self.assertRaises(ValidationError):
            decide_selected_proposals(
                self.prr, proposal_ids=[proposal.pk], accept=True, actor=outsider,
            )

    def test_proposals_a_newer_analysis_replaced_are_no_longer_pending(self):
        old = self._proposal(self.phone, "phone")
        run = AdvisoryRun.objects.get(pk=old.advisory_run_id)
        newer = AdvisoryRun.objects.create(
            kind=run.kind, request=run.request, record_item=run.record_item,
            model_identifier="synthetic", input_sha256=run.input_sha256,
            state=AdvisoryRun.State.FAILED, requested_by=self.reviewer,
        )
        # A run that produced nothing replaces nothing.
        self.assertEqual(pending_proposal_count(self.prr), 1)

        AdvisoryRun.objects.filter(pk=newer.pk).update(state=AdvisoryRun.State.COMPLETE)

        # Accepting both sets would redact the same line twice.
        self.assertEqual(pending_proposal_count(self.prr), 0)
        self.assertEqual(
            decide_selected_proposals(
                self.prr, proposal_ids=[old.pk], accept=True, actor=self.reviewer,
            )["decided"], 0,
        )


class RedactionBatchApiTests(RedactionBatchTests):
    def test_a_reviewer_lists_a_group_and_decides_a_selection_through_the_api(self):
        from rest_framework.test import APIClient

        api = APIClient()
        api.force_authenticate(self.reviewer)
        for _ in range(3):
            self._proposal(self.phone, "phone")
        group = {"request": self.prr.number, "exemption_id": self.phone.pk, "pattern": "phone"}

        listed = api.get("/api/staff/redaction-batches/proposals/", group)
        self.assertEqual(listed.status_code, 200, listed.content)
        self.assertEqual(listed.json()["total"], 3)
        self.assertEqual(
            (listed.json()["exemption_citation"], listed.json()["pattern_label"]),
            ("RCW 42.56.250(4)", "Phone number"),
        )
        first, second, third = listed.json()["proposals"]
        self.assertEqual(
            (first["page_number"], first["x0"], first["rationale"], first["original_filename"]),
            (1, 0.1, "A personal phone number.", "batch-1.pdf"),
        )
        self.assertEqual(
            api.get("/api/staff/redaction-batches/proposals/", {**group, "pattern": "nope"}).status_code,
            400,
        )

        accepted = api.post(
            "/api/staff/redaction-batches/decide-selected/",
            {"request": self.prr.number, "proposal_ids": [first["id"], second["id"]], "accept": True},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.content)
        self.assertEqual(accepted.json(), {"decided": 2, "not_decided": []})
        refused = api.post(
            "/api/staff/redaction-batches/decide-selected/",
            {"request": self.prr.number, "proposal_ids": [third["id"]], "accept": False},
            format="json",
        )
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(api.get("/api/staff/redaction-batches/proposals/", group).json()["total"], 1)

    def test_a_reviewer_groups_accepts_and_builds_through_the_api(self):
        from rest_framework.test import APIClient

        api = APIClient()
        api.force_authenticate(self.reviewer)
        for _ in range(3):
            self._proposal(self.phone, "phone")

        groups = api.get("/api/staff/redaction-batches/groups/", {"request": self.prr.number})
        self.assertEqual(groups.status_code, 200, groups.content)
        self.assertEqual(groups.json()["mode"], "batch")
        self.assertEqual(groups.json()["groups"][0]["pending"], 3)

        opened = api.post(
            "/api/staff/redaction-batches/",
            {"request": self.prr.number, "exemption_id": self.phone.pk, "pattern": "phone"},
            format="json",
        )
        self.assertEqual(opened.status_code, 201, opened.content)
        body = opened.json()
        self.assertEqual(len(body["samples"]), 2)
        self.assertEqual(body["samples"][0]["page_number"], 1)

        decided = api.post(
            f"/api/staff/redaction-batches/{body['id']}/decide/",
            {"judgments": {s["id"]: {"accept": True} for s in body["samples"]}},
            format="json",
        )
        self.assertEqual(decided.status_code, 200, decided.content)
        self.assertEqual(decided.json()["accepted_count"], 3)

        built = api.post(
            "/api/staff/redaction-batches/build/", {"request": self.prr.number}, format="json",
        )
        self.assertEqual(built.status_code, 200, built.content)
        self.assertEqual(built.json()["built"], 3)

    def test_token_callers_are_handed_off_for_every_decision_and_build(self):

        from rest_framework.test import APIClient

        self._proposal(self.phone, "phone")
        batch = create_redaction_batch(
            self.prr, exemption_id=self.phone.pk, pattern="phone", actor=self.reviewer,
        )
        token = service_tokens.issue(user=self.reviewer).plaintext
        for url, body in (
            (f"/api/staff/redaction-batches/{batch.pk}/decide/",
             {"judgments": {pk: {"accept": True} for pk in batch.sample_ids}}),
            ("/api/staff/redaction-batches/build/", {"request": self.prr.number}),
            ("/api/staff/redaction-batches/decide-selected/",
             {"request": self.prr.number, "proposal_ids": batch.sample_ids, "accept": True}),
        ):
            with self.subTest(url=url):
                response = APIClient().post(
                    url, body, format="json", HTTP_AUTHORIZATION=f"Token {token}",
                )
                self.assertEqual(response.status_code, 403, response.content)
                self.assertEqual(response.json()["code"], "human_approval_required")
        self.assertFalse(RedactionProposalDecision.objects.exists())


def _bytes(payload):
    import io

    return io.BytesIO(payload)
