# ABOUTME: Directory lookup, suggested collection tasks, staff upload invitations,
# ABOUTME: the morning summary, and branded staff email (CIO requests, 2026-12-17).
import datetime as dt
import io
from email import policy
from email.parser import BytesParser
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.api.identity import apply_staff_roles
from apps.api.models import StaffRole
from apps.audit.models import AuditLog
from apps.correspondence import branded_email
from apps.integrations.gmail.client import SentMessage
from apps.records import (
    collection_suggestions,
    digest,
    directory,
    notifications,
    upload_invites,
)
from apps.records.models import (
    AdvisoryRun,
    CollectionSuggestion,
    CollectionTask,
    DistrictPerson,
    IntakeAttachment,
    MatterKind,
    PublicRecordsRequest,
    RecordItem,
    RecordSystem,
    RecordUploadInvite,
    Requester,
    RequestStatus,
    StatusEvent,
)
from apps.records.preview import PREVIEW_MAX_DPI, preview_dpi

DOMAIN = {"PRR_GOOGLE_HOSTED_DOMAIN": "psd401.net", "PORTAL_BASE_URL": "https://prr.example.test"}


def make_officer(username="officer"):
    user = get_user_model().objects.create_user(
        username, f"{username}@psd401.net", "pw", is_staff=True, first_name="Rae", last_name="Officer"
    )
    apply_staff_roles(user, [StaffRole.RECORDS_OFFICER])
    return user


def make_request(description="Emails between the principal and coach about tryouts.", **kwargs):
    kwargs.setdefault("status", RequestStatus.GATHERING)
    return PublicRecordsRequest.objects.create(
        requester=Requester.objects.create(email="requester@example.org"),
        description=description,
        **kwargs,
    )


def person(email, name, title="", department="", **kwargs):
    return DistrictPerson.objects.create(
        email=email, name=name, title=title, department=department, **kwargs
    )


