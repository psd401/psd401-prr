"""Contracts for the Terraform production root and the GitHub deploy (ADR 0005).

The plan and the reviewer read what Terraform will change; these tests hold
the parts a plan does not show: that a merge deploys only behind the prod
environment, that the host can never be replaced by an apply, that the
release command cannot be handed anything but hex, and that the release
script refuses to run on anything the command did not unpack.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import yaml
from django.conf import settings
from django.test import SimpleTestCase

ROOT = Path(settings.BASE_DIR)
TF = ROOT / "infra/terraform/prod"


def _tf(name):
    return (TF / name).read_text(encoding="utf-8")


def _resource(text, kind, name):
    """The body of one resource block, up to the next top-level block."""
    match = re.search(
        rf'^resource "{kind}" "{name}" \{{\n(.*?)^\}}', text, flags=re.MULTILINE | re.DOTALL
    )
    if match is None:
        raise AssertionError(f"No resource {kind}.{name}")
    return match.group(1)


def _squeezed(text):
    """Terraform aligns its equals signs; compare without the padding."""
    return re.sub(r"[ \t]+", " ", text)


def _host_statements():
    """The host role's policy statements by sid."""
    match = re.search(
        r'^data "aws_iam_policy_document" "host" \{\n(.*?)^\}',
        _tf("iam.tf"),
        flags=re.MULTILINE | re.DOTALL,
    )
    if match is None:
        raise AssertionError("No policy document for the host role")
    bodies = re.findall(r"^  statement \{\n(.*?)^  \}", match.group(1), flags=re.MULTILINE | re.DOTALL)
    statements = {}
    for body in map(_squeezed, bodies):
        sid = re.search(r'sid = "(\w+)"', body)
        if sid is None or sid.group(1) in statements:
            raise AssertionError("Every host statement needs its own sid")
        statements[sid.group(1)] = body
    return statements


def _actions(statement):
    block = re.search(r"actions = \[(.*?)\]", statement, flags=re.DOTALL)
    if block is None:
        raise AssertionError("Statement has no actions")
    return set(re.findall(r'"([^"]+)"', block.group(1)))


def _granting(statements, prefix):
    """The sids of the statements that grant an action, wildcards included."""
    service = prefix.split(":")[0]
    return {
        sid
        for sid, body in statements.items()
        if any(
            a.startswith(prefix) or ("*" in a and a.split(":")[0] in (service, "*"))
            for a in _actions(body)
        )
    }


