# ABOUTME: PRR production, adopted from the deleted CDK stack psd401-prr-prod.
# ABOUTME: Resources live in modules/prr-host; imports.tf adopts them once.

module "prr" {
  source = "../../modules/prr-host"

  repo                      = var.repo
  application               = var.application
  environment               = var.environment
  owner                     = var.owner
  data_classification       = var.data_classification
  account_id                = var.account_id
  vpc_id                    = var.vpc_id
  subnet_id                 = var.subnet_id
  elastic_ip_allocation_id  = var.elastic_ip_allocation_id
  alarm_email               = var.alarm_email
  advisory_models           = var.advisory_models
  legacy_runtime_secret_arn = var.legacy_runtime_secret_arn
  instance_profile_name     = var.instance_profile_name
  host_ami                  = var.host_ami
  release_id                = var.release_id
  release_archive           = var.release_archive
  release_request           = var.release_request
}
