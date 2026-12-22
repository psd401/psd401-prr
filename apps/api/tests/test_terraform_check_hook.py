# ABOUTME: Contract for the Terraform PostToolUse hook: fmt and validate run
# ABOUTME: after an edit to a Terraform root, and failures go back to the agent.
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

HOOK = Path(settings.BASE_DIR) / ".claude/hooks/terraform-check.sh"


class TerraformCheckHookTests(SimpleTestCase):
    """The hook's exit codes are its contract with the agent loop: 0 is
    nothing to report, 2 hands the failure back to the agent."""

    def setUp(self):
        if shutil.which("jq") is None:
            self.skipTest("jq is not installed")
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.tf_root = self.root / "infra/terraform/google-identity"
        self.tf_root.mkdir(parents=True)
        self.log = self.root / "calls.log"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        # jq and what the hook needs, without the developer's own terraform.
        self.tools = self.root / "tools"
        self.tools.mkdir()
        for tool in ("jq", "dirname", "tail", "cat"):
            os.symlink(shutil.which(tool) or tool, self.tools / tool)

    def _terraform(self, *, fmt="exit 0", init="exit 0", validate="exit 0"):
        stub = self.bin / "terraform"
        stub.write_text(
            "#!/bin/bash\n"
            f'echo "$PWD $*" >> "{self.log}"\n'
            'case "$1" in\n'
            f"  fmt) {fmt} ;;\n"
            f"  init) {init} ;;\n"
            f"  validate) {validate} ;;\n"
            "esac\n"
        )
        stub.chmod(0o755)

    def _run(self, path, search=None):
        return subprocess.run(
            ["/bin/bash", str(HOOK)],
            input=json.dumps({"tool_input": {"file_path": str(path)}}),
            env={"PATH": search or f"{self.bin}:{self.tools}"},
            capture_output=True,
            text=True,
            check=False,
        )

    def _calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_ignores_files_outside_a_terraform_root(self):
        self._terraform(fmt="exit 1")
        result = self._run(self.root / "apps/records/tasks.py")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(self._calls(), [])

    def test_checks_formatting_then_validates_in_the_edited_root(self):
        self._terraform()
        (self.tf_root / ".terraform").mkdir()
        result = self._run(self.tf_root / "main.tf")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(
            self._calls(),
            [
                f"{self.tf_root} fmt -check -diff",
                f"{self.tf_root} validate -no-color",
            ],
        )

    def test_failures_go_back_to_the_agent(self):
        cases = (
            ({"fmt": "echo '-  a = 1'; exit 3"}, "terraform fmt", "-  a = 1"),
            ({"init": "echo 'registry unreachable'; exit 1"}, "terraform init failed", "registry unreachable"),
            ({"validate": "echo 'Unsupported argument'; exit 1"}, "terraform validate failed", "Unsupported argument"),
        )
        for stub, label, detail in cases:
            with self.subTest(label):
                self._terraform(**stub)
                result = self._run(self.tf_root / "main.tf")
                self.assertEqual(result.returncode, 2)
                self.assertIn(label, result.stderr)
                self.assertIn(detail, result.stderr)

    def test_initializes_without_the_backend_or_a_lockfile_rewrite(self):
        self._terraform()
        self.assertEqual(self._run(self.tf_root / "main.tf").returncode, 0)
        self.assertIn(
            f"{self.tf_root} init -backend=false -input=false -lockfile=readonly -no-color",
            self._calls(),
        )

    def test_says_it_skipped_when_a_tool_is_missing(self):
        for search, tool in ((str(self.tools), "terraform"), ("/nonexistent", "jq")):
            with self.subTest(tool):
                result = self._run(self.tf_root / "main.tf", search)
                self.assertEqual(result.returncode, 0)
                self.assertIn(
                    f"terraform-check hook skipped: {tool} is not installed", result.stderr
                )
