# ABOUTME: Small hardening: expired sessions are swept daily, and the browsable API
# ABOUTME: docs (which load third-party script from a CDN) are off in production.
from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.api import service_tokens


class ExpiredSessionSweepTests(TestCase):
    def test_the_daily_sweep_deletes_only_expired_sessions(self):
        from apps.records.tasks import clear_expired_sessions

        Session.objects.create(
            session_key="expired-session-key-000000000001",
            session_data="",
            expire_date=timezone.now() - timedelta(minutes=1),
        )
        Session.objects.create(
            session_key="live-session-key-00000000000001",
            session_data="",
            expire_date=timezone.now() + timedelta(hours=1),
        )

        clear_expired_sessions()

        self.assertEqual(
            list(Session.objects.values_list("session_key", flat=True)),
            ["live-session-key-00000000000001"],
        )

    def test_the_sweep_is_on_the_beat_schedule(self):
        from config.celery import app

        tasks = {entry["task"] for entry in app.conf.beat_schedule.values()}
        self.assertIn("apps.records.tasks.clear_expired_sessions", tasks)


class ProductionApiDocsTests(TestCase):
    def setUp(self):
        staff = User.objects.create_user(
            "docs-prod", "docs-prod@psd401.net", "pw", is_staff=True, is_superuser=True,
        )
        self.header = f"Token {service_tokens.issue(staff).plaintext}"

    @override_settings(PRR_DEPLOYMENT_MODE="production")
    def test_the_cdn_backed_docs_pages_are_not_served_in_production(self):
        for path in ("/api/docs/", "/api/redoc/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path, HTTP_AUTHORIZATION=self.header).status_code, 404)

    @override_settings(PRR_DEPLOYMENT_MODE="production")
    def test_agents_still_read_the_schema_in_production(self):
        response = self.client.get(
            "/api/schema/",
            HTTP_ACCEPT="application/json",
            HTTP_AUTHORIZATION=self.header,
        )
        self.assertEqual(response.status_code, 200)
