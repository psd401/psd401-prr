# ABOUTME: Drops the stored rows of the two retired break-glass switches, and
# ABOUTME: moves a production site stored in local mode to Google, on the record.
from django.conf import settings
from django.db import migrations

RETIRED_KEYS = ("PRR_ENABLE_ADMIN", "PRR_BREAK_GLASS_PASSWORD_AUTH")


def drop_retired_switches(apps, schema_editor):
    AppSetting = apps.get_model("configuration", "AppSetting")
    AppSettingChange = apps.get_model("configuration", "AppSettingChange")
    # Their change history (AppSettingChange) is append-only and stays.
    AppSetting.objects.filter(key__in=RETIRED_KEYS).delete()
    if settings.PRR_DEPLOYMENT_MODE != "production":
        return
    # Production no longer accepts a password at all, so a stored local mode
    # would be a site nobody can sign in to. Google is the only way in.
    if AppSetting.objects.filter(key="PRR_AUTH_MODE", value="local").update(
        value="google"
    ):
        AppSettingChange.objects.create(
            key="PRR_AUTH_MODE",
            old_value="local",
            new_value="google",
            reason=(
                "Production does not accept password sign-in (psd-dev-standards "
                "standard 19 rule 1); the break-glass password door was removed."
            ),
            actor=None,
            source="system_import",
        )


class Migration(migrations.Migration):
    dependencies = [
        ("configuration", "0003_reseal_secrets_aes_gcm"),
    ]

    operations = [
        migrations.RunPython(drop_retired_switches, migrations.RunPython.noop),
    ]
