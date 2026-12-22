"""Release approval on request: one officer asks, another approves, the asker sends.

Asking is optional. Once asked, that package is held until someone other than
the officer who asked approves the exact package they were shown. Approving
releases and sends nothing.
"""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import override_settings
from rest_framework.test import APIClient

from apps.api.identity import apply_staff_roles
from apps.api.models import StaffRole
from apps.audit.models import AuditLog
from apps.records.decision_batches import (
    approve_decision_batch,
    propose_decision_batch,
    reject_decision_batch,
)
from apps.records.fees import (
    activate_fee_schedule,
    assess_installment_fee,
    record_fee_payment,
)
from apps.records.installments import set_installment_items
from apps.records.models import DecisionBatch, FeePayment, FeeSchedule, RecordItem
from apps.records.production import release_installment, release_installment_with_notice
from apps.records.release_approvals import approvers_for, latest_request, reopen_package
from apps.records.release_package import build_release_package

from .test_release_package import _Fixture

SETTINGS = {
    "OBJECT_STORE": {"bucket": "records"},
    "PORTAL_BASE_URL": "https://prr.example.org",
    "PRR_STAFF_NOTIFICATIONS_ENABLED": True,
    "PRR_GMAIL_ENABLED": True,
    "PRR_CORRESPONDENCE_DEV_RECIPIENT_ALLOWLIST": [
        "asker@example.org", "approver@example.org", "second-approver@example.org",
    ],
}


