# The three buckets CDK made, adopted in place, and the releases bucket the
# GitHub deploy uploads each merged commit's source archive to.
# Checkov findings left open on purpose are in exceptions.yml.

resource "aws_s3_bucket" "access_logs" {
  # checkov:skip=CKV_AWS_145:SSE-S3, as under CDK (exceptions.yml#prr-buckets-sse-s3)
  # checkov:skip=CKV2_AWS_6:Set by aws_s3_bucket_public_access_block.all (exceptions.yml#prr-buckets-lifecycle-plan-scan)
  bucket = "${var.repo}-access-logs-${var.environment}"
  tags   = { "psd:backup" = "daily-14d" }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket" "records" {
  # checkov:skip=CKV_AWS_145:SSE-S3, as under CDK (exceptions.yml#prr-buckets-sse-s3)
  # checkov:skip=CKV2_AWS_6:Set by aws_s3_bucket_public_access_block.all (exceptions.yml#prr-buckets-lifecycle-plan-scan)
  bucket = "${var.repo}-records-${var.environment}"
  tags   = { "psd:backup" = "daily-14d" }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket" "backups" {
  # checkov:skip=CKV_AWS_145:SSE-S3, as under CDK (exceptions.yml#prr-buckets-sse-s3)
  # checkov:skip=CKV2_AWS_6:Set by aws_s3_bucket_public_access_block.all (exceptions.yml#prr-buckets-lifecycle-plan-scan)
  bucket              = "${var.repo}-backups-${var.environment}"
  object_lock_enabled = true
  tags                = { "psd:backup" = "daily-14d" }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket" "releases" {
  # checkov:skip=CKV_AWS_145:SSE-S3, as under CDK (exceptions.yml#prr-buckets-sse-s3)
  # checkov:skip=CKV2_AWS_6:Set by aws_s3_bucket_public_access_block.all (exceptions.yml#prr-releases-plan-scan)
  # checkov:skip=CKV_AWS_18:Set by aws_s3_bucket_logging.logged (exceptions.yml#prr-releases-plan-scan)
  # checkov:skip=CKV_AWS_21:Set by aws_s3_bucket_versioning.all (exceptions.yml#prr-releases-plan-scan)
  bucket = "${var.repo}-releases-${var.environment}"
  # Every archive is rebuilt from its git commit, so it isn't backed up
  # (exceptions.yml, releases-bucket-not-backed-up).
  tags = { "psd:backup" = "none" }

  lifecycle {
    prevent_destroy = true
  }
}

locals {
  buckets = {
    access_logs = aws_s3_bucket.access_logs
    records     = aws_s3_bucket.records
    backups     = aws_s3_bucket.backups
    releases    = aws_s3_bucket.releases
  }
}

resource "aws_s3_bucket_versioning" "all" {
  for_each = local.buckets
  bucket   = each.value.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "all" {
  for_each = local.buckets
  bucket   = each.value.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "all" {
  for_each                = local.buckets
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "all" {
  for_each = local.buckets
  bucket   = each.value.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_logging" "logged" {
  for_each = {
    records  = aws_s3_bucket.records
    backups  = aws_s3_bucket.backups
    releases = aws_s3_bucket.releases
  }
  bucket        = each.value.id
  target_bucket = aws_s3_bucket.access_logs.id
  target_prefix = "${each.key}/"
}

resource "aws_s3_bucket_object_lock_configuration" "backups" {
  bucket = aws_s3_bucket.backups.id

  rule {
    default_retention {
      mode = "COMPLIANCE"
      days = 30
    }
  }
}

# A release archive is needed only until the next few releases replace it
# (the host keeps its own copy of the last three).
resource "aws_s3_bucket_lifecycle_configuration" "releases" {
  bucket = aws_s3_bucket.releases.id

  rule {
    id     = "expire-old-releases"
    status = "Enabled"

    filter {
      prefix = "releases/"
    }

    expiration {
      days = 90
    }

    noncurrent_version_expiration {
      noncurrent_days = 7
    }

  }

  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# Old (noncurrent) versions of the three adopted buckets expire on the
# windows the CIO chose on 2026-12-21 (standard 12 rule 6): a year for
# records and their access logs, matching the one-year PRA suit window
# (RCW 42.56.550(6)), and 35 days for backups, past their 30-day object
# lock. Only versions that were overwritten or deleted expire; every current
# object stays until the app removes it. Only the backups bucket has object
# lock, so only its versions can carry a retention period or legal hold that
# S3 honors; records and access logs have neither, and a noncurrent version
# there expires on schedule whatever case it belongs to.
resource "aws_s3_bucket_lifecycle_configuration" "kept" {
  # Named bucket by bucket, as aws_s3_bucket_logging.logged is: Checkov's
  # plan scan links a bucket's other settings through these references.
  for_each = {
    records     = { bucket = aws_s3_bucket.records, noncurrent_days = 365 }
    access_logs = { bucket = aws_s3_bucket.access_logs, noncurrent_days = 365 }
    backups     = { bucket = aws_s3_bucket.backups, noncurrent_days = 35 }
  }
  bucket = each.value.bucket.id

  rule {
    id     = "expire-old-versions"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = each.value.noncurrent_days
    }
  }

  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

data "aws_iam_policy_document" "tls_only" {
  for_each = local.buckets

  statement {
    sid     = "TlsOnly"
    effect  = "Deny"
    actions = ["s3:*"]
    principals {
      type        = "AWS"
      identifiers = ["*"]
    }
    resources = [each.value.arn, "${each.value.arn}/*"]
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }

  # S3 server access logging delivers as the logging service, one prefix
  # per source bucket.
  dynamic "statement" {
    for_each = each.key == "access_logs" ? { records = aws_s3_bucket.records, backups = aws_s3_bucket.backups, releases = aws_s3_bucket.releases } : {}
    content {
      sid       = "AccessLogs${replace(title(statement.key), "_", "")}"
      actions   = ["s3:PutObject"]
      resources = ["${each.value.arn}/${statement.key}/*"]
      principals {
        type        = "Service"
        identifiers = ["logging.s3.amazonaws.com"]
      }
      condition {
        test     = "ArnLike"
        variable = "aws:SourceArn"
        values   = [statement.value.arn]
      }
      condition {
        test     = "StringEquals"
        variable = "aws:SourceAccount"
        values   = [local.account_id]
      }
    }
  }
}

resource "aws_s3_bucket_policy" "all" {
  for_each = local.buckets
  bucket   = each.value.id
  policy   = data.aws_iam_policy_document.tls_only[each.key].json

  depends_on = [aws_s3_bucket_public_access_block.all]
}
