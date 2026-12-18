"""The host's release pull (infra/aws/run-release-pull.sh).

After the move to Terraform, a merge's apply writes the release zip and a
pointer to the releases bucket, and the host's timer deploys it (CIO
decision, 2026-12-18: no Systems Manager association reaches the host).
These run the script against a fake `aws` and a fake release.
"""

import hashlib
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

RELEASE_ID = "0123456789abcdef0123456789abcdef01234567"
FAKE_AWS = r"""
aws() {
  local verb="$2" bucket="" key="" body="" out=""
  shift 2
  while [ $# -gt 0 ]; do
    case "$1" in
      --bucket) bucket="$2"; shift 2 ;;
      --key) key="$2"; shift 2 ;;
      --body) body="$2"; shift 2 ;;
      --content-type) shift 2 ;;
      *) out="$1"; shift ;;
    esac
  done
  case "$verb" in
    get-object)
      if [ -n "${FAKE_AWS_ERROR:-}" ]; then echo "An error occurred ($FAKE_AWS_ERROR) when calling the GetObject operation" >&2; return 254; fi
      if [ ! -d "$FAKE_S3/$bucket" ]; then echo "An error occurred (NoSuchBucket) when calling the GetObject operation" >&2; return 254; fi
      if [ -f "$FAKE_S3/$bucket/$key" ]; then cp "$FAKE_S3/$bucket/$key" "$out"; return 0; fi
      echo "An error occurred (NoSuchKey) when calling the GetObject operation" >&2; return 254 ;;
    put-object)
      mkdir -p "$(dirname "$FAKE_S3/$bucket/$key")"; cp "$body" "$FAKE_S3/$bucket/$key" ;;
  esac
}
flock() { :; }
source "$1"
"""


