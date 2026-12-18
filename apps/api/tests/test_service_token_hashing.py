# ABOUTME: Service (integration) tokens are stored only as a digest and expire.
# ABOUTME: Existing plaintext rows are re-keyed in place so live clients keep working.
from datetime import timedelta
from importlib import import_module
from io import StringIO
from unittest.mock import patch

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.api import service_tokens


def _readonly_agent(username="mcp-hash"):
    agent = get_user_model().objects.create_user(username)
    agent.set_unusable_password()
    agent.save(update_fields=["password"])
    agent.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="records",
            codename="read_staff_api",
        )
    )
    return agent


class HashedServiceTokenTests(TestCase):
    def test_the_database_never_holds_the_presented_secret(self):
        agent = _readonly_agent()

        issued = service_tokens.issue(agent)

        stored = Token.objects.get(user=agent)
        self.assertNotEqual(stored.key, issued.plaintext)
        self.assertNotIn(stored.key, issued.plaintext)
        self.assertEqual(stored.key, service_tokens.digest(issued.plaintext))

    def test_the_presented_secret_authenticates(self):
        issued = service_tokens.issue(_readonly_agent())

        response = self.client.get(
            "/api/staff/requests/",
            HTTP_AUTHORIZATION=f"Token {issued.plaintext}",
        )

        self.assertEqual(response.status_code, 200)

    def test_the_stored_digest_cannot_be_replayed(self):
        agent = _readonly_agent()
        service_tokens.issue(agent)
        stored = Token.objects.get(user=agent).key

        response = self.client.get(
            "/api/staff/requests/",
            HTTP_AUTHORIZATION=f"Token {stored}",
        )

        self.assertEqual(response.status_code, 401)

    def test_a_token_past_its_lifetime_is_refused(self):
        agent = _readonly_agent()
        issued = service_tokens.issue(agent)
        Token.objects.filter(user=agent).update(
            created=timezone.now() - timedelta(days=31),
        )

        with patch(
            "apps.api.service_tokens.max_age",
            return_value=timedelta(days=30),
        ):
            response = self.client.get(
                "/api/staff/requests/",
                HTTP_AUTHORIZATION=f"Token {issued.plaintext}",
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "token_expired")

    def test_expiry_is_reported_with_the_identity_status(self):
        agent = _readonly_agent()
        service_tokens.issue(agent)
        created = Token.objects.get(user=agent).created

        self.assertEqual(
            service_tokens.expires_at(created),
            created + timedelta(days=365),
        )

    def test_the_provision_command_prints_a_secret_that_is_not_stored(self):
        output = StringIO()

        call_command("provision_mcp_readonly", "mcp-hashed", stdout=output)

        token = Token.objects.get(user__username="mcp-hashed")
        printed = output.getvalue().strip().splitlines()[-1]
        self.assertNotIn(token.key, output.getvalue())
        self.assertEqual(token.key, service_tokens.digest(printed))


class ExistingTokensAreRekeyedTests(TestCase):
    def test_a_live_plaintext_row_keeps_working_after_the_migration(self):
        agent = _readonly_agent("mcp-legacy")
        legacy_secret = "a" * 40
        Token.objects.create(key=legacy_secret, user=agent)
        migration = import_module("apps.api.migrations.0007_hash_service_tokens")

        migration.hash_existing_tokens(django_apps, None)

        stored = Token.objects.get(user=agent)
        self.assertEqual(stored.key, service_tokens.digest(legacy_secret))
        response = self.client.get(
            "/api/staff/requests/",
            HTTP_AUTHORIZATION=f"Token {legacy_secret}",
        )
        self.assertEqual(response.status_code, 200)


class IdentityStatusShowsExpiryTests(TestCase):
    def test_the_settings_status_names_when_each_token_stops_working(self):
        from apps.records import service_identities

        agent = _readonly_agent("mcp-status")
        service_tokens.issue(agent)
        created = Token.objects.get(user=agent).created

        accounts = dict(service_identities.integration_identity_statuses())
        rows = [
            account
            for definition_accounts in accounts.values()
            for account in definition_accounts
            if account.username == "mcp-status"
        ]

        self.assertEqual(rows[0].token_expires_at, created + timedelta(days=365))


class PlaintextLookupIsGoneTests(TestCase):
    def test_no_view_or_default_authenticates_by_raw_stored_key(self):
        """DRF's TokenAuthentication compares the presented value to the stored
        key, which is now a digest: listing it anywhere would let a database
        reader replay the digest. Only the hashing subclass may be used."""
        import ast
        from pathlib import Path

        from django.conf import settings
        from rest_framework.authentication import TokenAuthentication

        from apps.api.authentication import HashedServiceTokenAuthentication

        self.assertNotIn(
            "rest_framework.authentication.TokenAuthentication",
            settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"],
        )
        offenders = [
            str(path)
            for path in Path(settings.BASE_DIR, "apps").rglob("*.py")
            if "tests" not in path.parts and "migrations" not in path.parts
            for node in ast.walk(ast.parse(path.read_text()))
            if (
                isinstance(node, ast.Assign)
                and any(
                    getattr(target, "id", "") == "authentication_classes"
                    for target in node.targets
                )
                and "TokenAuthentication" in {
                    getattr(element, "id", "")
                    for element in getattr(node.value, "elts", [])
                }
            )
        ]
        self.assertEqual(offenders, [])
        self.assertTrue(
            issubclass(HashedServiceTokenAuthentication, TokenAuthentication),
        )
