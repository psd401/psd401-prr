# ABOUTME: Stored settings secrets are sealed with AES-256-GCM (CNSA 2.0 strength);
# ABOUTME: older Fernet (AES-128) rows still open and are re-sealed in place.
from importlib import import_module

from cryptography.fernet import Fernet
from django.apps import apps as django_apps
from django.test import SimpleTestCase, TestCase, override_settings

from apps.configuration import secrets
from apps.configuration.models import AppSecret

# Not a credential: HKDF input for these tests only.
KEY = "-".join(["material"] * 8)


@override_settings(SECRET_KEY=KEY, PRR_SETTINGS_ENCRYPTION_KEY="")
class AesGcmSealTests(SimpleTestCase):
    def test_new_secrets_are_sealed_with_aes_256_gcm(self):
        sealed = secrets.encrypt("client-secret-value")

        self.assertTrue(sealed.startswith("v2:"))
        self.assertEqual(secrets.decrypt(sealed), "client-secret-value")

    def test_each_seal_uses_a_fresh_nonce(self):
        self.assertNotEqual(secrets.encrypt("same"), secrets.encrypt("same"))

    def test_a_tampered_seal_does_not_open(self):
        sealed = secrets.encrypt("client-secret-value")
        tampered = sealed[:-4] + ("AAAA" if not sealed.endswith("AAAA") else "BBBB")

        with self.assertRaises(secrets.SecretUnreadable):
            secrets.decrypt(tampered)

    def test_a_legacy_fernet_row_still_opens(self):
        legacy = Fernet(secrets._fernet_key()).encrypt(b"old-value").decode()

        self.assertEqual(secrets.decrypt(legacy), "old-value")
        self.assertTrue(secrets.is_legacy(legacy))
        self.assertFalse(secrets.is_legacy(secrets.encrypt("x")))

    def test_another_key_cannot_open_a_seal(self):
        sealed = secrets.encrypt("client-secret-value")

        with override_settings(SECRET_KEY="a-different-key-" * 4):
            with self.assertRaises(secrets.SecretUnreadable):
                secrets.decrypt(sealed)


@override_settings(SECRET_KEY=KEY, PRR_SETTINGS_ENCRYPTION_KEY="")
class LegacyRowsAreResealedTests(TestCase):
    def test_the_migration_reseals_fernet_rows_and_leaves_unreadable_ones(self):
        legacy = Fernet(secrets._fernet_key()).encrypt(b"oidc-secret").decode()
        AppSecret.objects.create(key="A", ciphertext=legacy, fingerprint="f")
        AppSecret.objects.create(key="B", ciphertext="garbage", fingerprint="f")
        AppSecret.objects.create(key="C", ciphertext="", fingerprint="f")
        migration = import_module(
            "apps.configuration.migrations.0003_reseal_secrets_aes_gcm",
        )

        migration.reseal_legacy_secrets(django_apps, None)

        resealed = AppSecret.objects.get(key="A").ciphertext
        self.assertTrue(resealed.startswith("v2:"))
        self.assertEqual(secrets.decrypt(resealed), "oidc-secret")
        self.assertEqual(AppSecret.objects.get(key="B").ciphertext, "garbage")
        self.assertEqual(AppSecret.objects.get(key="C").ciphertext, "")