@override_settings(**DOMAIN)
class DirectoryTests(TestCase):
    def setUp(self):
        person("custodian.alpha@psd401.net", "Custodian Alpha", "Principal", "School A")
        person("custodian.bravo@psd401.net", "Custodian Bravo", "Teacher")
        person("custodian.charlie@psd401.net", "Custodian Charlie", "Coach", "Athletics")
        person("charlie.delta@psd401.net", "Charlie Delta", "Custodian")

    def test_search_matches_every_word_across_name_title_and_department(self):
        self.assertEqual([p.email for p in directory.search("alpha school")], ["custodian.alpha@psd401.net"])
        self.assertEqual(len(directory.search("charlie")), 2)
        self.assertEqual(directory.search("   "), [])

    def test_inactive_people_are_not_offered(self):
        DistrictPerson.objects.filter(email="custodian.bravo@psd401.net").update(active=False)
        self.assertEqual(directory.search("bravo"), [])

    def test_a_full_name_resolves_to_exactly_one_account(self):
        resolution = directory.resolve_name("Ms. Custodian Alpha")
        self.assertTrue(resolution.resolved)
        self.assertEqual(resolution.email, "custodian.alpha@psd401.net")

    def test_an_ambiguous_name_is_left_for_a_person_with_candidates(self):
        resolution = directory.resolve_name("Charlie")
        self.assertFalse(resolution.resolved)
        self.assertEqual(set(resolution.candidates), {"custodian.charlie@psd401.net", "charlie.delta@psd401.net"})
        self.assertEqual(resolution.as_dict()["email"], "")

    def test_an_address_is_used_only_inside_the_district(self):
        self.assertEqual(directory.resolve_name("x@psd401.net").email, "x@psd401.net")
        self.assertFalse(directory.resolve_name("x@gmail.com").resolved)
        self.assertFalse(directory.resolve_name("Dr.").resolved)
        self.assertFalse(directory.resolve_name("").resolved)

    def test_resolve_names_drops_repeats(self):
        names = [r.name for r in directory.resolve_names(["Custodian Alpha", "custodian alpha", "", "Custodian Charlie"])]
        self.assertEqual(names, ["Custodian Alpha", "Custodian Charlie"])

    def test_sync_reads_google_and_retires_accounts_google_no_longer_lists(self):
        old = person("left@psd401.net", "Gone Person", source=DistrictPerson.Source.GOOGLE)
        service = MagicMock()
        service.users.return_value.list.return_value.execute.side_effect = [
            {
                "users": [
                    {"primaryEmail": "New.Person@psd401.net", "name": {"fullName": "New Person"},
                     "organizations": [{"title": "Clerk", "department": "Office", "primary": True}]},
                    {"primaryEmail": "suspended@psd401.net", "suspended": True},
                ],
                "nextPageToken": "2",
            },
            {"users": [{"primaryEmail": "outside@gmail.com", "name": {"fullName": "Outside"}}]},
        ]

        result = directory.sync_directory(_service=service)

        self.assertEqual(result["google"], 1)
        new = DistrictPerson.objects.get(email="new.person@psd401.net")
        self.assertEqual((new.title, new.department, new.source), ("Clerk", "Office", "google"))
        self.assertFalse(DistrictPerson.objects.filter(email="suspended@psd401.net").exists())
        old.refresh_from_db()
        self.assertFalse(old.active)
        self.assertTrue(AuditLog.objects.filter(action="directory.synced").exists())

    def test_sync_without_google_still_learns_known_people(self):
        make_officer("records.lead")
        RecordSystem.objects.create(slug="x", name="Transport files", custodian_title="Director",
                                    custodian_email="transport@psd401.net")
        result = directory.sync_directory()
        self.assertIsNone(result["google"])
        self.assertGreaterEqual(result["known"], 2)
        self.assertEqual(directory.search("transport")[0].email, "transport@psd401.net")
        self.assertEqual(directory.search("rae officer")[0].email, "records.lead@psd401.net")

    def test_a_google_failure_is_reported_and_known_people_still_sync(self):
        service = MagicMock()
        service.users.return_value.list.return_value.execute.side_effect = RuntimeError("403")
        result = directory.sync_directory(_service=service)
        self.assertTrue(result["error"])
        self.assertIsNone(result["google"])

    def _failing_sync(self, exc):
        service = MagicMock()
        service.users.return_value.list.return_value.execute.side_effect = exc
        return directory.sync_directory(_service=service)

    def test_a_refused_list_names_the_status_and_the_admin_role(self):
        from googleapiclient.errors import HttpError

        refused = HttpError(MagicMock(status=403, reason="Forbidden"), b'{"error": "secret detail"}')
        error = self._failing_sync(refused)["error"]
        self.assertIn("HTTP 403", error)
        self.assertIn("admin role", error)
        self.assertNotIn("secret detail", error)

    def test_a_refused_sign_in_names_the_token_creator_grant(self):
        from google.auth.exceptions import RefreshError

        error = self._failing_sync(RefreshError("Unable to acquire impersonated credentials secret"))["error"]
        self.assertIn("sign-in", error)
        self.assertNotIn("secret", error)

    def test_the_list_uses_the_admin_view_a_service_account_is_allowed(self):
        # A service account is not a domain member: viewType=domain_public is
        # refused with 403 before Google looks at its admin role.
        service = MagicMock()
        service.users.return_value.list.return_value.execute.return_value = {"users": []}
        directory.sync_directory(_service=service)
        kwargs = service.users.return_value.list.call_args.kwargs
        self.assertNotIn("viewType", kwargs)
        self.assertEqual(kwargs["domain"], "psd401.net")

    def test_an_empty_district_domain_is_named_and_google_is_not_called(self):
        service = MagicMock()
        with patch.object(directory, "_district_domain", return_value=""):
            error = directory.sync_directory(_service=service)["error"]
        self.assertIn("district domain", error)
        service.users.assert_not_called()

    def test_known_facts_fill_only_gaps_in_a_google_row(self):
        person("records.lead@psd401.net", "Google Name", source=DistrictPerson.Source.GOOGLE)
        make_officer("records.lead")
        directory.sync_directory()
        self.assertEqual(DistrictPerson.objects.get(email="records.lead@psd401.net").name, "Google Name")

    @override_settings(PRR_DIRECTORY_IMPERSONATION_TARGET="")
    def test_google_is_not_configured_without_a_reader_identity(self):
        self.assertFalse(directory.google_directory_configured())
        with self.assertRaises(directory.DirectoryUnavailable):
            directory._directory_service()