@override_settings(**SETTINGS)
class ReleaseApprovalTests(_Fixture):
    def setUp(self):
        super().setUp()
        self.asker = self.officer
        get_user_model().objects.filter(pk=self.asker.pk).update(email="asker@example.org")
        self.asker.refresh_from_db()
        self.approver = self._officer("approver")
        self.second_approver = self._officer("second-approver")
        self.package = build_release_package(self.prr.number, actor=self.asker, _client=self.client_store)
        delivery = patch("apps.records.notifications.deliver_staff_notification.delay")
        self.sent = delivery.start()
        self.addCleanup(delivery.stop)

    def _officer(self, name, roles=(StaffRole.RECORDS_OFFICER,)):
        user = get_user_model().objects.create(username=name, email=f"{name}@example.org", is_staff=True)
        apply_staff_roles(user, set(roles))
        return user

    def _ask(self, actor=None, is_final=True):
        with self.captureOnCommitCallbacks(execute=True):
            return propose_decision_batch(
                DecisionBatch.Kind.RELEASE,
                {"installment_id": self.package.pk, "is_final": is_final},
                actor=actor or self.asker,
                evidence_summary="Two sets of minutes; that's everything.",
            )

    def _emails(self):
        return [call.args[0] for call in self.sent.call_args_list]

    def _release(self):
        return release_installment(self.package.pk, actor=self.asker)[0]

    def _client(self, user):
        client = APIClient()
        client.force_login(user)
        return client

    def test_a_release_nobody_asked_about_needs_no_approval(self):
        self.assertIsNotNone(self._release().released_at)

    def test_asking_emails_the_other_officers_and_holds_the_package(self):
        self._ask()

        (email,) = self._emails()
        self.assertEqual(email["recipients"], ["approver@example.org", "second-approver@example.org"])
        self.assertIn("https://prr.example.org/decisions", email["body"])
        self.assertIn("that's everything", email["body"])
        self.assertIn("2 records", email["body"])
        with self.assertRaisesMessage(ValidationError, "waiting for approval"):
            self._release()

    def test_approval_lets_the_asker_release_and_releases_nothing_itself(self):
        batch = self._ask()
        with self.captureOnCommitCallbacks(execute=True):
            approve_decision_batch(batch.pk, actor=self.second_approver)

        self.package.refresh_from_db()
        self.assertIsNone(self.package.released_at)
        self.assertFalse(self.prr.correspondence.exists())
        email = self._emails()[-1]
        self.assertEqual(email["recipients"], ["asker@example.org"])
        self.assertIn("Release and send", email["body"])
        self.assertIsNotNone(self._release().released_at)

    def test_the_final_flag_released_must_be_the_one_approved(self):
        batch = self._ask(is_final=True)
        approve_decision_batch(batch.pk, actor=self.approver)

        with self.assertRaisesMessage(ValidationError, "approved as the final installment"):
            release_installment_with_notice(self.package.pk, actor=self.asker, is_final=False)
        self.package.refresh_from_db()
        self.assertIsNone(self.package.released_at)

    def test_nobody_answers_their_own_request(self):
        batch = self._ask()
        with self.assertRaisesMessage(ValidationError, "someone else"):
            approve_decision_batch(batch.pk, actor=self.asker)
        with self.assertRaisesMessage(ValidationError, "someone else"):
            reject_decision_batch(batch.pk, actor=self.asker, reason="Changed my mind.")

    @override_settings(PRR_RELEASE_APPROVERS=["Approver@example.org", "reviewer@example.org"])
    def test_named_approvers_are_the_only_ones_asked_and_must_be_officers(self):
        self._officer("reviewer", roles=(StaffRole.REVIEWER,))
        batch = self._ask()

        self.assertEqual(approvers_for(self.asker), [self.approver])
        self.assertEqual(self._emails()[0]["recipients"], ["approver@example.org"])
        with self.assertRaisesMessage(ValidationError, "not one of the release approvers"):
            approve_decision_batch(batch.pk, actor=self.second_approver)
        approve_decision_batch(batch.pk, actor=self.approver)

    @override_settings(PRR_RELEASE_APPROVERS=["asker@example.org"])
    def test_asking_is_refused_when_nobody_else_could_answer(self):
        with self.assertRaisesMessage(ValidationError, "Nobody else can approve"):
            self._ask()
        self._release()

    def test_a_package_is_asked_about_once_at_a_time(self):
        self._ask()
        with self.assertRaisesMessage(ValidationError, "already requested"):
            self._ask()

    def test_an_unbuilt_or_released_package_cannot_be_asked_about(self):
        reopen_package(self.package.pk, actor=self.asker)
        with self.assertRaisesMessage(ValidationError, "Build the package"):
            self._ask()
        build_release_package(self.prr.number, actor=self.asker, _client=self.client_store)
        self._release()
        with self.assertRaisesMessage(ValidationError, "already released"):
            self._ask()

    def test_sent_back_is_corrected_rebuilt_and_asked_again(self):
        batch = self._ask()
        with self.captureOnCommitCallbacks(execute=True):
            reject_decision_batch(batch.pk, actor=self.approver, reason="Leave out the second file.")
        self.assertIn("Leave out the second file.", self._emails()[-1]["body"])
        with self.assertRaisesMessage(ValidationError, "sent back"):
            self._release()

        reopen_package(self.package.pk, actor=self.asker)
        set_installment_items(self.package.pk, actor=self.asker, item_ids=[self.ready[0].pk])
        again = build_release_package(self.prr.number, actor=self.asker, _client=self.client_store)
        self.assertEqual(again.pk, self.package.pk)
        with self.assertRaisesMessage(ValidationError, "sent back"):
            self._release()

        second = self._ask()
        self.assertEqual(second.payload["record_item_ids"], [str(self.ready[0].pk)])
        approve_decision_batch(second.pk, actor=self.approver)
        self.assertIsNotNone(self._release().released_at)

    def test_a_package_changed_after_approval_needs_approval_again(self):
        approve_decision_batch(self._ask().pk, actor=self.approver)
        reopen_package(self.package.pk, actor=self.asker)
        set_installment_items(self.package.pk, actor=self.asker, item_ids=[self.ready[0].pk])
        build_release_package(self.prr.number, actor=self.asker, _client=self.client_store)

        with self.assertRaisesMessage(ValidationError, "changed after it was approved"):
            self._release()

    def test_a_record_changed_while_waiting_cannot_be_approved(self):
        batch = self._ask()
        RecordItem.objects.filter(pk=self.ready[0].pk).update(original_filename="renamed.pdf")
        with self.assertRaisesMessage(ValidationError, "changed after approval was requested"):
            approve_decision_batch(batch.pk, actor=self.approver)

    def test_a_package_cannot_be_reopened_while_waiting_or_after_release(self):
        batch = self._ask()
        with self.assertRaisesMessage(ValidationError, "waiting for approval"):
            reopen_package(self.package.pk, actor=self.asker)
        approve_decision_batch(batch.pk, actor=self.approver)
        self._release()
        with self.assertRaisesMessage(ValidationError, "released package"):
            reopen_package(self.package.pk, actor=self.asker)

    def test_a_package_with_an_assessed_or_paid_fee_cannot_be_changed(self):
        schedule = activate_fee_schedule(
            actor=self.asker, name="Adopted schedule", basis=FeeSchedule.Basis.STATUTORY_DEFAULT,
            effective_on=date(2026, 8, 1), counsel_approval_reference="Legal memo 1",
            adoption_reference="Policy 4040",
        )
        assess_installment_fee(
            self.package.pk, actor=self.asker, schedule_id=str(schedule.pk), photocopy_pages=20,
            reason="Twenty requested paper pages.",
        )
        with self.assertRaisesMessage(ValidationError, "A $3.00 fee was assessed"):
            reopen_package(self.package.pk, actor=self.asker)
        record_fee_payment(
            self.package.pk, actor=self.asker, amount=Decimal("3.00"), method=FeePayment.Method.CHECK,
            reference="Check 1001", received_on=date(2026, 8, 2),
        )
        with self.assertRaisesMessage(ValidationError, "fee payment is recorded"):
            reopen_package(self.package.pk, actor=self.asker)
        self.package.refresh_from_db()
        self.assertIsNotNone(self.package.package_prepared_at)

    def test_an_unpaid_fee_revised_to_zero_lets_the_package_change(self):
        schedule = activate_fee_schedule(
            actor=self.asker, name="Adopted schedule", basis=FeeSchedule.Basis.STATUTORY_DEFAULT,
            effective_on=date(2026, 8, 1), counsel_approval_reference="Legal memo 1",
            adoption_reference="Policy 4040",
        )
        for pages in (20, 0):
            assess_installment_fee(
                self.package.pk, actor=self.asker, schedule_id=str(schedule.pk),
                photocopy_pages=pages, reason="Pages in the package as it stands.",
            )
        self.assertIsNone(reopen_package(self.package.pk, actor=self.asker).package_prepared_at)

    def test_reopening_is_audited_with_the_package_it_dropped(self):
        digest = self.package.package_sha256
        reopen_package(self.package.pk, actor=self.asker)
        entry = AuditLog.objects.get(action="installment.package_reopened", target=self.prr.number)
        self.assertEqual(entry.detail["package_sha256"], digest)

    def test_the_queue_shows_a_request_only_to_people_who_can_answer_it(self):
        self._ask()
        url = "/api/staff/decision-batches/?state=proposed"
        self.assertEqual(self._client(self.approver).get(url).json()["count"], 1)
        self.assertEqual(self._client(self.asker).get(url).json()["count"], 0)
        with override_settings(PRR_RELEASE_APPROVERS=["second-approver@example.org"]):
            self.assertEqual(self._client(self.approver).get(url).json()["count"], 0)
            self.assertEqual(self._client(self.second_approver).get(url).json()["count"], 1)

    def test_the_release_tab_reads_the_approval_from_the_installment(self):
        url = f"/api/staff/installments/{self.package.pk}/"
        self.assertIsNone(self._client(self.asker).get(url).json()["release_approval"])
        batch = self._ask()
        waiting = self._client(self.asker).get(url).json()["release_approval"]
        self.assertEqual(waiting["state"], "waiting")
        self.assertEqual(waiting["waiting_on"], ["approver", "second-approver"])
        self.assertFalse(waiting["can_answer"])
        self.assertTrue(self._client(self.approver).get(url).json()["release_approval"]["can_answer"])

        response = self._client(self.approver).post(
            f"/api/staff/decision-batches/{batch.pk}/reject/", {"reason": "Wrong year of minutes."}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        answered = self._client(self.asker).get(url).json()["release_approval"]
        self.assertEqual((answered["state"], answered["decided_by"]), ("sent_back", "approver"))
        self.assertEqual(answered["reason"], "Wrong year of minutes.")

        reopened = self._client(self.asker).post(f"{url}reopen-package/")
        self.assertEqual(reopened.status_code, 200)
        self.assertFalse(reopened.json()["contents_locked"])
        self.assertEqual(self._client(self.asker).post(f"{url}reopen-package/").status_code, 400)

    def test_the_latest_request_is_the_one_that_counts(self):
        first = self._ask()
        reject_decision_batch(first.pk, actor=self.approver, reason="Not this one yet.")
        second = self._ask()
        self.assertEqual(latest_request(self.package), second)
