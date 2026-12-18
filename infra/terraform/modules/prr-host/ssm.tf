# The read-only email diagnostics command (docs/gmail-transport.md).
resource "aws_ssm_document" "email_diagnostics" {
  name            = "${var.repo}-${var.environment}-email-diagnostics"
  document_type   = "Command"
  document_format = "JSON"
  target_type     = "/AWS::EC2::Instance"
  content         = jsonencode(jsondecode(file("${path.module}/email-diagnostics.json")))
}

# The release association: AWS-RunShellScript on the host, which backs up,
# migrates, swaps containers and rolls back on failure (docs/aws-deploy.md).
# Its command still fetches the last release CDK built. The parameters are
# ignored here until the deploy moves to Terraform, which writes them.
resource "aws_ssm_association" "application" {
  association_name                 = "${var.repo}-${var.environment}-application"
  name                             = "AWS-RunShellScript"
  wait_for_success_timeout_seconds = 3600

  targets {
    key    = "InstanceIds"
    values = [aws_instance.host.id]
  }

  lifecycle {
    ignore_changes = [parameters]
  }
}
