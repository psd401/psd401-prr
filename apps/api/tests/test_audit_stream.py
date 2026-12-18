# ABOUTME: The audit ledger leaves the host every 15 minutes, not once a day: an
# ABOUTME: incremental export ships new rows write-once to the backups bucket.
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.audit.models import audit

AWS = Path(settings.BASE_DIR) / "infra" / "aws"


class IncrementalExportTests(TestCase):
    def test_only_rows_after_the_cursor_are_exported(self):
        first = audit("test.one", target="a")
        second = audit("test.two", target="b")
        out = StringIO()

        call_command("export_audit_log", "--after-id", str(first.pk), stdout=out)

        lines = out.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn(f'"id":{second.pk}', lines[0])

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
