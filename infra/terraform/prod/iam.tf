# The host's runtime role. New in Terraform, not imported: CDK's role
# (psd401-prr-prod-runtime) has no permission boundary and reads a secret
# and Bedrock profiles the instance boundary does not allow, so the instance
# moves to this role and profile instead (ADR 0005). psd-aws-infra lists the
# old role in hand_built_resources until a person deletes it.

data "aws_iam_policy_document" "host_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "host" {
  name                 = "${local.name}-host"
  description          = "Public records request host runtime, prod"
  assume_role_policy   = data.aws_iam_policy_document.host_trust.json
  permissions_boundary = "arn:${local.partition}:iam::${local.account_id}:policy/psd-boundary-instance-${var.repo}"
}

resource "aws_iam_instance_profile" "host" {
  name = "${local.name}-host"
  role = aws_iam_role.host.name
}

locals {
  records_bucket_arn = aws_s3_bucket.records.arn

  # Prefixes the app writes and reads (apps/*/storage.py). Quarantine holds
  # files that have not passed the malware scan; only there may the app
  # delete, so a scan verdict can remove an unsafe upload.
  quarantine_prefixes = [
    "quarantine/intake",
    "quarantine/correspondence/raw",
    "quarantine/correspondence/attachments",
    "quarantine/vault-messages",
    "quarantine/legacy-files",
    "quarantine/record-uploads",
  ]
  record_prefixes = concat(local.quarantine_prefixes, [
    "intake",
    "correspondence/attachments",
    "records",
    "derivatives",
    "productions",
    "exemption-logs",
    "vault-exports",
    "vault-messages",
  ])
}

data "aws_iam_policy_document" "host" {
  statement {
    sid       = "RuntimeSecretRead"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.runtime.arn]
  }

  # AmazonSSMManagedInstanceCore's agent calls: access to the host is
  # Session Manager only (standard 08), and the release and diagnostics
  # commands arrive through the same agent. Wildcard justification: none of
  # these calls names a resource the app owns.
  statement {
    sid = "SessionManagerAgent"
    actions = [
      "ec2messages:AcknowledgeMessage",
      "ec2messages:DeleteMessage",
      "ec2messages:FailMessage",
      "ec2messages:GetEndpoint",
      "ec2messages:GetMessages",
      "ec2messages:SendReply",
      "ssm:DescribeAssociation",
      "ssm:ListAssociations",
      "ssm:ListInstanceAssociations",
      "ssm:UpdateAssociationStatus",
      "ssm:UpdateInstanceAssociationStatus",
      "ssm:UpdateInstanceInformation",
      "ssmmessages:CreateControlChannel",
      "ssmmessages:CreateDataChannel",
      "ssmmessages:OpenControlChannel",
      "ssmmessages:OpenDataChannel",
    ]
    resources = ["*"]
  }

  statement {
    sid     = "CommandDocumentsRead"
    actions = ["ssm:DescribeDocument", "ssm:GetDocument"]
    resources = [
      aws_ssm_document.email_diagnostics.arn,
      aws_ssm_document.release.arn,
    ]
  }

  # verify_advisory_ai checks the account's model data retention mode is
  # none before any record text reaches a model (district decision
  # 2026-11-05). Read only. Wildcard justification: an account setting, no
  # resource type.
  statement {
    sid       = "BedrockDataRetentionRead"
    actions   = ["bedrock:GetAccountDataRetention"]
    resources = ["*"]
  }

  statement {
    sid       = "BedrockInvokeOwnProfiles"
    actions   = ["bedrock:InvokeModel"]
    resources = values(local.bedrock_profile_arns)
  }

  # Bedrock also authorizes the system profile and the foundation models
  # behind an application profile; only through one of the app's profiles.
  statement {
    sid     = "BedrockInvokeThroughOwnProfiles"
    actions = ["bedrock:InvokeModel"]
    resources = concat(
      [for id in keys(local.advisory_models) : "arn:${local.partition}:bedrock:${local.region}:${local.account_id}:inference-profile/${id}"],
      flatten([for model in values(local.advisory_models) : [
        for region in local.advisory_destination_regions : "arn:${local.partition}:bedrock:${region}::foundation-model/${model}"
      ]]),
    )
    condition {
      test     = "StringEquals"
      variable = "bedrock:InferenceProfileArn"
      values   = values(local.bedrock_profile_arns)
    }
  }

  statement {
    sid       = "RecordObjects"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = [for p in local.record_prefixes : "${local.records_bucket_arn}/${p}/*"]
  }

  statement {
    sid       = "RecordsVersioningRead"
    actions   = ["s3:GetBucketVersioning"]
    resources = [local.records_bucket_arn]
  }

  statement {
    sid       = "QuarantineVersionsList"
    actions   = ["s3:ListBucketVersions"]
    resources = [local.records_bucket_arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = [for p in local.quarantine_prefixes : "${p}/*"]
    }
  }

  statement {
    sid       = "QuarantineDelete"
    actions   = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
    resources = [for p in local.quarantine_prefixes : "${local.records_bucket_arn}/${p}/*"]
  }

  # Daily application backups: write-once (If-None-Match) and encrypted, into
  # the object-locked bucket. No read, list or delete.
  statement {
    sid       = "AppBackupWrite"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.backups.arn}/app-backups/*"]
    condition {
      test     = "Null"
      variable = "s3:if-none-match"
      values   = ["false"]
    }
    condition {
      test     = "StringEquals"
      variable = "s3:x-amz-server-side-encryption"
      values   = ["AES256"]
    }
  }

  # The release command downloads the merged commit's source archive.
  statement {
    sid       = "ReleaseArchiveRead"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.releases.arn}/releases/*"]
  }

  # Wildcard justification: PutMetricData takes no resource; the namespace
  # condition is the scope.
  statement {
    sid       = "OperationalMetrics"
    actions   = ["cloudwatch:PutMetricData"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "cloudwatch:namespace"
      values   = ["PSD401/PRR"]
    }
  }
}

resource "aws_iam_role_policy" "host" {
  # checkov:skip=CKV_AWS_290:Session Manager agent calls, as AmazonSSMManagedInstanceCore grants them (exceptions.yml#prr-host-ssm-agent)
  # checkov:skip=CKV_AWS_355:Session Manager agent calls, as AmazonSSMManagedInstanceCore grants them (exceptions.yml#prr-host-ssm-agent)
  name   = "runtime"
  role   = aws_iam_role.host.id
  policy = data.aws_iam_policy_document.host.json
}
