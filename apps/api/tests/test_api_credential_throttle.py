# ABOUTME: Every authenticated API caller has its own ceiling, tighter for integration
# ABOUTME: tokens; the first refusal in a window alerts the records team once.
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.test import TestCase

from apps.api import service_tokens


def _rate(values):
    from apps.configuration import runtime

    real = runtime.get

    def fake(key, *args, **kwargs):
        if key in values:
            return values[key]
        return real(key, *args, **kwargs)

    return patch("apps.api.throttles.runtime.get", side_effect=fake)


class ServiceTokenCeilingTests(TestCase):
    def setUp(self):
        cache.clear()
        agent = get_user_model().objects.create_user("mcp-ceiling")
        agent.set_unusable_password()
        agent.save(update_fields=["password"])
        agent.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="records",
                codename="read_staff_api",
            )
        )
        self.auth = {
            "HTTP_AUTHORIZATION": f"Token {service_tokens.issue(agent).plaintext}",
        }

    def test_an_integration_token_is_refused_past_its_own_ceiling(self):
        with _rate({"PRR_SERVICE_TOKEN_API_RATE": "2/min"}), patch(
            "apps.api.throttles.notifications.notify_inbound_mailbox",
        ):
            codes = [
                self.client.get("/api/staff/requests/", **self.auth).status_code
                for _ in range(3)
            ]

        self.assertEqual(codes, [200, 200, 429])

    def test_the_first_refusal_alerts_the_records_team_once(self):
        with _rate({"PRR_SERVICE_TOKEN_API_RATE": "1/min"}), patch(
            "apps.api.throttles.notifications.notify_inbound_mailbox",
        ) as notify:
            for _ in range(4):
                self.client.get("/api/staff/requests/", **self.auth)

        notify.assert_called_once()
        self.assertEqual(
            notify.call_args.kwargs["signal_type"],
            "api.credential_ceiling",
        )
        self.assertIn("mcp-ceiling", str(notify.call_args.kwargs["context"]))


class StaffSessionCeilingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.officer = get_user_model().objects.create_user(
            "ceiling-officer", "ceiling-officer@psd401.net", "pw", is_staff=True,
        )

    def test_a_staff_session_has_its_own_more_generous_ceiling(self):
        self.client.force_login(self.officer)
        with _rate(
            {"PRR_STAFF_API_RATE": "3/min", "PRR_SERVICE_TOKEN_API_RATE": "1/min"},
        ), patch("apps.api.throttles.notifications.notify_inbound_mailbox"):
            codes = [
                self.client.get("/api/staff/requests/").status_code
                for _ in range(4)
            ]

        self.assertEqual(codes, [200, 200, 200, 429])

    def test_anonymous_callers_are_left_to_the_endpoint_throttles(self):
        with _rate({"PRR_STAFF_API_RATE": "1/min"}):
            codes = {
                self.client.get("/api/staff/requests/").status_code
                for _ in range(3)
            }

        self.assertNotIn(429, codes)
