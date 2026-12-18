# Adoption of the resources the CDK stack psd401-prr-prod built, after the
# stack was deleted with every resource retained (psd-dev-standards standard
# 08, "Migrating from CDK to Terraform"; docs/aws-deploy.md, "Moving
# production to Terraform"). The first plan must show these imports and no
# other change. Once applied, these blocks do nothing and a later change
# removes them.
#
# Left out on purpose:
# - psd401-prr/prod/runtime, the secret's first name: deleted by hand once
#   production has run on psd401-prr-prod-runtime.
# - The DLM snapshot policy and its role: an app repo writes no DLM (standard
#   08, "Backups"); they're deleted by hand once psd:backup is on the host.
# - CDKMetadata, which isn't an AWS resource.

locals {
  alarms_topic_arn = "arn:aws:sns:us-west-2:${var.account_id}:${var.repo}-${var.environment}-alarms"
  # CloudFormation's inline security group rules have IDs only in EC2.
  host_rule_ids = {
    for id, rule in data.aws_vpc_security_group_rule.host :
    (rule.is_egress ? "egress" : tostring(rule.from_port)) => id
  }
  application_profile_ids = {
    for p in data.aws_bedrock_inference_profiles.application.inference_profile_summaries :
    p.inference_profile_name => p.inference_profile_id
  }
}

data "aws_security_group" "host" {
  vpc_id = var.vpc_id
  name   = "${var.repo}-${var.environment}"
}

data "aws_vpc_security_group_rules" "host" {
  filter {
    name   = "group-id"
    values = [data.aws_security_group.host.id]
  }
}

data "aws_vpc_security_group_rule" "host" {
  for_each               = toset(data.aws_vpc_security_group_rules.host.ids)
  security_group_rule_id = each.value
}

data "aws_eip" "host" {
  id = var.elastic_ip_allocation_id
}

data "aws_secretsmanager_secret" "runtime" {
  name = "${var.repo}-${var.environment}-runtime"
}

data "aws_bedrock_inference_profiles" "application" {
  type = "APPLICATION"
}

import {
  for_each = module.prr.bucket_names
  to       = module.prr.aws_s3_bucket.this[each.key]
  id       = each.value
}

import {
  for_each = module.prr.bucket_names
  to       = module.prr.aws_s3_bucket_versioning.this[each.key]
  id       = each.value
}

import {
  for_each = module.prr.bucket_names
  to       = module.prr.aws_s3_bucket_server_side_encryption_configuration.this[each.key]
  id       = each.value
}

import {
  for_each = module.prr.bucket_names
  to       = module.prr.aws_s3_bucket_public_access_block.this[each.key]
  id       = each.value
}

import {
  for_each = module.prr.bucket_names
  to       = module.prr.aws_s3_bucket_policy.this[each.key]
  id       = each.value
}

import {
  to = module.prr.aws_s3_bucket_ownership_controls.access_logs
  id = module.prr.bucket_names.access_logs
}

import {
  for_each = toset(["records", "backups"])
  to       = module.prr.aws_s3_bucket_logging.this[each.key]
  id       = module.prr.bucket_names[each.key]
}

import {
  to = module.prr.aws_s3_bucket_object_lock_configuration.backups
  id = module.prr.bucket_names.backups
}

import {
  to = module.prr.aws_secretsmanager_secret.runtime
  id = data.aws_secretsmanager_secret.runtime.arn
}

import {
  to = module.prr.aws_iam_role.runtime
  id = "${var.repo}-${var.environment}-runtime"
}

import {
  to = module.prr.aws_iam_role_policy.runtime
  id = "${var.repo}-${var.environment}-runtime:RuntimeRoleDefaultPolicy31263C89"
}

import {
  to = module.prr.aws_iam_instance_profile.runtime
  id = var.instance_profile_name
}

import {
  to = module.prr.aws_security_group.host
  id = data.aws_security_group.host.id
}

import {
  to = module.prr.aws_vpc_security_group_ingress_rule.http
  id = local.host_rule_ids["80"]
}

import {
  to = module.prr.aws_vpc_security_group_ingress_rule.https
  id = local.host_rule_ids["443"]
}

import {
  to = module.prr.aws_vpc_security_group_egress_rule.all
  id = local.host_rule_ids["egress"]
}

import {
  to = module.prr.aws_key_pair.host
  id = "${var.repo}-${var.environment}"
}

import {
  to = module.prr.aws_instance.host
  id = var.instance_id
}

import {
  to = module.prr.aws_eip_association.host
  id = data.aws_eip.host.association_id
}

import {
  for_each = toset(var.advisory_models)
  to       = module.prr.aws_bedrock_inference_profile.advisory[each.value]
  id       = local.application_profile_ids[module.prr.advisory_profile_names[each.value]]
}

import {
  to = module.prr.aws_ssm_document.email_diagnostics
  id = "${var.repo}-${var.environment}-email-diagnostics"
}

import {
  to = module.prr.aws_ssm_association.application
  id = var.application_association_id
}

import {
  to = module.prr.aws_sns_topic.alarms
  id = local.alarms_topic_arn
}

import {
  to = module.prr.aws_sns_topic_policy.alarms
  id = local.alarms_topic_arn
}

import {
  to = module.prr.aws_sns_topic_subscription.alarms_email
  id = var.alarm_subscription_arn
}

import {
  for_each = module.prr.alarm_names
  to       = module.prr.aws_cloudwatch_metric_alarm.this[each.key]
  id       = each.value
}
