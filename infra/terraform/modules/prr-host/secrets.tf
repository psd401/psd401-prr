# DJANGO_SECRET_KEY and PRR_SETTINGS_ENCRYPTION_KEY (config/runtime_secrets.py;
# docs/aws-deploy.md, "Runtime secret"). Terraform holds the container only and
# never a value: a new value would strand every encrypted district setting.
# The old psd401-prr/prod/runtime container isn't imported; an AWS account
# admin deletes it once production has run on this one.
resource "aws_secretsmanager_secret" "runtime" {
  #checkov:skip=CKV2_AWS_57:The value is the settings-store encryption key; rotating it strands every encrypted setting (exceptions.yml runtime-secret-not-rotated)
  #checkov:skip=CKV_AWS_149:AWS-managed key; one named role reads it (exceptions.yml runtime-secret-not-rotated)
  name        = "${var.repo}-${var.environment}-runtime"
  description = "Django signing key and settings-store key for the PRR runtime. Copied from the live host, never generated."

  lifecycle {
    prevent_destroy = true
  }
}
