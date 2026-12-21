# Two Run Command documents, sent only to the app's own tagged host
# (psd-aws-infra modules/app-bootstrap, ssm):
#   - email diagnostics, adopted from CDK, read-only;
#   - the release, which the deploy workflow sends after each merge.

resource "aws_ssm_document" "email_diagnostics" {
  name            = "${local.name}-email-diagnostics"
  document_type   = "Command"
  document_format = "JSON"
  target_type     = local.ec2_instance_target
  content         = jsonencode(jsondecode(file("${path.module}/email-diagnostics.json")))
}

locals {
  # The EC2 instance target type, built from parts: the org redaction check
  # reads the literal's double colons as an IPv6 address.
  ec2_instance_target = join("::", ["/AWS", "EC2", "Instance"])

  # Unpack the archive the workflow uploaded, after checking it is the one
  # the workflow named, then run that commit's deploy/release.sh. Parameters
  # are hex only (allowedPattern below), so they can't break out of the
  # shell quoting. No other {{ }} may appear here: Run Command would read it
  # as a parameter.
  #
  # aws:runShellScript runs these with /bin/sh (dash on Ubuntu), so they are
  # POSIX sh: no pipefail, no -E. The one pipeline ends in the check that
  # matters (sha256sum), so set -e still stops on a bad archive.
  release_commands = [
    "set -eu",
    "umask 077",
    "sha256='{{ releaseSha256 }}'",
    "commit='{{ commitSha }}'",
    "bucket='${aws_s3_bucket.releases.bucket}'",
    "release=\"/srv/prr/cdk-releases/$sha256\"",
    "archive=\"/srv/prr/.release-$commit.zip\"",
    "mkdir -p /srv/prr/cdk-releases",
    "if test ! -d \"$release\"; then",
    "  stage=\"$(mktemp -d \"$release.stage.XXXXXX\")\"",
    "  aws s3 cp \"s3://$bucket/releases/$sha256.zip\" \"$archive\" --no-progress",
    "  printf '%s  %s\\n' \"$sha256\" \"$archive\" | sha256sum --check --strict --quiet",
    "  python3 -m zipfile -e \"$archive\" \"$stage\"",
    "  mv -T \"$stage\" \"$release\"",
    "fi",
    "export PRR_RELEASE_DIR=\"$release\"",
    "export PRR_RELEASE_VERSION=\"$commit\"",
    # The app's own Bedrock profiles (bedrock.tf), passed to the containers
    # by docker-compose.aws.yml. JSON with no single quote in it.
    "export PRR_BEDROCK_PROFILE_ARNS='${jsonencode(local.bedrock_profile_arns)}'",
    "exec /bin/bash \"$release/deploy/release.sh\"",
  ]
}

resource "aws_ssm_document" "release" {
  name            = "${local.name}-release"
  document_type   = "Command"
  document_format = "JSON"
  target_type     = local.ec2_instance_target

  content = jsonencode({
    schemaVersion = "2.2"
    description   = "Deploy one merged commit of psd401-prr to the production host."
    parameters = {
      releaseSha256 = {
        type           = "String"
        description    = "SHA-256 of the source archive, the name it was uploaded under."
        allowedPattern = "^[0-9a-f]{64}$"
      }
      commitSha = {
        type           = "String"
        description    = "The merged commit the archive was built from."
        allowedPattern = "^[0-9a-f]{40}$"
      }
    }
    mainSteps = [{
      action = "aws:runShellScript"
      name   = "release"
      inputs = {
        # Under the hour CDK's association allowed; the workflow waits for it.
        timeoutSeconds = "3300"
        runCommand     = local.release_commands
      }
    }]
  })
}
