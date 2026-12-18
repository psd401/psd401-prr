# The read-only email diagnostics command (docs/gmail-transport.md).
resource "aws_ssm_document" "email_diagnostics" {
  name            = "${var.repo}-${var.environment}-email-diagnostics"
  document_type   = "Command"
  document_format = "JSON"
  target_type     = "/AWS::EC2::Instance"
  content         = jsonencode(jsondecode(file("${path.module}/email-diagnostics.json")))
}

locals {
  release_command = templatefile("${path.module}/templates/release.sh.tftpl", {
    release_id           = var.release_id
    release_bucket       = aws_s3_bucket.releases.bucket
    release_key          = local.release_key
    bedrock_profile_arns = join(",", [for m in var.advisory_models : "${m}=${aws_bedrock_inference_profile.advisory[m].arn}"])
  })
}

# The release association: AWS-RunShellScript on the host, which backs up,
# migrates, swaps containers and rolls back on failure (docs/aws-deploy.md;
# release.tf). templates/release.sh.tftpl is the command CDK rendered, with
# the release's location and the advisory profiles as its inputs.
resource "aws_ssm_association" "application" {
  association_name                 = "${var.repo}-${var.environment}-application"
  name                             = "AWS-RunShellScript"
  wait_for_success_timeout_seconds = 3600

  targets {
    key    = "InstanceIds"
    values = [aws_instance.host.id]
  }

  # The zip must be in place before the command that fetches it runs.
  depends_on = [aws_s3_object.release]

  parameters = {
    commands         = local.release_command
    executionTimeout = "3300"
  }
}
