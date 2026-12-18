# ABOUTME: Drops the stored rows of the two retired break-glass switches; their
# ABOUTME: change history (AppSettingChange) is append-only and stays.
from django.db import migrations

RETIRED_KEYS = ("PRR_ENABLE_ADMIN", "PRR_BREAK_GLASS_PASSWORD_AUTH")


def drop_retired_switches(apps, schema_editor):
    AppSetting = apps.get_model("configuration", "AppSetting")
    AppSetting.objects.filter(key__in=RETIRED_KEYS).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("configuration", "0003_reseal_secrets_aes_gcm"),
    ]

    operations = [
        migrations.RunPython(drop_retired_switches, migrations.RunPython.noop),
    ]
