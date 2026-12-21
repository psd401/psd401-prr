# Adoption of the resources CDK made, in place (standard 08, "Migrating from
# CDK to Terraform"; ADR 0005). Applied once, after a person deletes the
# CloudFormation stack psd401-prr-prod (every resource below is Retain), and
# removed in the next change. The first plan must show these imports and
# only the changes listed in ADR 0005, "First plan".

import {
  to = aws_security_group.host
  id = "sg-04d76ab8ca6395020"
}

import {
  to = aws_vpc_security_group_ingress_rule.https
  id = "sgr-021183b8e88c37d54"
}

import {
  to = aws_vpc_security_group_ingress_rule.http
  id = "sgr-0e3102569f98a03a5"
}

import {
  to = aws_vpc_security_group_egress_rule.all
  id = "sgr-079950b481329ae41"
}

import {
  to = aws_instance.host
  id = "i-016ee26e06547aa82"
}

import {
  to = aws_eip_association.host
  id = "eipassoc-094c63fd3ce90af7a"
}

import {
  to = aws_s3_bucket.access_logs
  id = "psd401-prr-access-logs-prod"
}

import {
  to = aws_s3_bucket.records
  id = "psd401-prr-records-prod"
}

import {
  to = aws_s3_bucket.backups
  id = "psd401-prr-backups-prod"
}

# Each bucket's settings, one import per setting. The releases bucket is new.
locals {
  adopted_buckets = {
    access_logs = "psd401-prr-access-logs-prod"
    records     = "psd401-prr-records-prod"
    backups     = "psd401-prr-backups-prod"
  }
}

import {
  for_each = local.adopted_buckets
  to       = aws_s3_bucket_versioning.all[each.key]
  id       = each.value
}

import {
  for_each = local.adopted_buckets
  to       = aws_s3_bucket_server_side_encryption_configuration.all[each.key]
  id       = each.value
}

import {
  for_each = local.adopted_buckets
  to       = aws_s3_bucket_public_access_block.all[each.key]
  id       = each.value
}

import {
  for_each = local.adopted_buckets
  to       = aws_s3_bucket_ownership_controls.all[each.key]
  id       = each.value
}

import {
  for_each = local.adopted_buckets
  to       = aws_s3_bucket_policy.all[each.key]
  id       = each.value
}

import {
  for_each = { for k, v in local.adopted_buckets : k => v if k != "access_logs" }
  to       = aws_s3_bucket_logging.logged[each.key]
  id       = each.value
}

import {
  to = aws_s3_bucket_object_lock_configuration.backups
  id = "psd401-prr-backups-prod"
}

import {
  for_each = {
    app_backup    = "psd401-prr-prod-app-backup-missing-or-failed"
    root_disk     = "psd401-prr-prod-root-disk-filling"
    gmail_inbound = "psd401-prr-prod-gmail-inbound-missing-or-failed"
    audit_stream  = "psd401-prr-prod-audit-stream-behind"
  }
  to = aws_cloudwatch_metric_alarm.app[each.key]
  id = each.value
}

import {
  to = aws_ssm_document.email_diagnostics
  id = "psd401-prr-prod-email-diagnostics"
}
