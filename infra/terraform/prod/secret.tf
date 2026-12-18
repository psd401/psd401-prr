# The Django signing key and the settings-store key (config/runtime_secrets.py).
# psd-aws-infra's boundaries reach only secrets named psd401-prr-*, so this
# replaces CDK's psd401-prr/prod/runtime. Terraform makes the container and
# never a value: a person copies the value from the old secret before the
# release that points PRR_RUNTIME_SECRET_ID here (ADR 0005, step 6). A
# generated value would sign out every session and make the encrypted
# district settings unreadable.
resource "aws_secretsmanager_secret" "runtime" {
  # checkov:skip=CKV2_AWS_57:Rotation is a person's procedure (exceptions.yml#prr-runtime-secret)
  # checkov:skip=CKV_AWS_149:AWS managed key, as under CDK (exceptions.yml#prr-runtime-secret)
  name        = "${local.name}-runtime"
  description = "Django signing key and settings-store key for the PRR runtime. Copied from the live host, never generated."

  lifecycle {
    prevent_destroy = true
  }
}