@override_settings(**DOMAIN, CELERY_TASK_ALWAYS_EAGER=True)
class CollectionSuggestionTests(TestCase):
    def setUp(self):
        self.officer = make_officer()
        self.system = RecordSystem.objects.create(
            slug="athletics-files", name="Athletics files", custodian_title="Athletic Director",
            custodian_email="ad@psd401.net", triage_keywords=["tryouts"], search_checklist="Look in the AD files.",
        )
        self.request = make_request()

    def test_keywords_make_one_suggestion_and_nothing_else(self):
        first = collection_suggestions.suggest_from_keywords(self.request, self.system)
        again = collection_suggestions.suggest_from_keywords(self.request, self.system)
        self.assertIsNotNone(first)
        self.assertIsNone(again)
        self.assertEqual(first.matched_keywords, ["tryouts"])
        self.assertFalse(CollectionTask.objects.exists())

    def test_the_ai_reading_suggests_only_non_google_systems(self):
        RecordSystem.objects.create(slug="google-workspace", name="Google",
                                    integration=RecordSystem.Integration.VAULT)
        made = collection_suggestions.suggest_from_intent(
            self.request.pk,
            {"summary": "Tryout emails.", "record_system_slugs": ["athletics-files", "google-workspace", 7]},
        )
        self.assertEqual([s.system.slug for s in made], ["athletics-files"])
        self.assertIn("Tryout emails.", made[0].reason)
        self.assertEqual(collection_suggestions.suggest_from_intent(self.request.pk, {"asks_for_records": False}), [])
        self.assertEqual(collection_suggestions.suggest_from_intent(self.request.pk, None), [])

    @patch("apps.records.notifications.notify_collection_task")
    def test_approval_opens_and_assigns_the_task(self, notify):
        assignee = get_user_model().objects.create_user("aide", "aide@psd401.net", "pw", is_staff=True)
        suggestion = collection_suggestions.suggest_from_keywords(self.request, self.system)

        with self.captureOnCommitCallbacks(execute=True):
            task = collection_suggestions.approve(
                suggestion.pk, actor=self.officer, assigned_to=assignee, due_date=dt.date(2027, 1, 8),
            )

        self.assertEqual(task.kind, CollectionTask.Kind.MANUAL)
        self.assertEqual(task.assigned_to, assignee)
        self.assertEqual(task.due_date, dt.date(2027, 1, 8))
        self.assertIn("Look in the AD files.", task.instructions)
        suggestion.refresh_from_db()
        self.assertEqual(suggestion.state, CollectionSuggestion.State.APPROVED)
        self.assertEqual(suggestion.task, task)
        self.assertEqual(suggestion.decided_by, self.officer)
        notify.assert_called_once_with(task)
        with self.assertRaises(ValidationError):
            collection_suggestions.approve(suggestion.pk, actor=self.officer)

    def test_only_a_records_officer_decides(self):
        clerk = get_user_model().objects.create_user("clerk", "clerk@psd401.net", "pw", is_staff=True)
        apply_staff_roles(clerk, [StaffRole.REVIEWER])
        suggestion = collection_suggestions.suggest_from_keywords(self.request, self.system)
        with self.assertRaises(PermissionDenied):
            collection_suggestions.approve(suggestion.pk, actor=clerk)
        with self.assertRaises(PermissionDenied):
            collection_suggestions.dismiss(suggestion.pk, actor=clerk, reason="Not relevant to this request.")

    def test_dismissal_needs_a_reason_and_is_kept(self):
        suggestion = collection_suggestions.suggest_from_keywords(self.request, self.system)
        with self.assertRaises(ValidationError):
            collection_suggestions.dismiss(suggestion.pk, actor=self.officer, reason="no")
        collection_suggestions.dismiss(suggestion.pk, actor=self.officer, reason="Athletics has nothing here.")
        suggestion.refresh_from_db()
        self.assertEqual(suggestion.state, CollectionSuggestion.State.DISMISSED)
        self.assertEqual(suggestion.dismiss_reason, "Athletics has nothing here.")
        # A dismissed system is not suggested again by a later reading.
        self.assertIsNone(collection_suggestions.suggest_from_keywords(self.request, self.system))

    def test_the_staff_api_lists_approves_and_dismisses(self):
        other = RecordSystem.objects.create(slug="other", name="Other files")
        first = collection_suggestions.suggest_from_keywords(self.request, self.system)
        second = collection_suggestions.suggest_from_keywords(self.request, other)
        self.client.force_login(self.officer)

        listed = self.client.get(f"/api/staff/collection-suggestions/?request={self.request.number}")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual({row["system_slug"] for row in listed.json()["results"]}, {"athletics-files", "other"})

        with patch("apps.records.notifications.notify_collection_task"):
            approved = self.client.post(
                f"/api/staff/collection-suggestions/{first.pk}/approve/", {}, content_type="application/json"
            )
        self.assertEqual(approved.status_code, 201, approved.content)
        dismissed = self.client.post(
            f"/api/staff/collection-suggestions/{second.pk}/dismiss/",
            {"reason": "x"},
            content_type="application/json",
        )
        self.assertEqual(dismissed.status_code, 400)
        again = self.client.post(
            f"/api/staff/collection-suggestions/{first.pk}/approve/", {}, content_type="application/json"
        )
        self.assertEqual(again.status_code, 400)


