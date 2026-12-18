# ABOUTME: The audit ledger leaves the host every 15 minutes, not once a day: an
# ABOUTME: incremental export ships new rows write-once to the backups bucket.
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.audit.models import audit

AWS = Path(settings.BASE_DIR) / "infra" / "aws"


def _written_minutes_ago(minutes):
    """Stamp the next audit row as written ``minutes`` ago (rows are
    append-only, so the time is set at insert rather than changed after)."""
    return patch(
        "django.utils.timezone.now",
        return_value=timezone.now() - timedelta(minutes=minutes),
    )


class IncrementalExportTests(TestCase):
    def test_only_rows_after_the_cursor_are_exported(self):
        first = audit("test.one", target="a")
        second = audit("test.two", target="b")
        out = StringIO()

        call_command("export_audit_log", "--after-id", str(first.pk), stdout=out)

        lines = out.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn(f'"id":{second.pk}', lines[0])

    def test_rows_younger_than_the_settling_window_wait_for_the_next_run(self):
        """Ids come from a sequence at insert, but rows appear at commit. A row
        whose transaction is still open when a higher id commits must not be
        stepped over, so the stream only ships rows old enough to have
        settled and the cursor never passes an unsettled id."""
        with _written_minutes_ago(10):
            settled = audit("test.settled", target="a")
        fresh = audit("test.fresh", target="b")
        out = StringIO()

        call_command(
            "export_audit_log", "--after-id", "0", "--settle-seconds", "300",
            stdout=out,
        )

        lines = out.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn(f'"id":{settled.pk}', lines[0])
        self.assertNotIn(f'"id":{fresh.pk}', out.getvalue())

    def test_an_unsettled_row_stops_the_batch_so_no_id_is_skipped(self):
        early = audit("test.early", target="a")
        # The lower id is still fresh (its transaction committed late); the
        # higher id is old. Shipping the higher one would move the cursor
        # past the lower one forever.
        with _written_minutes_ago(10):
            audit("test.late", target="b")
        out = StringIO()

        call_command(
            "export_audit_log", "--after-id", str(early.pk - 1),
            "--settle-seconds", "300", stdout=out,
        )

        self.assertEqual(out.getvalue().strip(), "")

    def test_a_transaction_open_longer_than_the_window_still_holds_the_cursor(self):
        """A row stamped long ago can still be invisible if its transaction
        is open. The export also stops before any row stamped after the
        oldest open write transaction began, so it can never ship past one."""
        with _written_minutes_ago(30):
            audit("test.before-open-transaction", target="a")
        with _written_minutes_ago(10):
            audit("test.during-open-transaction", target="b")
        out = StringIO()

        with patch(
            "apps.audit.management.commands.export_audit_log.oldest_open_write_start",
            return_value=timezone.now() - timedelta(minutes=20),
        ):
            call_command(
                "export_audit_log", "--after-id", "0", "--settle-seconds", "300",
                stdout=out,
            )

        lines = out.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("before-open-transaction", lines[0])

    def test_the_open_transaction_probe_is_quiet_off_postgres(self):
        from apps.audit.management.commands.export_audit_log import (
            oldest_open_write_start,
        )

        self.assertIsNone(oldest_open_write_start())

    def test_the_export_reports_how_far_behind_it_is(self):
        with _written_minutes_ago(30):
            audit("test.old", target="a")
        with _written_minutes_ago(10):
            audit("test.held", target="b")
        err = StringIO()

        with patch(
            "apps.audit.management.commands.export_audit_log.oldest_open_write_start",
            return_value=timezone.now() - timedelta(minutes=20),
        ):
            call_command(
                "export_audit_log", "--after-id", "0", "--settle-seconds", "300",
                stdout=StringIO(), stderr=err,
            )

        lag = int(err.getvalue().split("audit-stream-lag-seconds=")[1].split()[0])
        self.assertGreaterEqual(lag, 599)
        self.assertLess(lag, 700)

    def test_a_caught_up_export_reports_no_lag(self):
        with _written_minutes_ago(30):
            audit("test.old", target="a")
        err = StringIO()

        call_command(
            "export_audit_log", "--after-id", "0", "--settle-seconds", "300",
            stdout=StringIO(), stderr=err,
        )

        self.assertIn("audit-stream-lag-seconds=0", err.getvalue())

    def test_without_a_cursor_the_whole_ledger_is_exported(self):
        audit("test.one", target="a")
        audit("test.two", target="b")
        out = StringIO()

        call_command("export_audit_log", stdout=out)

        self.assertEqual(len(out.getvalue().strip().splitlines()), 2)


class AuditShipJobContractTests(SimpleTestCase):
    def test_the_job_appends_write_once_and_advances_only_after_upload(self):
        script = (AWS / "run-audit-ship.sh").read_text(encoding="utf-8")
        self.assertIn("export_audit_log --after-id", script)
        self.assertIn("--settle-seconds", script)
        self.assertIn("MetricName=AuditStreamLagSeconds", script)
        self.assertIn("app-backups/audit-stream/", script)
        self.assertIn('--if-none-match "*"', script)
        self.assertIn("--server-side-encryption AES256", script)
        self.assertLess(script.index("put-object"), script.index("mv -f"))

    def test_the_timer_runs_every_fifteen_minutes_and_is_hardened(self):
        timer = (AWS / "prr-audit-ship@.timer").read_text(encoding="utf-8")
        service = (AWS / "prr-audit-ship@.service").read_text(encoding="utf-8")
        self.assertIn("OnCalendar=*:0/15", timer)
        self.assertIn("NoNewPrivileges=true", service)
        self.assertIn("ProtectSystem=strict", service)
