# ABOUTME: Production has one sign-in, Google. No password, no break-glass
# ABOUTME: door, no Django admin; recovery is a named operator's CLI change.
"""Standard 19 rule 1: no service collects passwords or runs its own login.

The break-glass password sign-in (and the authenticator code bolted onto it)
is gone. A password is accepted only in local sign-in mode on a development
deployment, and the Django admin answers only there too. A production site
refuses to be switched into local mode. When Google sign-in itself is broken,
an operator using the AWS break-glass role runs ``recover_sign_in_setting`` on
the host, attributed to a named Application Admin with a reason, through the
same save path (history, audit, lockout rule) as the Settings page.
"""

import importlib
import io
from pathlib import Path

from django.apps import apps as django_apps
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from apps.api.identity import StaffRole, apply_staff_roles
from apps.configuration import runtime, services
from apps.configuration.models import AppSetting, AppSettingChange
from apps.configuration.registry import SETTINGS_BY_KEY
from apps.configuration.signin import SIGN_IN_KEYS

REASON = "Google sign-in client was deleted; restoring the district's client."
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]

GOOGLE = override_settings(
    PRR_AUTH_MODE="google",
    PRR_GOOGLE_OIDC_CLIENT_ID="prr-client.apps.googleusercontent.com",
    PRR_GOOGLE_HOSTED_DOMAIN="psd401.net",
)


def _admin(username="app-admin", email="app-admin@psd401.net", **extra):
    user = User.objects.create_user(
        username, email, "district-password", is_staff=True, **extra
    )
    apply_staff_roles(user, {StaffRole.ADMIN})
    return user


class NoBreakGlassSurfaceTests(TestCase):
    def test_the_break_glass_switches_are_gone(self):
        self.assertNotIn("PRR_BREAK_GLASS_PASSWORD_AUTH", SETTINGS_BY_KEY)
        self.assertNotIn("PRR_ENABLE_ADMIN", SETTINGS_BY_KEY)
        self.assertNotIn("PRR_BREAK_GLASS_PASSWORD_AUTH", SIGN_IN_KEYS)
        self.assertNotIn("PRR_ENABLE_ADMIN", SIGN_IN_KEYS)

    def test_the_authenticator_code_pieces_are_gone(self):
        with self.assertRaises(LookupError):
            django_apps.get_model("api", "BreakGlassTotp")
        with self.assertRaises(ImportError):
            importlib.import_module("apps.api.totp")
        for path in (
            "apps/api/management/commands/enroll_break_glass_totp.py",
            "apps/api/admin_forms.py",
            "templates/admin/break_glass_login.html",
            "templates/notifications/break_glass_sign_in.txt",
        ):
            self.assertFalse((REPOSITORY_ROOT / path).exists(), path)


class PasswordSignInTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.admin = _admin(is_superuser=True)

    @GOOGLE
    def test_google_mode_never_accepts_a_password(self):
        self.assertIsNone(
            authenticate(username="app-admin", password="district-password")
        )

    @override_settings(PRR_AUTH_MODE="local", PRR_DEPLOYMENT_MODE="production")
    def test_production_never_accepts_a_password_even_in_local_mode(self):
        self.assertIsNone(
            authenticate(username="app-admin", password="district-password")
        )

    @override_settings(PRR_AUTH_MODE="local", PRR_DEPLOYMENT_MODE="development")
    def test_a_developer_machine_in_local_mode_accepts_a_password(self):
        self.assertEqual(
            authenticate(username="app-admin", password="district-password"),
            self.admin,
        )


class DjangoAdminRouteTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @override_settings(PRR_AUTH_MODE="local", PRR_DEPLOYMENT_MODE="development")
    def test_the_admin_answers_on_a_developer_machine(self):
        self.assertNotEqual(self.client.get("/admin/login/").status_code, 404)

    @GOOGLE
    def test_the_admin_is_absent_in_google_mode(self):
        self.assertEqual(self.client.get("/admin/").status_code, 404)
        self.assertEqual(self.client.get("/admin/login/").status_code, 404)

    @override_settings(PRR_AUTH_MODE="local", PRR_DEPLOYMENT_MODE="production")
    def test_the_admin_is_absent_in_production(self):
        self.assertEqual(self.client.get("/admin/login/").status_code, 404)


class ProductionRefusesLocalModeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.admin = _admin()

    @GOOGLE
    @override_settings(PRR_DEPLOYMENT_MODE="production")
    def test_local_mode_is_refused_even_while_google_is_broken(self):
        """The lockout rule waives itself when sign-in is already broken (no
        client secret here); the production rule never does."""
        with self.assertRaises(ValidationError):
            services.set_value(
                "PRR_AUTH_MODE", "local", actor=self.admin, reason=REASON
            )
        self.assertEqual(runtime.get_uncached("PRR_AUTH_MODE"), "google")

    @GOOGLE
    @override_settings(PRR_DEPLOYMENT_MODE="production")
    def test_switching_production_to_local_sign_in_is_refused(self):
        with self.assertRaises(ValidationError) as raised:
            services.set_value(
                "PRR_AUTH_MODE", "local", actor=self.admin, reason=REASON
            )
        self.assertIn("production", " ".join(raised.exception.messages))
        self.assertEqual(runtime.get_uncached("PRR_AUTH_MODE"), "google")


