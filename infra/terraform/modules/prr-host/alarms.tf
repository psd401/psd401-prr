# PRR's own alarm topic and its four alarms, as CDK built them. Standard 08's
# alarm channel (the account's shared alerts topic) replaces the topic in a
# later change.

resource "aws_sns_topic" "alarms" {
  #checkov:skip=CKV_AWS_26:Alarm notifications carry no record data; moving to the shared alerts topic retires this one (exceptions.yml prr-alarm-topic)
  name         = "${var.repo}-${var.environment}-alarms"
  display_name = "${var.repo} ${var.environment} alarms"
}

data "aws_iam_policy_document" "alarms_topic" {
  statement {
    sid       = "AllowPublishThroughSSLOnly"
    effect    = "Deny"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alarms.arn]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_sns_topic_policy" "alarms" {
  arn    = aws_sns_topic.alarms.arn
  policy = data.aws_iam_policy_document.alarms_topic.json
}

resource "aws_sns_topic_subscription" "alarms_email" {
  topic_arn = aws_sns_topic.alarms.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

locals {
  alarms = {
    app_backup = {
      name        = "app-backup-missing-or-failed"
      description = "Daily PostgreSQL/audit backup failed or stopped reporting. Restore readiness is at risk."
      metric      = "AppBackupSuccess"
      comparison  = "LessThanThreshold"
      threshold   = 1
      period      = 86400
      evaluations = 1
      datapoints  = null
      statistic   = "Minimum"
      environment = "prod"
    }
    root_disk = {
      name        = "root-disk-filling"
      description = "Root volume is filling. A full disk stops deployments, PostgreSQL writes, and the append-only audit trail. Reclaim space now."
      metric      = "RootDiskUsedPercent"
      comparison  = "GreaterThanOrEqualToThreshold"
      threshold   = 80
      period      = 300
      evaluations = 2
      datapoints  = null
      statistic   = "Maximum"
      environment = "prod"
    }
    # The poller reports Environment=production
    # (apps/correspondence/gmail_observability.py), not prod.
    gmail_inbound = {
      name        = "gmail-inbound-missing-or-failed"
      description = "Inbound Gmail polling failed or stopped reporting. Public-records email may not be entering casework. The most common cause is a compose invocation made without the Gmail activation overlay, which silently disables polling: use prr-compose rather than docker compose, and confirm /srv/prr/.gmail-inbound-activation.compose.yml is still applied."
      metric      = "GmailInboundPollHealth"
      comparison  = "LessThanThreshold"
      threshold   = 1
      period      = 60
      evaluations = 2
      datapoints  = 2
      statistic   = "Minimum"
      environment = "production"
    }
    audit_stream = {
      name        = "audit-stream-behind"
      description = "The 15-minute off-host audit stream is over an hour behind or has stopped reporting."
      metric      = "AuditStreamLagSeconds"
      comparison  = "GreaterThanThreshold"
      threshold   = 3600
      period      = 1800
      evaluations = 2
      datapoints  = null
      statistic   = "Maximum"
      environment = "prod"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "this" {
  for_each = local.alarms

  alarm_name          = "${var.repo}-${var.environment}-${each.value.name}"
  alarm_description   = each.value.description
  namespace           = "PSD401/PRR"
  metric_name         = each.value.metric
  dimensions          = { Environment = each.value.environment }
  statistic           = each.value.statistic
  period              = each.value.period
  evaluation_periods  = each.value.evaluations
  datapoints_to_alarm = each.value.datapoints
  comparison_operator = each.value.comparison
  threshold           = each.value.threshold
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
  ok_actions          = [aws_sns_topic.alarms.arn]
}
