"""Queue again the .msg records declined before the .msg reader existed.

Until the reader landed, every Outlook .msg record was marked UNSUPPORTED
("need a dedicated parser that is not installed"), a state the ten-minute
``build_pending_record_derivatives`` retry never picks up. Moving those rows,
and only those with no rendition, back to PENDING lets that job render them.
The original record is never touched; a .msg the reader still cannot read
goes back to UNSUPPORTED with its new reason. Reversing is a no-op.
"""

from django.db import migrations


def requeue(apps, schema_editor):
    RecordItem = apps.get_model("records", "RecordItem")
    RecordItem.objects.filter(
        derivative_state="unsupported",
        derivative_storage_key="",
        original_filename__iendswith=".msg",
    ).update(derivative_state="pending", derivative_detail="")


class Migration(migrations.Migration):

    dependencies = [
        ("records", "0067_camerahold_release_unconfirmed_label"),
    ]

    operations = [
        migrations.RunPython(requeue, migrations.RunPython.noop),
    ]
