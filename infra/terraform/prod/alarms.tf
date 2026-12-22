# The app's alarms, the first four adopted from CDK. Each notifies the shared alerts
# topic in psd-aws-infra (standard 08, "Connect to the shared tiers"); the
# stack's own topic and its email subscription went with the stack.

# Built, not looked up: aws_sns_topic reads with sns:ListTopics, which takes
# no resource and which the app's plan role isn't given.
locals {
  alerts_topic_arn = "arn:${local.partition}:sns:${local.region}:${local.account_id}:${var.alerts_topic_name}"
}

locals {
  alarms = {
    app_backup = {
      name        = "app-backup-missing-or-failed"
      description = "Daily PostgreSQL/audit backup failed or stopped reporting. Restore readiness is at risk."
      metric      = "AppBackupSuccess"
      environment = "prod"
      statistic   = "Minimum"
      comparison  = "LessThanThreshold"
      threshold   = 1
      period      = 86400
      evaluations = 1
      datapoints  = null
      missing     = "breaching"
    }
    root_disk = {
      name        = "root-disk-filling"
      description = "Root volume is filling. A full disk stops deployments, PostgreSQL writes, and the append-only audit trail. Reclaim space now."
      metric      = "RootDiskUsedPercent"
      environment = "prod"
      statistic   = "Maximum"
      comparison  = "GreaterThanOrEqualToThreshold"
      threshold   = 80
      period      = 300
      evaluations = 2
      datapoints  = null
      missing     = "breaching"
    }
    gmail_inbound = {
      name        = "gmail-inbound-missing-or-failed"
      description = "Inbound Gmail polling failed or stopped reporting. Public-records email may not be entering casework. The most common cause is a compose invocation made without the Gmail activation overlay, which silently disables polling: use prr-compose rather than docker compose, and confirm /srv/prr/.gmail-inbound-activation.compose.yml is still applied."
      metric      = "GmailInboundPollHealth"
      # The poller reports the app's PRR_ENVIRONMENT, not the stack's name.
      environment = "production"
      statistic   = "Minimum"
      comparison  = "LessThanThreshold"
      threshold   = 1
      period      = 60
      evaluations = 2
      datapoints  = 2
      missing     = "breaching"
    }
    audit_stream = {
      name        = "audit-stream-behind"
      description = "The 15-minute off-host audit stream is over an hour behind or has stopped reporting."
      metric      = "AuditStreamLagSeconds"
      environment = "prod"
      statistic   = "Maximum"
      comparison  = "GreaterThanThreshold"
      threshold   = 3600
      period      = 1800
      evaluations = 2
      datapoints  = null
      missing     = "breaching"
    }
    backup_pq_tls = {
      name        = "backup-not-post-quantum"
      description = "The host's AWS CLI is too old to send backups over post-quantum TLS. Backups still run. On the host: sudo snap refresh aws-cli (docs/backups.md)."
      metric      = "BackupPostQuantumTls"
      environment = "prod"
      statistic   = "Minimum"
      comparison  = "LessThanThreshold"
      threshold   = 1
      period      = 86400
      evaluations = 1
      datapoints  = null
      # app_backup already pages when no backup reports at all.
      missing = "notBreaching"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "app" {
  for_each = local.alarms

  alarm_name          = "${local.name}-${each.value.name}"
  alarm_description   = each.value.description
  namespace           = "PSD401/PRR"
  metric_name         = each.value.metric
  dimensions          = { Environment = each.value.environment }
  statistic           = each.value.statistic
  comparison_operator = each.value.comparison
  threshold           = each.value.threshold
  period              = each.value.period
  evaluation_periods  = each.value.evaluations
  datapoints_to_alarm = each.value.datapoints
  # Silence is a failure: a stopped reporter must page like a failed one,
  # unless another alarm already covers the silence.
  treat_missing_data = each.value.missing
  alarm_actions      = [local.alerts_topic_arn]
  ok_actions         = [local.alerts_topic_arn]
}
