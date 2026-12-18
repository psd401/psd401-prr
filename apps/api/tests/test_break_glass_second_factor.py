# ABOUTME: Break-glass password sign-in needs a second factor (TOTP) and alerts the
# ABOUTME: records team on every success; local development mode is unchanged.
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.api import totp
from apps.api.models import BreakGlassTotp
from apps.audit.models import AuditLog

BREAK_GLASS = override_settings(
    PRR_AUTH_MODE="google",
    PRR_BREAK_GLASS_PASSWORD_AUTH=True,
    PRR_ENABLE_ADMIN=True,
)


class TotpTests(TestCase):
    def test_rfc_6238_reference_vector(self):
        # RFC 6238 appendix B, SHA-1, T=59s -> 94287082 (8 digits); 6 -> 287082.
        secret = totp.b32encode(b"12345678901234567890")
        self.assertEqual(totp.code_at(secret, 59 // 30), "287082")


class BreakGlassSecondFactorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.admin = User.objects.create_user(
            "glass-admin", "glass-admin@psd401.net", "district-password",
            is_staff=True, is_superuser=True,
        )
        out = StringIO()
        call_command("enroll_break_glass_totp", "glass-admin", stdout=out)
        self.secret = BreakGlassTotp.objects.get(user=self.admin).secret()
        self.enrollment_output = out.getvalue()

    def _code(self, offset=0):
        return totp.code_at(self.secret, totp.current_step() + offset)

    def test_enrollment_prints_an_authenticator_uri_and_seals_the_secret(self):
        row = BreakGlassTotp.objects.get(user=self.admin)
        self.assertIn("otpauth://totp/", self.enrollment_output)
        self.assertNotIn(self.secret, row.secret_sealed)

    @BREAK_GLASS
    def test_a_password_alone_is_refused_during_break_glass(self):
        self.assertIsNone(
            authenticate(username="glass-admin", password="district-password"),
        )

    @BREAK_GLASS
    def test_a_wrong_code_is_refused(self):
        wrong = "000000" if self._code() != "000000" else "111111"
        self.assertIsNone(
            authenticate(
                username="glass-admin", password="district-password", totp_code=wrong,
            )
        )

    @BREAK_GLASS
    def test_password_and_current_code_sign_in_and_alert_the_team(self):
        with patch("apps.api.auth_backends.notify_break_glass_sign_in") as alert:
            user = authenticate(
                username="glass-admin",
                password="district-password",
                totp_code=self._code(),
            )

        self.assertEqual(user, self.admin)
        alert.assert_called_once()
        self.assertTrue(
            AuditLog.objects.filter(
                action="auth.break_glass_sign_in", target="glass-admin",
            ).exists()
        )

    @BREAK_GLASS
    def test_a_code_cannot_be_replayed(self):
        code = self._code()
        with patch("apps.api.auth_backends.notify_break_glass_sign_in"):
            first = authenticate(
                username="glass-admin", password="district-password", totp_code=code,
            )
            second = authenticate(
                username="glass-admin", password="district-password", totp_code=code,
            )

        self.assertEqual(first, self.admin)
        self.assertIsNone(second)

    @BREAK_GLASS
    def test_an_account_with_no_enrolled_factor_cannot_use_break_glass(self):
        BreakGlassTotp.objects.filter(user=self.admin).delete()
        self.assertIsNone(
            authenticate(
                username="glass-admin", password="district-password", totp_code="123456",
            )
        )

    @override_settings(PRR_AUTH_MODE="local")
    def test_local_development_sign_in_needs_no_code(self):
        self.assertEqual(
            authenticate(username="glass-admin", password="district-password"),
            self.admin,
        )

    @BREAK_GLASS
    def test_the_admin_login_page_asks_for_the_code(self):
        response = self.client.get("/admin/login/")
        self.assertContains(response, 'name="totp_code"')

    @BREAK_GLASS
    def test_the_admin_login_page_signs_in_with_password_and_code(self):
        with patch("apps.api.auth_backends.notify_break_glass_sign_in"):
            response = self.client.post(
                "/admin/login/",
                {
                    "username": "glass-admin",
                    "password": "district-password",
                    "totp_code": self._code(),
                    "next": "/admin/",
                },
            )

        self.assertEqual(response.status_code, 302)
