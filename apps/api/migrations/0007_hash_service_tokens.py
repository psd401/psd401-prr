# ABOUTME: Re-key every stored DRF token as its SHA-256 digest so plaintext never rests.
# ABOUTME: Clients keep presenting the same secret; its lifetime restarts at migration.
import hashlib

from django.db import migrations
from django.utils import timezone

DIGEST_LENGTH = 40


def _digest(plaintext):
    return hashlib.sha256(plaintext.encode()).hexdigest()[:DIGEST_LENGTH]


def hash_existing_tokens(apps, schema_editor):
    Token = apps.get_model("authtoken", "Token")
    now = timezone.now()
    for user_id, key in list(Token.objects.values_list("user_id", "key")):
        Token.objects.filter(key=key).delete()
        Token.objects.create(key=_digest(key), user_id=user_id, created=now)


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0006_directstaffrolegrant"),
        ("authtoken", "0004_alter_tokenproxy_options"),
    ]

    operations = [
        migrations.RunPython(hash_existing_tokens, migrations.RunPython.noop),
    ]
