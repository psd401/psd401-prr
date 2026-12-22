# ABOUTME: One account opening an unusual number of record files in an hour alerts
# ABOUTME: the records team once, and blocks nobody (security audit M3).
import datetime as dt
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.audit.models import AuditLog, audit
from apps.records import access_watch
from apps.records.tasks import warn_of_heavy_openers
from config.celery import app


@override_settings(PRR_FILE_OPENING_ALERT_PER_HOUR=20)
class HeavyOpenerTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username="copying-account")

    def _open(self, count, *, action="record.preview.opened", start=0, actor=None):
        for number in range(start, start + count):
            audit(action, target=str(number), actor=actor or self.user)

    def _run(self, **kwargs):
        with patch.object(
            access_watch.notifications, "notify_inbound_mailbox", return_value=True
        ) as notify:
            sent = access_watch.warn_of_heavy_openers(**kwargs)
        return sent, notify

    def test_past_the_number_the_records_team_hears_who_and_how_many(self):
        self._open(21)
        sent, notify = self._run()
        self.assertEqual(sent, 1)
        call = notify.call_args.kwargs
        self.assertEqual(
            call["context"],
            {"username": "copying-account", "count": 21, "threshold": 20},
        )
        self.assertTrue(call["include_supervisor"])

    def test_the_number_itself_is_ordinary_work(self):
        self._open(20)
        self.assertEqual(self._run()[0], 0)

    def test_many_pages_of_one_record_are_one_file(self):
        for _ in range(40):
            audit("record.preview.page_rendered", target="1", actor=self.user)
        self.assertEqual(self._run()[0], 0)

    def test_opening_a_record_two_ways_counts_once(self):
        self._open(15)
        self._open(15, action="record.text_viewed")
        self.assertEqual(self._run()[0], 0)

    def test_every_kind_of_file_counts(self):
        self._open(11, action="record.media_streamed")
        self._open(5, action="intake_attachment.downloaded")
        self._open(5, action="correspondence_attachment.downloaded")
        self.assertEqual(self._run()[0], 1)

    def test_accounts_requesters_and_older_hours_are_kept_apart(self):
        other = get_user_model().objects.create(username="other")
        self._open(15)
        self._open(15, actor=other, start=100)
        for number in range(30):
            audit("installment.downloaded", target=str(number))
        self.assertEqual(self._run()[0], 0)
        self._open(10, start=50)
        later = timezone.now() + dt.timedelta(hours=1, minutes=1)
        self.assertEqual(self._run(now=later)[0], 0)

    def test_the_same_day_and_volume_share_one_alert(self):
        self._open(21)
        first = self._run()[1].call_args.kwargs["condition_key"]
        self._open(3, start=30)
        self.assertEqual(self._run()[1].call_args.kwargs["condition_key"], first)
        self._open(30, start=100)
        self.assertNotEqual(self._run()[1].call_args.kwargs["condition_key"], first)

    def test_the_email_is_really_built(self):
        self._open(21)
        with patch.object(
            access_watch.notifications, "_schedule_payload", return_value=True
        ) as schedule, patch.object(
            access_watch.notifications, "_block_notification", return_value=None
        ), patch.object(
            access_watch.notifications,
            "_records_team_recipients",
            return_value=("records@example.org",),
        ):
            self.assertEqual(warn_of_heavy_openers(), 1)
        self.assertIn("copying-account opened 21", str(schedule.call_args))

    def test_it_runs_on_a_schedule_and_writes_no_audit_rows_of_its_own(self):
        self.assertIn(
            "apps.records.tasks.warn_of_heavy_openers",
            {entry["task"] for entry in app.conf.beat_schedule.values()},
        )
        self._run()
        self.assertEqual(AuditLog.objects.count(), 0)