class DeployWorkflowTests(SimpleTestCase):
    def setUp(self):
        self.workflow = yaml.safe_load(
            (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        )
        self.jobs = self.workflow["jobs"]

    def test_infrastructure_goes_through_the_org_reusable_pinned_to_a_commit(self):
        prod = self.jobs["prod"]
        self.assertRegex(
            prod["uses"],
            r"^PSD401/\.github/\.github/workflows/reusable-iac-checks\.yml@[0-9a-f]{40}$",
        )
        self.assertEqual(prod["with"]["working_directory"], "infra/terraform/prod")
        self.assertEqual(prod["with"]["environment"], "prod")
        self.assertEqual(prod["with"]["platform"], "aws")

    def test_infrastructure_changes_only_on_a_merge_that_changed_it(self):
        apply = self.jobs["prod"]["with"]["apply"]
        self.assertIn("github.event_name == 'push'", apply)
        self.assertIn("needs.changes.outputs.infra == 'true'", apply)

    def test_a_cancelled_or_failed_push_leaves_its_change_to_the_next(self):
        """A queued Deploy run cancels the one still pending before it, and a
        run can fail. The changes job compares against the last successful
        Deploy on main, not the previous commit, so neither drops a change."""
        changes = self.jobs["changes"]
        self.assertEqual(changes["permissions"], {"contents": "read", "actions": "read"})
        checkout = changes["steps"][0]
        self.assertEqual(checkout["with"]["fetch-depth"], 0)
        run = {s.get("name"): s for s in changes["steps"]}[
            "Did this push change the infrastructure?"
        ]
        self.assertIn("actions/workflows/deploy.yml/runs", run["run"])
        self.assertIn("status=success", run["run"])
        self.assertIn('git diff --name-only "$last" HEAD', run["run"])
        self.assertIn("git merge-base --is-ancestor", run["run"])
        self.assertNotIn("HEAD^", run["run"])

    def test_the_release_runs_only_on_main_behind_the_prod_environment(self):
        release = self.jobs["release"]
        self.assertEqual(release["environment"], "prod")
        self.assertEqual(release["if"], "github.event_name == 'push'")
        self.assertEqual(release["needs"], "prod")
        self.assertEqual(self.workflow["on"]["push"]["branches"], ["main"])
        self.assertEqual(
            release["permissions"], {"contents": "read", "id-token": "write"}
        )

    def test_the_release_holds_no_stored_cloud_key(self):
        text = yaml.safe_dump(self.jobs["release"])
        self.assertNotIn("secrets.", text)
        self.assertIn("vars.AWS_APPLY_ROLE_ARN_PROD", text)
        for step in self.jobs["release"]["steps"]:
            uses = step.get("uses", "")
            if uses:
                with self.subTest(uses=uses):
                    self.assertRegex(uses, r"@[0-9a-f]{40}$")

    def test_production_changes_queue_and_never_cancel(self):
        concurrency = self.workflow["concurrency"]
        self.assertFalse(concurrency["cancel-in-progress"])
        self.assertIn("deploy-prod", concurrency["group"])

    def test_the_release_ships_tracked_files_only_and_names_them_by_hash(self):
        steps = {s.get("name"): s for s in self.jobs["release"]["steps"]}
        build = steps["Build the source archive"]["run"]
        self.assertIn("git archive --format=zip", build)
        self.assertIn("sha256sum", build)
        deploy = steps["Deploy it on the host"]["run"]
        self.assertIn("releaseSha256=$SHA256,commitSha=$COMMIT", deploy)

    def test_the_public_log_never_carries_the_hosts_output(self):
        """The repository is public, so its Actions logs are: only the
        status and the release script's one-word failure codes are shown."""
        deploy = {s.get("name"): s for s in self.jobs["release"]["steps"]}[
            "Deploy it on the host"
        ]["run"]
        self.assertNotIn("StandardOutputContent", deploy)
        self.assertIn("grep -E '^[a-z][a-z0-9_]*$'", deploy)


class ReleaseCommandTests(SimpleTestCase):
    def setUp(self):
        self.ssm = _tf("ssm.tf")

    def test_parameters_accept_hex_only(self):
        self.assertIn('allowedPattern = "^[0-9a-f]{64}$"', self.ssm)
        self.assertIn('allowedPattern = "^[0-9a-f]{40}$"', self.ssm)

    def test_no_other_run_command_placeholder_appears(self):
        """Run Command reads any {{ name }} as a parameter."""
        commands = self.ssm[self.ssm.index("release_commands = [") :]
        commands = commands[: commands.index("\n  ]\n")]
        self.assertEqual(
            sorted(set(re.findall(r"\{\{[^}]*\}\}", commands))),
            ["{{ commitSha }}", "{{ releaseSha256 }}"],
        )

    def test_the_commands_are_posix_sh(self):
        """aws:runShellScript runs the commands with /bin/sh, which is dash
        on Ubuntu; the first release failed on `set -o pipefail`. The
        commands are run here under dash itself, up to the archive download."""
        commands = self.ssm[self.ssm.index("release_commands = [") :]
        commands = commands[: commands.index("\n  ]\n")]
        self.assertNotIn("pipefail", commands)
        lines = re.findall(r'^    "((?:[^"\\]|\\.)*)",?$', commands, re.MULTILINE)
        self.assertEqual(lines[0], "set -eu")
        dash = shutil.which("dash")
        if dash is None:
            self.skipTest("dash is not installed")
        script = "\n".join(json.loads(f'"{line}"') for line in lines)
        result = subprocess.run([dash, "-n"], input=script, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run([dash, "-c", lines[0]], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_archive_is_checked_before_it_is_unpacked(self):
        commands = self.ssm[self.ssm.index("release_commands = [") :]
        self.assertLess(commands.index("sha256sum --check"), commands.index("zipfile -e"))
        self.assertIn('exec /bin/bash \\"$release/deploy/release.sh\\"', commands)


class ReleaseScriptTests(SimpleTestCase):
    script = ROOT / "deploy/release.sh"

    def test_it_parses(self):
        result = subprocess.run(
            ["bash", "-n", str(self.script)], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_it_refuses_a_release_the_command_did_not_name(self):
        for release, version in (
            ("", ""),
            ("/srv/prr/cdk-releases/../../etc", "a" * 40),
            ("/srv/prr/cdk-releases/" + "a" * 64, "not-a-commit"),
        ):
            with self.subTest(release=release, version=version):
                environment = {
                    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                    # Past the host's deployment lock, which this machine lacks.
                    "PRR_CDK_DEPLOYMENT_LOCKED": "1",
                    "PRR_RELEASE_DIR": release,
                    "PRR_RELEASE_VERSION": version,
                }
                result = subprocess.run(
                    ["bash", str(self.script)],
                    env=environment,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertIn("application_release_parameters_invalid", result.stderr)

    def test_a_rollback_uses_a_local_tag_and_pruning_never_forces(self):
        """Compose tries to pull a bare sha256 image, so a rollback given one
        restores nothing. Unforced `docker rmi` leaves an image any container
        still uses."""
        source = self.script.read_text()
        self.assertNotIn('PRR_RELEASE_IMAGE="$previous_image"', source)
        self.assertIn('docker tag "$previous_image" "$rollback_tag"', source)
        self.assertNotIn("docker image prune -a", source)
        self.assertNotRegex(source, r"docker rmi (-f|--force)")

    def test_the_settings_import_sees_the_gmail_activation_overlay(self):
        """The overlay sets the Gmail switches for web, worker and beat only.
        An import in the migrate service would store Gmail off for good."""
        source = self.script.read_text()
        self.assertIn("worker python manage.py import_environment_settings", source)
        self.assertNotIn("release_manage import_environment_settings", source)

    def test_it_keeps_its_safety_steps(self):
        text = self.script.read_text(encoding="utf-8")
        for marker in (
            "/srv/prr/deployment.lock",
            "application_partial_runtime_detected",
            "rollback_tag=",
            "public_intake_asset_unavailable",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)


    def test_a_slow_old_worker_stop_names_itself(self):
        """The release of 2026-12-22 (run 50942933679) ended in timeout's bare
        exit 124 while it waited for the old worker's warm shutdown. The
        stop now gets ten minutes, which covers the derivative batch's
        two-minute budget plus one conversion, and a timeout prints a code."""
        source = self.script.read_text()
        line = next(
            row
            for row in source.splitlines()
            if '"$previous_worker_id" >/dev/null' in row and "docker stop" in row
        )
        self.assertIn("600s docker stop --signal=TERM -t -1", line)
        self.assertIn('echo "previous_worker_stop_timeout" >&2', line)

    def test_a_failed_gmail_poll_check_says_which_wait_ran_out(self):
        """Both post-deploy Gmail waits used to print one code, so a failed
        release (2026-12-22, run 50935952907) could not say whether beat never
        queued a poll or the new worker never finished it. Each wait now
        names itself, and the second reports the tracked task's state."""
        source = self.script.read_text()
        self.assertNotIn("gmail_post_deploy_poll_unavailable", source)
        self.assertIn('echo "gmail_post_deploy_poll_not_queued" >&2', source)
        self.assertIn("gmail_post_deploy_poll_not_completed", source)
        self.assertIn('print("gmail_post_deploy_poll_" + code)', source)
        for state in ("pending", "started", "failure", "retry", "revoked", "not_ok", "not_advanced"):
            self.assertIn(f'"{state}"', source)


class TerraformRootTests(SimpleTestCase):
    def test_the_host_can_never_be_replaced_or_destroyed_by_an_apply(self):
        host = _resource(_tf("host.tf"), "aws_instance", "host")
        self.assertIn("prevent_destroy = true", host)
        self.assertRegex(
            host, r"ignore_changes\s*=\s*\[ami, user_data, user_data_base64, key_name\]"
        )
        self.assertIn("delete_on_termination = false", host)
        self.assertIn("disable_api_termination = true", host)
        self.assertIn('http_tokens                 = "required"', host)

    def test_every_stateful_resource_is_protected(self):
        for name, kind, resource in (
            ("buckets.tf", "aws_s3_bucket", "access_logs"),
            ("buckets.tf", "aws_s3_bucket", "records"),
            ("buckets.tf", "aws_s3_bucket", "backups"),
            ("buckets.tf", "aws_s3_bucket", "releases"),
            ("secret.tf", "aws_secretsmanager_secret", "runtime"),
        ):
            with self.subTest(resource=f"{kind}.{resource}"):
                self.assertIn("prevent_destroy = true", _resource(_tf(name), kind, resource))

    def test_the_runtime_role_carries_the_instance_boundary(self):
        role = _resource(_tf("iam.tf"), "aws_iam_role", "host")
        self.assertIn("psd-boundary-instance-${var.repo}", role)

    def test_every_bucket_is_private_versioned_and_encrypted(self):
        buckets = _tf("buckets.tf")
        made = set(re.findall(r'^resource "aws_s3_bucket" "(\w+)"', buckets, flags=re.MULTILINE))
        listed = re.search(r"^  buckets = \{\n(.*?)^  \}", buckets, flags=re.MULTILINE | re.DOTALL)
        assert listed is not None
        self.assertEqual(
            set(re.findall(r"= aws_s3_bucket\.(\w+)$", listed.group(1), flags=re.MULTILINE)), made
        )
        for kind, expected in (
            ("aws_s3_bucket_versioning", ('status = "Enabled"',)),
            (
                "aws_s3_bucket_server_side_encryption_configuration",
                ('sse_algorithm = "AES256"',),
            ),
            (
                "aws_s3_bucket_public_access_block",
                (
                    "block_public_acls = true",
                    "block_public_policy = true",
                    "ignore_public_acls = true",
                    "restrict_public_buckets = true",
                ),
            ),
            ("aws_s3_bucket_ownership_controls", ('object_ownership = "BucketOwnerEnforced"',)),
            ("aws_s3_bucket_policy", ()),
        ):
            body = _squeezed(_resource(buckets, kind, "all"))
            for line in ("for_each = local.buckets", *expected):
                with self.subTest(kind=kind, line=line):
                    self.assertIn(line, body)

        # No bucket is made in another file, where the list above would miss it.
        everything = "".join(p.read_text(encoding="utf-8") for p in TF.glob("*.tf"))
        self.assertEqual(len(re.findall(r'^resource "aws_s3_bucket" ', everything, flags=re.MULTILINE)), len(made))

    def test_every_backup_object_is_locked_for_thirty_days(self):
        buckets = _tf("buckets.tf")
        self.assertIn(
            "object_lock_enabled = true",
            _squeezed(_resource(buckets, "aws_s3_bucket", "backups")),
        )
        lock = _squeezed(_resource(buckets, "aws_s3_bucket_object_lock_configuration", "backups"))
        self.assertIn("bucket = aws_s3_bucket.backups.id", lock)
        self.assertIn('mode = "COMPLIANCE"', lock)
        self.assertIn("days = 30", lock)

    def test_the_host_policy_grants_exactly_these_statements(self):
        """Every statement is named here, so a new grant has to come through
        this test, and the ones that touch data are pinned word for word."""
        statements = _host_statements()
        self.assertEqual(
            set(statements),
            {
                "RuntimeSecretRead", "SessionManagerAgent", "CommandDocumentsRead",
                "BedrockDataRetentionRead", "BedrockInvokeOwnProfiles",
                "BedrockInvokeThroughOwnProfiles", "RecordObjects", "RecordsVersioningRead",
                "QuarantineVersionsList", "QuarantineDelete", "AppBackupWrite",
                "ReleaseArchiveRead", "OperationalMetrics",
            },
        )
        iam = _tf("iam.tf")
        self.assertEqual(re.findall(r'^resource "aws_iam_role_policy(?:_attachment)?" "(\w+)"', iam, flags=re.MULTILINE), ["host"])
        self.assertNotIn("not_actions", iam)
        self.assertNotIn("not_resources", iam)

    def test_the_host_only_reads_its_own_secret(self):
        statements = _host_statements()
        self.assertEqual(_granting(statements, "secretsmanager:"), {"RuntimeSecretRead"})
        secret = statements["RuntimeSecretRead"]
        self.assertEqual(_actions(secret), {"secretsmanager:GetSecretValue"})
        self.assertIn("resources = [aws_secretsmanager_secret.runtime.arn]", secret)

    def test_the_host_deletes_only_under_the_quarantine_prefixes(self):
        statements = _host_statements()
        self.assertEqual(_granting(statements, "s3:Delete"), {"QuarantineDelete"})
        delete = statements["QuarantineDelete"]
        self.assertEqual(_actions(delete), {"s3:DeleteObject", "s3:DeleteObjectVersion"})
        self.assertIn(
            'resources = [for p in local.quarantine_prefixes : "${local.records_bucket_arn}/${p}/*"]',
            delete,
        )
        block = re.search(r"quarantine_prefixes = \[(.*?)\]", _tf("iam.tf"), flags=re.DOTALL)
        assert block is not None
        self.assertEqual(
            set(re.findall(r'"([^"]+)"', block.group(1))),
            {
                "quarantine/intake",
                "quarantine/correspondence/raw",
                "quarantine/correspondence/attachments",
                "quarantine/vault-messages",
                "quarantine/legacy-files",
                "quarantine/record-uploads",
            },
        )

    def test_the_host_can_only_add_new_encrypted_backups(self):
        statements = _host_statements()
        self.assertEqual(
            {sid for sid, body in statements.items() if "aws_s3_bucket.backups" in body},
            {"AppBackupWrite"},
        )
        backup = statements["AppBackupWrite"]
        self.assertEqual(_actions(backup), {"s3:PutObject"})
        self.assertIn('resources = ["${aws_s3_bucket.backups.arn}/app-backups/*"]', backup)
        self.assertIn(
            'condition { test = "Null" variable = "s3:if-none-match" values = ["false"] }',
            re.sub(r"\s+", " ", backup),
        )
        self.assertIn(
            'condition { test = "StringEquals" variable = "s3:x-amz-server-side-encryption"'
            ' values = ["AES256"] }',
            re.sub(r"\s+", " ", backup),
        )

    def test_only_web_ports_are_open_to_the_host(self):
        """Access to the host is Session Manager only; there is no SSH rule."""
        text = "".join(p.read_text(encoding="utf-8") for p in TF.glob("*.tf"))
        rules = re.findall(
            r'^resource "aws_vpc_security_group_ingress_rule" "\w+" \{\n(.*?)^\}',
            text,
            flags=re.MULTILINE | re.DOTALL,
        )
        ports = sorted(
            tuple(re.findall(r"^  (?:from|to)_port\s+= (\d+)$", rule, flags=re.MULTILINE))
            for rule in rules
        )
        self.assertEqual(ports, [("443", "443"), ("80", "80")])
        self.assertNotIn('resource "aws_security_group_rule"', text)
        self.assertNotRegex(_resource(text, "aws_security_group", "host"), r"(?m)^\s*ingress\b")
        self.assertIn(
            "vpc_security_group_ids = [aws_security_group.host.id]",
            _squeezed(_resource(text, "aws_instance", "host")),
        )

    def test_every_alarm_notifies_the_shared_topic_both_ways(self):
        text = "".join(p.read_text(encoding="utf-8") for p in TF.glob("*.tf"))
        self.assertEqual(
            re.findall(r'^resource "aws_cloudwatch_\w*alarm" "(\w+)"', text, flags=re.MULTILINE),
            ["app"],
        )
        alarm = _squeezed(_resource(text, "aws_cloudwatch_metric_alarm", "app"))
        for line in (
            "for_each = local.alarms",
            "alarm_actions = [local.alerts_topic_arn]",
            "ok_actions = [local.alerts_topic_arn]",
            "treat_missing_data = each.value.missing",
        ):
            self.assertIn(line, alarm)
        self.assertRegex(text, r'alerts_topic_arn = "arn:[^"]*:\$\{var\.alerts_topic_name\}"')
        alarms = _tf("alarms.tf")
        self.assertEqual(
            set(re.findall(r'^      metric\s+= "(\w+)"', alarms, flags=re.MULTILINE)),
            {"AppBackupSuccess", "RootDiskUsedPercent", "GmailInboundPollHealth", "AuditStreamLagSeconds",
             "BackupPostQuantumTls"},
        )
        # Silence pages, except where the backup alarm already covers it.
        self.assertEqual(
            re.findall(r'^      missing\s+= "(\w+)"', alarms, flags=re.MULTILINE),
            ["breaching"] * 4 + ["notBreaching"],
        )
        self.assertLess(
            alarms.index('"BackupPostQuantumTls"'), alarms.index('"notBreaching"')
        )

    def test_the_secret_value_is_never_in_terraform(self):
        text = "".join(p.read_text(encoding="utf-8") for p in TF.glob("*.tf"))
        self.assertNotIn("aws_secretsmanager_secret_version", text)
        self.assertNotIn("random_password", text)

    def test_no_account_id_or_address_is_committed(self):
        """standards/08 redaction check: the repository is public."""
        for path in sorted(TF.iterdir()):
            if path.is_file() and path.name != ".terraform.lock.hcl":
                text = path.read_text(encoding="utf-8")
                with self.subTest(path=path.name):
                    self.assertIsNone(re.search(r"(?<![0-9A-Za-z])[0-9]{12}(?![0-9A-Za-z])", text))
                    self.assertIsNone(re.search(r"arn:aws[a-z-]*:[a-z0-9-]+:[a-z0-9-]*:[0-9]{12}:", text))

    def test_the_profiles_match_the_models_the_settings_offer(self):
        from apps.configuration.registry import BEDROCK_PROFILES

        bedrock = _tf("bedrock.tf")
        block = bedrock[bedrock.index("advisory_models = {") :]
        block = block[: block.index("\n  }\n")]
        self.assertEqual(set(re.findall(r'^\s+"(us\.[^"]+)"\s+=', block, flags=re.MULTILINE)), set(BEDROCK_PROFILES))


class ComposeTests(SimpleTestCase):
    def setUp(self):
        self.overlay = yaml.safe_load(
            (ROOT / "docker-compose.aws.yml").read_text(encoding="utf-8")
        )

    def test_the_containers_read_the_terraform_secret(self):
        self.assertEqual(
            self.overlay["x-app-runtime"]["PRR_RUNTIME_SECRET_ID"],
            "psd401-prr-prod-runtime",
        )
        self.assertIn("${local.name}-runtime", _tf("secret.tf"))

    def test_the_containers_receive_the_apps_bedrock_profiles(self):
        self.assertEqual(
            self.overlay["x-advisory-ai"]["PRR_BEDROCK_PROFILE_ARNS"],
            "${PRR_BEDROCK_PROFILE_ARNS:-}",
        )