class ProductionImportRefusesLocalModeTests(TestCase):
    """The deploy-time import is the other way a value reaches the store."""

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @override_settings(PRR_AUTH_MODE="local", PRR_DEPLOYMENT_MODE="production")
    def test_the_import_refuses_local_mode_on_production(self):
        with self.assertRaises(CommandError) as raised:
            call_command("import_environment_settings", verbosity=0)

        self.assertIn("PRR_AUTH_MODE", str(raised.exception))
        self.assertFalse(AppSetting.objects.exists())

    @override_settings(PRR_AUTH_MODE="local", PRR_DEPLOYMENT_MODE="development")
    def test_a_developer_machine_imports_local_mode(self):
        call_command("import_environment_settings", verbosity=0)

        self.assertEqual(runtime.get_uncached("PRR_AUTH_MODE"), "local")


class StaleSwitchRowsTests(TestCase):
    def test_the_migration_drops_the_retired_switch_rows(self):
        AppSetting.objects.create(key="PRR_ENABLE_ADMIN", value=True)
        AppSetting.objects.create(key="PRR_BREAK_GLASS_PASSWORD_AUTH", value=False)
        AppSetting.objects.create(key="PRR_AUTH_MODE", value="google")
        migration = importlib.import_module(
            "apps.configuration.migrations.0004_retire_break_glass_switches"
        )

        migration.drop_retired_switches(django_apps, None)

        self.assertEqual(
            set(AppSetting.objects.values_list("key", flat=True)), {"PRR_AUTH_MODE"}
        )

    @override_settings(PRR_DEPLOYMENT_MODE="production")
    def test_a_stored_local_mode_on_production_becomes_google_on_the_record(self):
        AppSetting.objects.create(key="PRR_AUTH_MODE", value="local")
        migration = importlib.import_module(
            "apps.configuration.migrations.0004_retire_break_glass_switches"
        )

        migration.drop_retired_switches(django_apps, None)

        self.assertEqual(AppSetting.objects.get(key="PRR_AUTH_MODE").value, "google")
        change = AppSettingChange.objects.get(key="PRR_AUTH_MODE")
        self.assertEqual((change.old_value, change.new_value), ("local", "google"))
        self.assertIn("standard 19", change.reason)

    @override_settings(PRR_DEPLOYMENT_MODE="development")
    def test_a_developer_machine_keeps_its_stored_local_mode(self):
        AppSetting.objects.create(key="PRR_AUTH_MODE", value="local")
        migration = importlib.import_module(
            "apps.configuration.migrations.0004_retire_break_glass_switches"
        )

        migration.drop_retired_switches(django_apps, None)

        self.assertEqual(AppSetting.objects.get(key="PRR_AUTH_MODE").value, "local")
        self.assertFalse(AppSettingChange.objects.exists())


@GOOGLE
class RecoverSignInSettingTests(TestCase):
    """The way back in when Google sign-in is broken, run on the host."""

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.admin = _admin()

    def test_a_named_admin_restores_a_setting_with_a_recorded_reason(self):
        call_command(
            "recover_sign_in_setting",
            "PRR_GOOGLE_HOSTED_DOMAIN",
            "--value",
            "psd401.org",
            "--operator",
            "app-admin",
            "--reason",
            REASON,
            stdout=io.StringIO(),
        )

        self.assertEqual(runtime.get_uncached("PRR_GOOGLE_HOSTED_DOMAIN"), "psd401.org")
        change = AppSettingChange.objects.get(key="PRR_GOOGLE_HOSTED_DOMAIN")
        self.assertEqual(change.actor, self.admin)
        self.assertEqual(change.reason, REASON)

    def test_a_secret_is_read_from_stdin_never_the_command_line(self):
        call_command(
            "recover_sign_in_setting",
            "PRR_GOOGLE_OIDC_CLIENT_SECRET",
            "--secret-from-stdin",
            "--operator",
            "app-admin",
            "--reason",
            REASON,
            stdin=io.StringIO("GOCSPX-restored-secret\n"),
            stdout=io.StringIO(),
        )

        self.assertEqual(
            runtime.get_secret("PRR_GOOGLE_OIDC_CLIENT_SECRET"),
            "GOCSPX-restored-secret",
        )

    def test_an_empty_secret_is_refused_rather_than_clearing_it(self):
        with self.assertRaises(CommandError):
            call_command(
                "recover_sign_in_setting",
                "PRR_GOOGLE_OIDC_CLIENT_SECRET",
                "--secret-from-stdin",
                "--operator",
                "app-admin",
                "--reason",
                REASON,
                stdin=io.StringIO("\n"),
            )
        self.assertFalse(AppSettingChange.objects.exists())

    def test_only_sign_in_settings_can_be_recovered(self):
        with self.assertRaises(CommandError):
            call_command(
                "recover_sign_in_setting",
                "PRR_PUBLIC_INTAKE_PROCESSING_STALE_MINUTES",
                "--value",
                "30",
                "--operator",
                "app-admin",
                "--reason",
                REASON,
            )

    def test_an_operator_without_application_admin_is_refused(self):
        User.objects.create_user(
            "clerk", "clerk@psd401.net", "x", is_staff=True
        )
        with self.assertRaises(CommandError):
            call_command(
                "recover_sign_in_setting",
                "PRR_GOOGLE_HOSTED_DOMAIN",
                "--value",
                "psd401.org",
                "--operator",
                "clerk",
                "--reason",
                REASON,
            )
        self.assertFalse(AppSettingChange.objects.exists())

    def test_a_value_and_a_secret_are_not_both_given(self):
        with self.assertRaises(CommandError):
            call_command(
                "recover_sign_in_setting",
                "PRR_GOOGLE_HOSTED_DOMAIN",
                "--operator",
                "app-admin",
                "--reason",
                REASON,
            )