class _UploadStore:
    def __init__(self):
        self.objects = {}

    def put_object(self, **kwargs):
        source = kwargs["Body"]
        position = source.tell()
        self.objects[kwargs["Key"]] = source.read()
        source.seek(position)

    def get_object(self, *, Bucket, Key):
        class _Body(io.BytesIO):
            def iter_chunks(self, chunk_size):
                while chunk := self.read(chunk_size):
                    yield chunk

        return {"Body": _Body(self.objects[Key])}

    def get_bucket_versioning(self, **kwargs):
        return {}

    def delete_object(self, *, Bucket, Key, **kwargs):
        self.objects.pop(Key, None)

    def head_object(self, *, Bucket, Key):
        from botocore.exceptions import ClientError

        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {}


@override_settings(
    **DOMAIN,
    CELERY_TASK_ALWAYS_EAGER=True,
    PRR_STAFF_NOTIFICATIONS_ENABLED=True,
    PRR_STAFF_NOTIFICATION_SUPPRESSION_SECONDS=86400,
    PRR_GMAIL_ENABLED=True,
    PRR_DEPLOYMENT_MODE="production",
    PRR_ENVIRONMENT="production",
    PRR_STAFF_NOTIFICATION_RECORDS_OFFICERS=("records.officer@psd401.net",),
    PRA_OFFICER_EMAIL="records.officer@psd401.net",
    PRA_SUPERVISOR_EMAIL="records.supervisor@psd401.net",
)
class UploadInviteTests(TestCase):
    def setUp(self):
        cache.clear()
        self.officer = make_officer()
        self.request = make_request()
        self.sent = []
        send = patch("apps.records.notifications.gmail_client.send_raw", side_effect=self._capture)
        send.start()
        self.addCleanup(send.stop)
        store = patch("apps.secure_files._object_store_client", return_value=_UploadStore())
        store.start()
        self.addCleanup(store.stop)
        scan = patch("apps.secure_files._clamav_scan", side_effect=lambda chunks: ([*chunks], (True, "OK"))[1])
        scan.start()
        self.addCleanup(scan.stop)

    def _capture(self, raw, *args, **kwargs):
        self.sent.append(BytesParser(policy=policy.default).parsebytes(raw))
        return SentMessage(f"m{len(self.sent)}", "t1")

    def _invite(self, **kwargs):
        kwargs.setdefault("email", "Coach.Smith@psd401.net")
        kwargs.setdefault("name", "Pat Smith")
        kwargs.setdefault("instructions", "Texts and emails with the principal about spring tryouts.")
        with self.captureOnCommitCallbacks(execute=True):
            return upload_invites.create_invite(self.request, actor=self.officer, **kwargs)

    def _token(self, message):
        text = message.get_body(preferencelist=("plain",)).get_content()
        return text.split("/upload/")[1].split()[0]

    def test_create_sends_one_branded_email_with_a_personal_link(self):
        invite = self._invite()
        self.assertEqual(invite.email, "coach.smith@psd401.net")
        self.assertEqual(len(self.sent), 1)
        message = self.sent[0]
        self.assertIn(self.request.number, message["Subject"])
        self.assertEqual([str(a) for a in message["To"].addresses], ["coach.smith@psd401.net"])
        html = message.get_body(preferencelist=("html",)).get_content()
        self.assertIn("Upload your records", html)
        self.assertIn("spring tryouts", html)
        # Only the digest of the secret is stored.
        token = self._token(message)
        self.assertNotEqual(invite.token_digest, token)
        self.assertEqual(upload_invites.find_by_token(token), invite)
        invite.refresh_from_db()
        self.assertEqual(invite.send_count, 1)
        self.assertTrue(StatusEvent.objects.filter(request=self.request, note__contains="Asked Pat Smith").exists())

    def test_create_refuses_outsiders_thin_instructions_closed_cases_and_repeats(self):
        with self.assertRaises(ValidationError):
            self._invite(email="someone@gmail.com")
        with self.assertRaises(ValidationError):
            self._invite(instructions="records pls")
        self._invite()
        with self.assertRaises(ValidationError):
            self._invite()
        clerk = get_user_model().objects.create_user("clerk", "clerk@psd401.net", "pw", is_staff=True)
        apply_staff_roles(clerk, [StaffRole.REVIEWER])
        with self.assertRaises(PermissionDenied):
            upload_invites.create_invite(
                self.request, actor=clerk, email="a@psd401.net", instructions="x" * 30
            )
        closed = make_request(status=RequestStatus.FULFILLED)
        with self.assertRaises(ValidationError):
            upload_invites.create_invite(closed, actor=self.officer, email="a@psd401.net", instructions="x" * 30)

    def test_the_link_shows_nothing_until_the_invited_account_signs_in(self):
        self._invite()
        token = self._token(self.sent[0])
        url = f"/api/public/upload-invites/{token}/"

        self.assertEqual(self.client.get("/api/public/upload-invites/not-a-token/").status_code, 403)
        before = self.client.get(url).json()
        self.assertFalse(before["signed_in"])
        self.assertEqual(before["email_hint"], "c••••••••••@psd401.net")
        self.assertNotIn("instructions", before)

        start = self.client.get(f"{url}sign-in/")
        self.assertEqual(start.status_code, 302)
        session = self.client.session
        self.assertTrue(upload_invites.has_pending_sign_in(session))
        # A different Google account verifies nothing.
        self.assertFalse(upload_invites.mark_verified(session, "someone.else@psd401.net"))
        self.assertTrue(upload_invites.mark_verified(session, "COACH.SMITH@psd401.net"))
        self.assertEqual(upload_invites.finish_sign_in(session), f"/upload/{token}")
        session.save()

        after = self.client.get(url).json()
        self.assertTrue(after["signed_in"])
        self.assertEqual(after["request_number"], self.request.number)
        self.assertNotIn("description", after)

    def _signed_in_session(self, token):
        self.client.get(f"/api/public/upload-invites/{token}/sign-in/")
        session = self.client.session
        upload_invites.mark_verified(session, "coach.smith@psd401.net")
        session.save()

    def test_uploads_land_as_scanned_records_on_the_case_and_certification_closes_it(self):
        invite = self._invite()
        token = self._token(self.sent[0])
        base = f"/api/public/upload-invites/{token}/"
        pdf = SimpleUploadedFile("texts.pdf", b"%PDF-1.4\n% texts\n%%EOF\n", content_type="application/pdf")

        refused = self.client.post(f"{base}files/", {"files": [pdf]})
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.json(), {"detail": "Sign in with the district account this link was sent to."})
        self._signed_in_session(token)
        self.assertEqual(
            self.client.post(f"{base}certify/", {"choice": "all_records", "signed_name": "Pat Smith"},
                             content_type="application/json").status_code,
            400,
        )
        pdf.seek(0)
        uploaded = self.client.post(f"{base}files/", {"files": [pdf]})
        self.assertEqual(uploaded.status_code, 200, uploaded.content)
        self.assertEqual(uploaded.json()["added_count"], 1, uploaded.json())
        item = RecordItem.objects.get(request=self.request)
        self.assertEqual(item.custodian, "coach.smith@psd401.net")

        signed = self.client.post(
            f"{base}certify/",
            {"choice": "all_records", "signed_name": "Pat Smith", "note": "Phone texts only."},
            content_type="application/json",
        )
        self.assertEqual(signed.status_code, 200, signed.content)
        invite.refresh_from_db()
        self.assertEqual(invite.state, RecordUploadInvite.State.DONE)
        self.assertEqual(invite.upload_count, 1)
        self.assertEqual(invite.certified_name, "Pat Smith")
        self.assertEqual(invite.certified_email, "coach.smith@psd401.net")
        self.assertEqual(invite.certification_text, upload_invites.CERTIFICATIONS["all_records"])
        self.assertTrue(StatusEvent.objects.filter(request=self.request, note__contains="certified").exists())
        # The link is finished; it accepts nothing more.
        closed = self.client.post(f"{base}files/", {"files": []})
        self.assertEqual(closed.status_code, 403)
        self.assertEqual(closed.json(), {"detail": "This link is no longer open."})

    def test_a_person_with_nothing_certifies_that_under_their_name(self):
        invite = self._invite()
        token = self._token(self.sent[0])
        self._signed_in_session(token)
        short = upload_invites.certify
        with self.assertRaises(ValidationError):
            short(self.client.session, token, choice="no_records", signed_name="P")
        with self.assertRaises(ValidationError):
            short(self.client.session, token, choice="maybe", signed_name="Pat Smith")
        upload_invites.certify(self.client.session, token, choice="no_records", signed_name="Pat Smith")
        invite.refresh_from_db()
        self.assertEqual(invite.state, RecordUploadInvite.State.NOTHING_FOUND)

    def test_a_reminder_sends_a_fresh_link_and_the_old_one_stops_working(self):
        invite = self._invite()
        old = self._token(self.sent[0])
        with self.captureOnCommitCallbacks(execute=True):
            upload_invites.remind(invite.pk, actor=self.officer)
        new = self._token(self.sent[1])
        self.assertTrue(self.sent[1]["Subject"].startswith("Reminder:"))
        self.assertIsNone(upload_invites.find_by_token(old))
        self.assertEqual(upload_invites.find_by_token(new), invite)

    def test_a_cancelled_or_expired_link_is_not_usable(self):
        invite = self._invite()
        token = self._token(self.sent[0])
        RecordUploadInvite.objects.filter(pk=invite.pk).update(expires_at=timezone.now() - dt.timedelta(minutes=1))
        self._signed_in_session(token)
        with self.assertRaises(PermissionDenied):
            upload_invites.require_verified(self.client.session, token)
        RecordUploadInvite.objects.filter(pk=invite.pk).update(expires_at=timezone.now() + dt.timedelta(days=1))
        upload_invites.cancel(invite.pk, actor=self.officer, reason="Found elsewhere.")
        with self.assertRaises(PermissionDenied):
            upload_invites.require_verified(self.client.session, token)
        with self.assertRaises(ValidationError):
            upload_invites.cancel(invite.pk, actor=self.officer)

    def test_overdue_invitations_get_one_automatic_reminder(self):
        invite = self._invite()
        RecordUploadInvite.objects.filter(pk=invite.pk).update(due_date=dt.date(2026, 12, 1))
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(upload_invites.due_reminders(today=dt.date(2026, 12, 3)), 1)
            self.assertEqual(upload_invites.due_reminders(today=dt.date(2026, 12, 4)), 0)
        self.assertEqual(len(self.sent), 2)

    def test_an_automatic_reminder_never_revives_an_expired_link(self):
        invite = self._invite()
        expiry = timezone.now() - dt.timedelta(minutes=5)
        RecordUploadInvite.objects.filter(pk=invite.pk).update(due_date=dt.date(2026, 12, 1), expires_at=expiry)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(upload_invites.due_reminders(today=dt.date(2026, 12, 3)), 0)
        self.assertEqual(len(self.sent), 1)
        invite.refresh_from_db()
        self.assertEqual(invite.expires_at, expiry)

    def test_an_automatic_reminder_keeps_the_link_expiry(self):
        invite = self._invite()
        RecordUploadInvite.objects.filter(pk=invite.pk).update(due_date=dt.date(2026, 12, 1))
        invite.refresh_from_db()
        with self.captureOnCommitCallbacks(execute=True):
            upload_invites.due_reminders(today=dt.date(2026, 12, 3))
        before = invite.expires_at
        invite.refresh_from_db()
        self.assertEqual(invite.expires_at, before)

    def test_only_public_records_requests_ask_staff_for_records(self):
        """Rule 13: the email cites the Public Records Act's search duty."""
        litigation = make_request(matter_kind=MatterKind.LITIGATION_DISCOVERY)
        with self.assertRaises(ValidationError):
            upload_invites.create_invite(
                litigation, actor=self.officer, email="a@psd401.net", instructions="x" * 30
            )

    def test_apostrophes_and_ampersands_are_not_html_escaped(self):
        self._invite(name="Staff O'Example", instructions="Bus & route records from the coach's office.")
        message = self.sent[0]
        text = message.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("Bus & route records from the coach's office.", text)
        self.assertIn("Hello Staff,", text)
        self.assertNotIn("&#x27;", text)
        html = message.get_body(preferencelist=("html",)).get_content()
        self.assertIn("coach&#x27;s office", html)
        self.assertNotIn("&amp;#x27;", html)

    def test_the_staff_api_creates_lists_reminds_and_cancels(self):
        self.client.force_login(self.officer)
        created = self.client.post(
            "/api/staff/upload-invites/",
            {"request": self.request.number, "email": "aide@psd401.net",
             "instructions": "The paper sign-in sheets from the March meeting."},
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        invite_id = created.json()["id"]
        listed = self.client.get(f"/api/staff/upload-invites/?request={self.request.number}").json()
        self.assertEqual([row["email"] for row in listed["results"]], ["aide@psd401.net"])
        self.assertEqual(self.client.post(f"/api/staff/upload-invites/{invite_id}/remind/").status_code, 200)
        self.assertEqual(self.client.post(f"/api/staff/upload-invites/{invite_id}/cancel/").status_code, 200)
        self.assertEqual(self.client.post(f"/api/staff/upload-invites/{invite_id}/cancel/").status_code, 400)
        bad = self.client.post(
            "/api/staff/upload-invites/",
            {"request": self.request.number, "email": "x@gmail.com", "instructions": "y" * 30},
            content_type="application/json",
        )
        self.assertEqual(bad.status_code, 400)


@override_settings(
    **DOMAIN,
    CELERY_TASK_ALWAYS_EAGER=True,
    PRR_STAFF_NOTIFICATIONS_ENABLED=True,
    PRR_STAFF_NOTIFICATION_SUPPRESSION_SECONDS=86400,
    PRR_GMAIL_ENABLED=True,
    PRR_DEPLOYMENT_MODE="production",
    PRR_ENVIRONMENT="production",
    PRR_STAFF_NOTIFICATION_RECORDS_OFFICERS=("records.officer@psd401.net",),
    PRA_OFFICER_EMAIL="records.officer@psd401.net",
    PRA_SUPERVISOR_EMAIL="records.supervisor@psd401.net",
    STALL_THRESHOLD_DAYS=10,
)
class MorningSummaryTests(TestCase):
    today = dt.date(2026, 12, 17)  # a Thursday

    def setUp(self):
        cache.clear()

    def test_routine_alerts_are_held_for_the_summary(self):
        prr = make_request()
        with patch("apps.records.notifications._schedule_payload") as schedule:
            result = notifications.notify_deadline(prr, level="WARNING", include_supervisor=False)
        self.assertIsNone(result)
        schedule.assert_not_called()
        self.assertTrue(AuditLog.objects.filter(action="staff_notification.digested").exists())

    @override_settings(PRR_STAFF_DAILY_DIGEST_ENABLED=False)
    def test_with_the_summary_off_alerts_send_as_before(self):
        prr = make_request()
        with patch("apps.records.notifications._schedule_payload", return_value=True) as schedule:
            notifications.notify_deadline(prr, level="WARNING", include_supervisor=False)
        schedule.assert_called_once()

    def test_the_summary_lists_due_overdue_and_waiting_work_in_one_email(self):
        due = make_request(description="Due soon", status=RequestStatus.RECEIVED)
        PublicRecordsRequest.objects.filter(pk=due.pk).update(statutory_response_due=dt.date(2026, 12, 18))
        late = make_request(description="Already late", status=RequestStatus.RECEIVED)
        PublicRecordsRequest.objects.filter(pk=late.pk).update(statutory_response_due=dt.date(2026, 12, 15))
        far = make_request(description="Far away", status=RequestStatus.RECEIVED)
        PublicRecordsRequest.objects.filter(pk=far.pk).update(statutory_response_due=dt.date(2027, 1, 20))
        estimate = make_request(description="Estimate", estimated_completion=dt.date(2026, 12, 16))
        system = RecordSystem.objects.create(slug="s", name="Paper files")
        CollectionTask.objects.create(request=estimate, system=system, kind=CollectionTask.Kind.MANUAL,
                                      due_date=dt.date(2026, 12, 10))
        CollectionSuggestion.objects.create(request=estimate, system=RecordSystem.objects.create(slug="t", name="T"),
                                            reason="r")

        sections = {s.heading: s for s in digest.build_sections(today=self.today)}

        responses = [row.number for row in sections["Initial responses due"].rows]
        self.assertEqual(responses, [late.number, due.number])
        self.assertIn("OVERDUE", sections["Initial responses due"].rows[0].detail)
        self.assertEqual(sections["Estimated completion dates"].rows[0].number, estimate.number)
        collection = [row.title for row in sections["Collection"].rows]
        self.assertIn("Paper files", collection)
        self.assertIn("Suggested collection tasks", collection)

        with patch("apps.records.notifications._schedule_payload", return_value=True) as schedule:
            self.assertTrue(digest.send_daily_digest(today=self.today))
        payload = schedule.call_args.args[0]
        self.assertIn("Records morning summary", payload["subject"])
        self.assertIn("response", payload["subject"])
        self.assertEqual(
            sorted(payload["recipients"]), ["records.officer@psd401.net", "records.supervisor@psd401.net"]
        )
        self.assertIn(late.number, payload["html"])
        self.assertIn(late.number, payload["body"])

    def test_a_quiet_morning_sends_nothing(self):
        self.assertEqual(digest.send_daily_digest(today=self.today), "nothing")

    @override_settings(PRR_STAFF_DAILY_DIGEST_ENABLED=False)
    def test_the_summary_can_be_switched_off(self):
        self.assertEqual(digest.send_daily_digest(today=self.today), "disabled")


@override_settings(PORTAL_BASE_URL="https://prr.example.test")
class BrandedEmailTests(TestCase):
    def test_text_becomes_escaped_html_with_links_and_buttons(self):
        html = branded_email.text_to_html(
            "Hello <team>,\n\nOpen the case: https://prr.example.test/requests/PRR-1\nSee https://x.test/a too."
        )
        self.assertIn("&lt;team&gt;", html)
        self.assertIn('href="https://prr.example.test/requests/PRR-1"', html)
        self.assertIn("Open the case", html)
        self.assertIn('href="https://x.test/a"', html)

    def test_the_shell_carries_the_district_brand(self):
        html = branded_email.branded_html_from_text(subject="Subject <b>", text="Body", eyebrow="Public Records")
        self.assertIn(branded_email.NAVY, html)
        self.assertIn("psd_logo-white-horizontal.png", html)
        self.assertIn("Subject &lt;b&gt;", html)

    def test_a_message_gets_a_plain_and_an_html_part(self):
        from email.message import EmailMessage

        message = EmailMessage()
        message.set_content("Plain words.")
        branded_email.add_branded_alternative(message, subject="Hi", text="Plain words.")
        self.assertEqual(message.get_body(preferencelist=("plain",)).get_content().strip(), "Plain words.")
        self.assertIn("Plain words.", message.get_body(preferencelist=("html",)).get_content())


class PreviewZoomTests(TestCase):
    def test_zoom_raises_resolution_within_a_ceiling(self):
        self.assertEqual(preview_dpi("100"), 144)
        self.assertGreater(preview_dpi("300"), preview_dpi("150"))
        self.assertLessEqual(preview_dpi("400"), PREVIEW_MAX_DPI)
        self.assertEqual(preview_dpi("nonsense"), 144)
        self.assertEqual(preview_dpi("10"), 144)


@override_settings(PRR_AI_ADVISORY_ENABLED=True, PRR_AI_MODEL_INTENT="model-new")
class MissingIntentTests(TestCase):
    def test_requests_never_read_or_failed_on_an_old_model_are_picked_up(self):
        from apps.records.advisory_ai import requests_needing_intent

        never = make_request(description="never read")
        failed_old = make_request(description="failed on old model")
        AdvisoryRun.objects.create(
            kind=AdvisoryRun.Kind.REQUEST_INTENT, request=failed_old, model_identifier="model-old",
            input_sha256="x", trigger=AdvisoryRun.Trigger.AUTOMATIC, state=AdvisoryRun.State.FAILED, failure_code="invalid_model_output",
        )
        done = make_request(description="read fine")
        AdvisoryRun.objects.create(
            kind=AdvisoryRun.Kind.REQUEST_INTENT, request=done, model_identifier="model-new",
            input_sha256="x", trigger=AdvisoryRun.Trigger.AUTOMATIC, state=AdvisoryRun.State.COMPLETE, proposal={},
        )
        recent_fail = make_request(description="just failed on the current model")
        AdvisoryRun.objects.create(
            kind=AdvisoryRun.Kind.REQUEST_INTENT, request=recent_fail, model_identifier="model-new",
            input_sha256="x", trigger=AdvisoryRun.Trigger.AUTOMATIC, state=AdvisoryRun.State.FAILED, failure_code="timeout",
        )
        closed = make_request(description="closed", status=RequestStatus.FULFILLED)

        picked = {r.pk for r in requests_needing_intent(limit=50)}

        self.assertIn(never.pk, picked)
        self.assertIn(failed_old.pk, picked)
        self.assertNotIn(done.pk, picked)
        self.assertNotIn(recent_fail.pk, picked)
        self.assertNotIn(closed.pk, picked)

    def test_requests_waiting_on_attachment_scans_do_not_hold_the_slots(self):
        from apps.records.advisory_ai import requests_needing_intent

        waiting = [make_request(description=f"waiting {n}") for n in range(3)]
        for prr in waiting:
            IntakeAttachment.objects.create(
                request=prr, original_filename="a.pdf", content_type="application/pdf",
                size=1, sha256="0" * 64, storage_key=f"intake/{prr.pk}.pdf",
                scan_status=IntakeAttachment.ScanStatus.PENDING,
            )
        ready = make_request(description="ready")
        PublicRecordsRequest.objects.filter(pk=ready.pk).update(
            received_at=timezone.now() - dt.timedelta(days=30)
        )

        self.assertEqual([r.pk for r in requests_needing_intent(limit=1)], [ready.pk])
