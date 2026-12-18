# The host's runtime role. infra/terraform/google-identity pins it by name for
# Google Workload Identity Federation (Gmail, Vault), so the name never
# changes. It carries psd-aws-infra's instance boundary, which an AWS account
# admin attached before this import (psd-aws-infra RUNBOOK.md §5 step 5).

locals {
  instance_boundary_arn = "arn:aws:iam::${var.account_id}:policy/psd-boundary-instance-${var.repo}"
  records_arn           = aws_s3_bucket.this["records"].arn

  # Every prefix the app reads and writes in the records bucket
  # (apps/records/storage.py). The quarantine prefixes are the only ones it
  # deletes from: unscanned uploads are removed once scanned.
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

  advisory_profile_arns = [for m in var.advisory_models : aws_bedrock_inference_profile.advisory[m].arn]
  # Each system profile the application profiles copy from, and the
  # foundation model in every Region a US cross-region profile routes to.
  advisory_routed_arns = flatten([for m in var.advisory_models : concat(
    ["arn:aws:bedrock:us-west-2:${var.account_id}:inference-profile/${m}"],
    [for r in ["us-east-1", "us-east-2", "us-west-2"] : "arn:aws:bedrock:${r}::foundation-model/${trimprefix(m, "us.")}"],
  )])
}

data "aws_iam_policy_document" "ec2_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "runtime" {
  name                 = "${var.repo}-${var.environment}-runtime"
  description          = "Public records request host runtime, prod"
  assume_role_policy   = data.aws_iam_policy_document.ec2_assume.json
  permissions_boundary = local.instance_boundary_arn
}

data "aws_iam_policy_document" "runtime" {
  #checkov:skip=CKV_AWS_356:The Session Manager agent, sts:GetCallerIdentity, the Bedrock retention read and PutMetricData name no resource; PutMetricData is held to PSD401/PRR by condition
  #checkov:skip=CKV_AWS_111:The only write on "*" is PutMetricData, held to the PSD401/PRR namespace by condition
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [var.legacy_runtime_secret_arn, aws_secretsmanager_secret.runtime.arn]
  }
  statement {
    actions = [
      "ssm:DescribeAssociation",
      "ssm:ListAssociations",
      "ssm:ListInstanceAssociations",
      "ssm:UpdateAssociationStatus",
      "ssm:UpdateInstanceAssociationStatus",
      "ssm:UpdateInstanceInformation",
    ]
    resources = ["*"]
  }
  statement {
    actions = [
      "ssmmessages:CreateControlChannel",
      "ssmmessages:CreateDataChannel",
      "ssmmessages:OpenControlChannel",
      "ssmmessages:OpenDataChannel",
    ]
    resources = ["*"]
  }
  statement {
    actions = [
      "ec2messages:AcknowledgeMessage",
      "ec2messages:DeleteMessage",
      "ec2messages:FailMessage",
      "ec2messages:GetEndpoint",
      "ec2messages:GetMessages",
      "ec2messages:SendReply",
    ]
    resources = ["*"]
  }
  # The CDK-built email diagnostics document, which stays outside
  # Terraform: the deploy role has no Systems Manager rights (the host
  # pulls its releases, CIO 2026-12-18). The statement goes with the
  # document.
  statement {
    actions   = ["ssm:DescribeDocument", "ssm:GetDocument"]
    resources = ["arn:aws:ssm:us-west-2:${var.account_id}:document/${var.repo}-${var.environment}-email-diagnostics"]
  }
  statement {
    actions   = ["sts:GetCallerIdentity"]
    resources = ["*"]
  }
  statement {
    actions   = ["bedrock:GetAccountDataRetention"]
    resources = ["*"]
  }
  statement {
    actions   = ["bedrock:InvokeModel"]
    resources = local.advisory_profile_arns
  }
  # Only through one of PRR's own application profiles (docs/advisory-ai.md).
  statement {
    actions   = ["bedrock:InvokeModel"]
    resources = local.advisory_routed_arns
    condition {
      test     = "StringEquals"
      variable = "bedrock:InferenceProfileArn"
      values   = local.advisory_profile_arns
    }
  }
  statement {
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = [for p in local.record_prefixes : "${local.records_arn}/${p}/*"]
  }
  statement {
    actions   = ["s3:GetBucketVersioning"]
    resources = [local.records_arn]
  }
  statement {
    actions   = ["s3:ListBucketVersions"]
    resources = [local.records_arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = [for p in local.quarantine_prefixes : "${p}/*"]
    }
  }
  statement {
    actions   = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
    resources = [for p in local.quarantine_prefixes : "${local.records_arn}/${p}/*"]
  }
  # Backups are write-once: a new key only, SSE-S3, never an overwrite.
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.this["backups"].arn}/app-backups/*"]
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
  statement {
    actions   = ["cloudwatch:PutMetricData"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "cloudwatch:namespace"
      values   = ["PSD401/PRR"]
    }
  }
  # The release pull (release.tf, infra/aws/run-release-pull.sh): the
  # pointer and the zips it reads, and the result it reports. Nothing else in
  # the releases bucket.
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.releases.arn}/current.json", "${aws_s3_bucket.releases.arn}/releases/*"]
  }
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.releases.arn}/status/*"]
  }
}

# The name is the one CloudFormation gave it; renaming an inline policy
# replaces it.
resource "aws_iam_role_policy" "runtime" {
  name   = "psd40-Runti-qT05WxQnOooK"
  role   = aws_iam_role.runtime.id
  policy = data.aws_iam_policy_document.runtime.json
}

resource "aws_iam_instance_profile" "runtime" {
  name = var.instance_profile_name
  role = aws_iam_role.runtime.name
}
