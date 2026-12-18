# ABOUTME: Re-seal stored settings secrets from Fernet (AES-128) to AES-256-GCM.
# ABOUTME: A row this key cannot open is left exactly as it was for verify to report.
from django.db import migrations


def reseal_legacy_secrets(apps, schema_editor):
    from apps.configuration import secrets

    AppSecret = apps.get_model("configuration", "AppSecret")
    for row in AppSecret.objects.exclude(ciphertext=""):
        if not secrets.is_legacy(row.ciphertext):
            continue
        try:
            plaintext = secrets.decrypt(row.ciphertext)
        except secrets.SecretUnreadable:
            continue
        AppSecret.objects.filter(pk=row.pk).update(
            ciphertext=secrets.encrypt(plaintext),
        )


class Migration(migrations.Migration):
    dependencies = [
        ("configuration", "0002_settingverification_appsecret"),
    ]

    operations = [
        migrations.RunPython(reseal_legacy_secrets, migrations.RunPython.noop),
    ]
