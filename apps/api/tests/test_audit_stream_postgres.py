# ABOUTME: PostgreSQL proof that the audit stream never ships past a row whose
# ABOUTME: transaction is still open on another connection.
import threading
import time
from datetime import timedelta
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.db import close_old_connections, connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from apps.audit.models import audit


@skipUnless(
    connection.vendor == "postgresql",
    "The open-transaction probe reads pg_stat_activity.",
)
class OpenTransactionHoldsTheStreamTests(TransactionTestCase):
    def test_a_row_committed_after_an_open_transaction_is_held_back(self):
        with patch(
            "django.utils.timezone.now",
            return_value=timezone.now() - timedelta(minutes=10),
        ):
            before = audit("test.before", target="a")
        inserted = threading.Event()
        release = threading.Event()

        def open_transaction():
            close_old_connections()
            try:
                with transaction.atomic():
                    audit("test.in-flight", target="b")
                    inserted.set()
                    release.wait(timeout=30)
            finally:
                connection.close()

        holder = threading.Thread(target=open_transaction)
        holder.start()
        try:
            self.assertTrue(inserted.wait(timeout=10))
            after = audit("test.after", target="c")
            time.sleep(2)  # past the 1 s settling window: only the probe holds it
            out = StringIO()
            call_command(
                "export_audit_log", "--after-id", "0", "--settle-seconds", "1",
                stdout=out,
            )
        finally:
            release.set()
            holder.join(timeout=30)

        shipped = out.getvalue()
        self.assertIn(f'"id":{before.pk}', shipped)
        self.assertNotIn(f'"id":{after.pk}', shipped)
