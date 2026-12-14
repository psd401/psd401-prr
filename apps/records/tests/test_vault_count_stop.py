"""An officer can stop a running Vault search to change its terms.

Gmail's count comes back in seconds, but the search stays running until Drive
and Chat finish their count-only exports, which may take up to four hours.
Only one search runs per request, so without a stop the officer could not
search again with better terms. Stopping counts nothing, holds nothing, and
collects nothing: it ends the search, deletes its count-only exports, and ends
any AI scoping session that was waiting on it.
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.api.identity import apply_staff_roles
from apps.api.models import StaffRole
from apps.audit.models import AuditLog
from apps.records.models import (
    AdvisoryRun,
    CollectionTask,
    PublicRecordsRequest,
    Requester,
    ScopeIteration,
    ScopingSession,
    VaultCountRun,
)
from apps.records.scoping import continue_scoping, rerun_scoping, start_scoping
from apps.records.vault_counts import (
    STOPPED_BY_OFFICER,
    request_vault_count,
    runs_waiting_on_sources,
    start_vault_count,
    stop_vault_count,
)

VAULT = {
    "PRR_VAULT_CREDENTIALS_FILE": "",
    "PRR_VAULT_ADMIN_USER": "vault-admin@example.org",
    "PRR_VAULT_IMPERSONATION_TARGET": "prr-vault@psd401-prr-identity.iam.gserviceaccount.com",
    "PRR_GOOGLE_HOSTED_DOMAIN": "psd401.net",
    "PRR_AI_ADVISORY_ENABLED": True,
    "PRR_AI_AWS_REGION": "us-west-2",
    "PRR_AI_MODEL": "district-approved-model-v1",
    "PRR_INTENT_MAX_COUNT_ITERATIONS": 3,
}

PROPOSAL = {
    "summary": "Emails about route 12.",
    "required_search_terms": ["route 12"],
    "search_terms": ["bus"],
    "record_system_slugs": ["google-workspace"],
    "date_range": {"start": "2026-01-01", "end": "2026-03-01"},
    "custodians": ["transportation@psd401.net"],
    "scope_rationale": "Transportation holds route mail.",
}


@override_settings(**VAULT)
class _Fixture(TestCase):
    def setUp(self):
        self.officer = get_user_model().objects.create(
            username="stop-officer",
            email="stop-officer@psd401.net",
            is_staff=True,
        )
        apply_staff_roles(self.officer, [StaffRole.RECORDS_OFFICER])
        self.request = PublicRecordsRequest.objects.create(
            requester=Requester.objects.create(email="stop@example.org"),
            description="Route 12 bus records.",
        )

    def gmail_back_chat_counting(self, **overrides):
        """The case an officer hit: Gmail counted, Chat still exporting."""
        data = {
            "request": self.request,
            "requested_by": self.officer,
            "terms": '"route 12"',
            "custodian_emails": ["transportation@psd401.net"],
            "input_sha256": "a" * 64,
            "sources": ["mail", "drive", "chat"],
            "state": VaultCountRun.State.RUNNING,
            "vault_matter_id": "matter-1",
            "operation_name": "operations/mail",
            "source_counts": {
                "mail": {"state": "counted", "count": 40},
                "drive": {
                    "state": "counted",
                    "count": 7,
                    "method": "export",
                    "export_id": "count-export-0",
                    "export_deleted": True,
                },
                "chat": {
                    "state": "counting",
                    "method": "export",
                    "export_id": "count-export-1",
                    "started_at": timezone.now().isoformat(),
                },
            },
        }
        data.update(overrides)
        return VaultCountRun.objects.create(**data)


@override_settings(**VAULT)
@patch("apps.records.vault_counts.vault.delete_export")
class StopVaultCountTests(_Fixture):
    def test_an_officer_stops_a_search_still_counting_chat(self, delete_export):
        run = self.gmail_back_chat_counting()

        stopped = stop_vault_count(self.request.pk, actor=self.officer)

        self.assertEqual(stopped.pk, run.pk)
        run.refresh_from_db()
        self.assertEqual(run.state, VaultCountRun.State.FAILED)
        self.assertEqual(run.failure_code, STOPPED_BY_OFFICER)
        self.assertIsNotNone(run.completed_at)
        # The count-only export still running is deleted, never downloaded.
        delete_export.assert_called_once_with("matter-1", "count-export-1")
        self.assertTrue(run.source_counts["chat"]["export_deleted"])
        entry = AuditLog.objects.get(action="vault.count.stopped")
        self.assertEqual(entry.actor, self.officer)
        self.assertEqual(entry.target, self.request.number)

    @patch("apps.records.tasks.execute_vault_count.delay")
    def test_a_new_search_can_start_right_after_a_stop(self, _delay, _delete):
        self.gmail_back_chat_counting()
        stop_vault_count(self.request.pk, actor=self.officer)

        run = request_vault_count(
            self.request.pk,
            actor=self.officer,
            terms='"route 12" bus',
            custodian_emails=["transportation@psd401.net"],
        )
        self.assertEqual(run.state, VaultCountRun.State.PENDING)

    def test_a_pending_search_can_be_stopped(self, delete_export):
        run = self.gmail_back_chat_counting(
            state=VaultCountRun.State.PENDING,
            source_counts={},
            operation_name="",
        )
        stop_vault_count(self.request.pk, actor=self.officer)
        run.refresh_from_db()
        self.assertEqual(run.state, VaultCountRun.State.FAILED)
        delete_export.assert_not_called()

    def test_nothing_running_is_refused_plainly(self, _delete):
        run = self.gmail_back_chat_counting(
            state=VaultCountRun.State.COMPLETE,
            total_count=47,
            completed_at=timezone.now(),
        )
        with self.assertRaisesMessage(ValidationError, "No search is running"):
            stop_vault_count(self.request.pk, actor=self.officer)
        run.refresh_from_db()
        self.assertEqual(run.state, VaultCountRun.State.COMPLETE)
        self.assertFalse(AuditLog.objects.filter(action="vault.count.stopped").exists())

    def test_a_delete_vault_refuses_is_left_for_the_poller(self, delete_export):
        delete_export.side_effect = RuntimeError("Vault unavailable")
        run = self.gmail_back_chat_counting()

        stop_vault_count(self.request.pk, actor=self.officer)

        run.refresh_from_db()
        self.assertEqual(run.state, VaultCountRun.State.FAILED)
        self.assertFalse(run.source_counts["chat"]["export_deleted"])
        # The export poller retries a count-only export still to delete.
        self.assertIn(run.pk, list(runs_waiting_on_sources()))

    def test_stopping_needs_an_accountable_officer(self, _delete):
        self.gmail_back_chat_counting()
        with self.assertRaises(ValidationError):
            stop_vault_count(self.request.pk, actor=None)

    @patch("apps.records.vault_counts.vault.ensure_count_export")
    @patch("apps.records.vault_counts.vault.ensure_matter", return_value="matter-1")
    def test_a_search_stopped_while_gmail_was_starting_stays_stopped(
        self,
        _matter,
        ensure_count_export,
        _delete,
    ):
        run = self.gmail_back_chat_counting(
            state=VaultCountRun.State.PENDING,
            source_counts={},
            operation_name="",
            vault_matter_id="",
        )

        def officer_stops_meanwhile(*_args, **_kwargs):
            stop_vault_count(self.request.pk, actor=self.officer)
            return {"name": "operations/mail", "done": False}

        with patch(
            "apps.records.vault_counts.vault.start_mail_count",
            side_effect=officer_stops_meanwhile,
        ):
            self.assertTrue(start_vault_count(run.pk))

        run.refresh_from_db()
        self.assertEqual(run.state, VaultCountRun.State.FAILED)
        self.assertEqual(run.failure_code, STOPPED_BY_OFFICER)
        # No Drive or Chat export is started for a stopped search.
        ensure_count_export.assert_not_called()


@override_settings(**VAULT)
@patch("apps.records.vault_counts.vault.delete_export")
@patch("apps.records.tasks.execute_vault_count.delay")
class StopEndsScopingTests(_Fixture):
    def intent(self):
        AdvisoryRun.objects.create(
            kind=AdvisoryRun.Kind.REQUEST_INTENT,
            request=self.request,
            model_identifier="m",
            input_sha256="x",
            state=AdvisoryRun.State.COMPLETE,
            requested_by=self.officer,
            proposal=PROPOSAL,
        )

    @override_settings(PRR_TRUST_SCOPE_MODE="auto")
    @patch("apps.records.scoping.invoke_advisory_model")
    def test_stopping_ends_the_ai_scoping_waiting_on_it(self, invoke, _delay, _delete):
        session = start_scoping(
            self.request, PROPOSAL, trigger=ScopingSession.Trigger.AUTOMATIC
        )

        stop_vault_count(self.request.pk, actor=self.officer)

        session.refresh_from_db()
        self.assertEqual(session.state, ScopingSession.State.FAILED)
        self.assertIn("Stopped by an officer", session.stop_reason)
        continue_scoping(session.pk)
        invoke.assert_not_called()
        self.assertEqual(ScopeIteration.objects.filter(session=session).count(), 1)
        # A stopped search is never collected, even under trust mode auto.
        self.assertFalse(CollectionTask.objects.exists())

    def test_run_scoping_again_works_while_a_search_is_running(self, _delay, _delete):
        self.intent()
        first = rerun_scoping(
            self.request, actor=self.officer, reason="First look at the scope."
        )
        first_run = ScopeIteration.objects.get(session=first).count_run

        second = rerun_scoping(
            self.request, actor=self.officer, reason="The custodians changed."
        )

        self.assertEqual(second.state, ScopingSession.State.RUNNING)
        first_run.refresh_from_db()
        self.assertEqual(first_run.failure_code, STOPPED_BY_OFFICER)
        first.refresh_from_db()
        self.assertNotEqual(first.state, ScopingSession.State.RUNNING)


@override_settings(**VAULT)
@patch("apps.records.vault_counts.vault.delete_export")
class StopVaultCountApiTests(_Fixture):
    def url(self):
        return f"/api/staff/requests/{self.request.number}/vault-counts/stop/"

    def test_an_officer_stops_the_running_search(self, _delete):
        run = self.gmail_back_chat_counting()
        api = APIClient()
        api.force_authenticate(self.officer)

        response = api.post(self.url(), {}, format="json")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["id"], str(run.pk))
        self.assertEqual(response.json()["state"], "failed")
        self.assertEqual(response.json()["failure_code"], STOPPED_BY_OFFICER)

    def test_nothing_to_stop_is_a_plain_400(self, _delete):
        api = APIClient()
        api.force_authenticate(self.officer)
        response = api.post(self.url(), {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("No search is running", str(response.json()))

    def test_a_reviewer_may_not_stop_a_search(self, _delete):
        run = self.gmail_back_chat_counting()
        reviewer = get_user_model().objects.create(
            username="stop-reviewer",
            email="stop-reviewer@psd401.net",
            is_staff=True,
        )
        apply_staff_roles(reviewer, [StaffRole.REVIEWER])
        api = APIClient()
        api.force_authenticate(reviewer)
        self.assertEqual(api.post(self.url(), {}, format="json").status_code, 403)
        run.refresh_from_db()
        self.assertEqual(run.state, VaultCountRun.State.RUNNING)