class ReleasePullTests(SimpleTestCase):
    def setUp(self):
        self.root = Path(settings.BASE_DIR)
        self.script = self.root / "infra" / "aws" / "run-release-pull.sh"
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.s3 = self.directory / "s3"
        self.bucket = self.s3 / "psd401-prr-releases-prod"
        self.bucket.mkdir(parents=True)
        self.state = self.directory / "state"
        self.releases = self.directory / "releases"
        self.ran = self.directory / "ran"

    def tearDown(self):
        self.temporary.cleanup()

    def _release_zip(self, exit_code=0):
        archive = self.directory / "release.zip"
        script = (
            "#!/bin/bash\n"
            f'printf "%s %s %s %s\\n" "$PRR_RELEASE_ID" "$PRR_RELEASE_BUCKET" '
            f'"$PRR_RELEASE_KEY" "$PRR_RELEASE_BEDROCK_PROFILE_ARNS" >> "{self.ran}"\n'
            f"exit {exit_code}\n"
        )
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("infra/aws/prr-release.sh", script)
        data = archive.read_bytes()
        (self.bucket / "releases").mkdir(exist_ok=True)
        (self.bucket / "releases" / f"{RELEASE_ID}.zip").write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def _pointer(self, **overrides):
        pointer = {
            "request_id": "123456-1",
            "release_id": RELEASE_ID,
            "key": f"releases/{RELEASE_ID}.zip",
            "sha256": "0" * 64,
            "bedrock_profile_arns": "us.model=arn:aws:bedrock:us-west-2:1:application-inference-profile/x",
        }
        pointer.update(overrides)
        (self.bucket / "current.json").write_text(json.dumps(pointer), encoding="utf-8")
        return pointer

    def _run(self, **extra):
        environment = os.environ.copy()
        environment.update(extra)
        environment.update(
            {
                "FAKE_S3": str(self.s3),
                "PRR_RELEASE_PULL_STATE_DIR": str(self.state),
                "PRR_RELEASES_DIR": str(self.releases),
            }
        )
        return subprocess.run(
            ["/bin/bash", "-c", FAKE_AWS, "pull-test", str(self.script)],
            check=False,
            capture_output=True,
            env=environment,
            text=True,
        )

    def _status(self, request_id="123456-1"):
        path = self.bucket / "status" / f"{request_id}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def _runs(self):
        return self.ran.read_text(encoding="utf-8").splitlines() if self.ran.exists() else []

    def test_no_pointer_is_quiet_and_does_nothing(self):
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout + result.stderr, "")
        self.assertEqual(self._runs(), [])

    def test_no_bucket_is_quiet_before_the_move(self):
        self.bucket.rmdir()
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout + result.stderr, "")

    def test_a_missing_bucket_fails_loudly_once_a_pointer_was_read(self):
        self._pointer(sha256=self._release_zip())
        self._run()
        for path in sorted(self.bucket.rglob("*"), reverse=True):
            path.unlink() if path.is_file() else path.rmdir()
        self.bucket.rmdir()
        result = self._run()
        self.assertEqual(result.returncode, 69)
        self.assertIn("NoSuchBucket", result.stderr)

    def test_a_denied_pointer_is_logged_but_does_not_fail_before_the_move(self):
        result = self._run(FAKE_AWS_ERROR="AccessDenied")
        self.assertEqual(result.returncode, 0)
        self.assertIn("AccessDenied", result.stderr)

    def test_a_denied_pointer_fails_loudly_after_the_move(self):
        self._pointer(sha256=self._release_zip())
        self._run()
        result = self._run(FAKE_AWS_ERROR="AccessDenied")
        self.assertEqual(result.returncode, 69)
        self.assertIn("AccessDenied", result.stderr)

    def test_an_interrupted_request_is_reported_on_the_next_run(self):
        self._pointer(sha256=self._release_zip())
        self.state.mkdir()
        (self.state / "handled").write_text("123456-1\n", encoding="utf-8")
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._runs(), [])
        status = self._status()
        self.assertEqual(status["result"], "failed")
        self.assertEqual(status["exit_code"], 70)
        self._run()
        self.assertEqual(self._runs(), [])

    def test_a_terminated_release_is_reported(self):
        archive = self.directory / "release.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("infra/aws/prr-release.sh", "#!/bin/bash\nkill -TERM $PPID\nsleep 5\n")
        data = archive.read_bytes()
        (self.bucket / "releases").mkdir(exist_ok=True)
        (self.bucket / "releases" / f"{RELEASE_ID}.zip").write_bytes(data)
        self._pointer(sha256=hashlib.sha256(data).hexdigest())
        result = self._run()
        self.assertEqual(result.returncode, 143)
        status = self._status()
        self.assertEqual(status["result"], "failed")
        self.assertEqual(status["exit_code"], 143)

    def test_a_new_release_runs_its_own_script_and_reports_success(self):
        pointer = self._pointer(sha256=self._release_zip())
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self._runs(),
            [f"{RELEASE_ID} psd401-prr-releases-prod {pointer['key']} {pointer['bedrock_profile_arns']}"],
        )
        status = self._status()
        self.assertEqual(status["result"], "succeeded")
        self.assertEqual(status["release_id"], RELEASE_ID)
        self.assertEqual(status["exit_code"], 0)

    def test_a_request_runs_once(self):
        self._pointer(sha256=self._release_zip())
        self._run()
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self._runs()), 1)

    def test_a_new_request_for_the_same_commit_runs_again(self):
        digest = self._release_zip()
        self._pointer(sha256=digest)
        self._run()
        self._pointer(sha256=digest, request_id="123456-2")
        self._run()
        self.assertEqual(len(self._runs()), 2)
        self.assertEqual(self._status("123456-2")["result"], "succeeded")

    def test_an_archive_that_does_not_match_is_not_run(self):
        self._release_zip()
        self._pointer(sha256="f" * 64)
        result = self._run()
        self.assertEqual(result.returncode, 65)
        self.assertEqual(self._runs(), [])
        self.assertEqual(self._status()["result"], "failed")

    def test_a_failed_release_is_reported_with_its_exit_code(self):
        self._pointer(sha256=self._release_zip(exit_code=3))
        result = self._run()
        self.assertEqual(result.returncode, 3)
        status = self._status()
        self.assertEqual(status["result"], "failed")
        self.assertEqual(status["exit_code"], 3)

    def test_a_malformed_pointer_runs_nothing(self):
        digest = self._release_zip()
        cases = (
            {"key": "releases/../../etc/passwd"},
            {"release_id": "main"},
            {"request_id": "1; rm -rf /"},
            {"bedrock_profile_arns": "$(reboot)"},
        )
        for override in cases:
            with self.subTest(override=override):
                self._pointer(sha256=digest, **override)
                result = self._run()
                self.assertEqual(result.returncode, 65)
                self.assertEqual(self._runs(), [])

    def test_units_run_the_pull_as_root_every_minute(self):
        aws = self.root / "infra" / "aws"
        service = (aws / "prr-release-pull@.service").read_text(encoding="utf-8")
        timer = (aws / "prr-release-pull@.timer").read_text(encoding="utf-8")
        self.assertIn("ExecStart=/usr/local/sbin/prr-run-release-pull", service)
        self.assertIn("User=root", service)
        self.assertIn("Environment=PRR_ENVIRONMENT=%i", service)
        self.assertIn("OnUnitActiveSec=1min", timer)

    def test_ci_shellchecks_the_release_pull(self):
        workflow = (self.root / ".github" / "workflows" / "ci.yml").read_text()
        self.assertIn("infra/aws/run-release-pull.sh", workflow)
