output "instance_id" {
  description = "The host's instance ID."
  value       = module.prr.instance_id
}

output "runtime_role_name" {
  description = "role_name for prod in google-identity's aws_runtimes map."
  value       = module.prr.runtime_role_name
}

output "runtime_role_arn" {
  description = "The host's runtime role."
  value       = module.prr.runtime_role_arn
}

output "runtime_secret_arn" {
  description = "The runtime secret container."
  value       = module.prr.runtime_secret_arn
}

output "records_bucket_name" {
  description = "Records bucket."
  value       = module.prr.records_bucket_name
}

output "backups_bucket_name" {
  description = "Write-once backups bucket."
  value       = module.prr.backups_bucket_name
}

output "bedrock_profile_arns" {
  description = "PRR_BEDROCK_PROFILE_ARNS for the release."
  value       = module.prr.bedrock_profile_arns
}

output "email_diagnostics_document_name" {
  description = "Read-only email diagnostics command."
  value       = module.prr.email_diagnostics_document_name
}
