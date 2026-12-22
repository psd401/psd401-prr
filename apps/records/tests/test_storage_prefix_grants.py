"""Every storage prefix the application uses must be granted to the host role.

This exists because the opposite happened. `quarantine/legacy-files/` and
`derivatives/` were registered in the application and shipped without being
added to the runtime role's S3 policy. Nothing failed in any test suite: the
tests stub the object store, so the gap only appears in production, at the
moment a migration writes its first quarantined file or a reviewer asks for a
rendition of a Word document.

A prefix is a two-sided contract. Asserting one side against the other is the
only place that mismatch is visible before a deployment.
"""
import re
from pathlib import Path

from django.test import TestCase

from apps import secure_files
from apps.records import storage

HOST_ROLE = Path(__file__).resolve().parents[3] / "infra/terraform/prod/iam.tf"


def _listed(name: str) -> set[str]:
    """The quoted prefixes in one ``locals`` list of the host role's policy."""
    block = re.search(rf"^  {name} = (?:concat\(.*?)?\[(.*?)^  \]", HOST_ROLE.read_text(), re.DOTALL | re.MULTILINE)
    assert block, f"{name} not found in infra/terraform/prod/iam.tf"
    return {f"{value}/" for value in re.findall(r'"([^"]+)"', block.group(1))}


def _granted_prefixes() -> set[str]:
    """Prefixes the host role may read and write (record_prefixes starts with
    every quarantine prefix)."""
    return _listed("quarantine_prefixes") | _listed("record_prefixes")


class StoragePrefixGrantTests(TestCase):
    def test_every_retained_object_prefix_is_granted(self):
        granted = _granted_prefixes()
        for prefix in storage._ALLOWED_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertIn(
                    prefix,
                    granted,
                    f"{prefix!r} is a generated storage prefix but the runtime "
                    "role cannot write it. Add it to record_prefixes "
                    "in infra/terraform/prod/iam.tf.",
                )

    def test_every_quarantine_prefix_is_granted(self):
        granted = _listed("quarantine_prefixes")
        for prefix in secure_files._QUARANTINE_KEY_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertIn(
                    prefix,
                    granted,
                    f"{prefix!r} is a quarantine prefix but the runtime role "
                    "cannot write or delete it. Add it to quarantine_prefixes "
                    "in infra/terraform/prod/iam.tf.",
                )
