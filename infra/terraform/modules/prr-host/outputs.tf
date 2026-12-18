# What the CDK stack exported, for what still reads it: the google-identity
# root's aws_runtimes map takes the role name, and the release writes the
# advisory profile map into .env.app as PRR_BEDROCK_PROFILE_ARNS. Names are
# built from variables only, so the root's import blocks can use them.

output "instance_id" {
  description = "The host's instance ID."
  value       = aws_instance.host.id
}

output "security_group_id" {
  description = "The host's security group."
  value       = aws_security_group.host.id
}

output "runtime_role_name" {
  description = "role_name for this environment in google-identity's aws_runtimes map."
  value       = aws_iam_role.runtime.name
}

output "runtime_role_arn" {
  description = "The host's runtime role."
  value       = aws_iam_role.runtime.arn
}

output "runtime_secret_arn" {
  description = "The runtime secret container (docs/aws-deploy.md, \"Runtime secret\")."
  value       = aws_secretsmanager_secret.runtime.arn
}

output "records_bucket_name" {
  description = "Records bucket."
  value       = aws_s3_bucket.this["records"].bucket
}

output "backups_bucket_name" {
  description = "Write-once backups bucket."
  value       = aws_s3_bucket.this["backups"].bucket
}

output "bedrock_profile_arns" {
  description = "PRR_BEDROCK_PROFILE_ARNS: model=application profile ARN pairs (config/bedrock_profiles.py)."
  value       = join(",", [for m in var.advisory_models : "${m}=${aws_bedrock_inference_profile.advisory[m].arn}"])
}

output "alarm_names" {
  description = "The four health alarms, by key."
  value       = { for k, a in local.alarms : k => "${var.repo}-${var.environment}-${a.name}" }
}

output "bucket_names" {
  description = "The three buckets, by key."
  value       = local.buckets
}

output "email_diagnostics_document_name" {
  description = "Read-only email diagnostics command (docs/gmail-transport.md)."
  value       = aws_ssm_document.email_diagnostics.name
}

output "advisory_profile_names" {
  description = "Application inference profile name for each advisory model."
  value       = local.advisory_profile_names
}

output "releases_bucket_name" {
  description = "Where CI uploads each release zip."
  value       = aws_s3_bucket.releases.bucket
}
