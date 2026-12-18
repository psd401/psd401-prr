# The three buckets, as the CDK stack built them. Records holds every
# released record, production and exemption log; backups holds the
# write-once PostgreSQL and audit-trail backups; access-logs holds the
# server access logs of the other two.

locals {
  buckets = {
    access_logs = "${var.repo}-access-logs-${var.environment}"
    records     = "${var.repo}-records-${var.environment}"
    backups     = "${var.repo}-backups-${var.environment}"
  }
}

resource "aws_s3_bucket" "this" {
  #checkov:skip=CKV_AWS_144:Adopted as CDK built them; a second-Region copy of student records is a decision, not an import (exceptions.yml prr-buckets-as-built)
  #checkov:skip=CKV_AWS_145:SSE-S3 as built; moving to the app's KMS key is a later change (exceptions.yml prr-buckets-as-built)
  #checkov:skip=CKV2_AWS_61:Records are kept by the records schedule, not an S3 lifecycle; backups expire under Object Lock (exceptions.yml prr-buckets-as-built)
  #checkov:skip=CKV2_AWS_62:Nothing consumes bucket events; uploads are scanned by the app (exceptions.yml prr-buckets-as-built)
  #checkov:skip=CKV_AWS_18:access_logs is the log target itself; logging it to itself loops (exceptions.yml prr-buckets-as-built)
  for_each = local.buckets

  bucket = each.value
  # Object Lock can only be turned on at creation; backups was created with
  # it.
  object_lock_enabled = each.key == "backups"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "this" {
  for_each = local.buckets

  bucket = aws_s3_bucket.this[each.key].id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  for_each = local.buckets

  bucket = aws_s3_bucket.this[each.key].id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "this" {
  for_each = local.buckets

  bucket                  = aws_s3_bucket.this[each.key].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "access_logs" {
  bucket = aws_s3_bucket.this["access_logs"].id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_logging" "this" {
  for_each = toset(["records", "backups"])

  bucket        = aws_s3_bucket.this[each.key].id
  target_bucket = aws_s3_bucket.this["access_logs"].id
  target_prefix = "${each.key}/"
}

# Thirty days of compliance-mode retention: nobody, root included, can
# delete or overwrite a backup inside the window.
resource "aws_s3_bucket_object_lock_configuration" "backups" {
  bucket = aws_s3_bucket.this["backups"].id
  rule {
    default_retention {
      mode = "COMPLIANCE"
      days = 30
    }
  }
}

data "aws_iam_policy_document" "tls_only" {
  for_each = local.buckets

  statement {
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.this[each.key].arn, "${aws_s3_bucket.this[each.key].arn}/*"]
    principals {
      type        = "AWS"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }

  # S3 server access logging writes as the logging service, from the two
  # source buckets only, each into its own prefix.
  dynamic "statement" {
    for_each = each.key == "access_logs" ? toset(["records", "backups"]) : toset([])
    content {
      effect    = "Allow"
      actions   = ["s3:PutObject"]
      resources = ["${aws_s3_bucket.this["access_logs"].arn}/${statement.value}/*"]
      principals {
        type        = "Service"
        identifiers = ["logging.s3.amazonaws.com"]
      }
      condition {
        test     = "ArnLike"
        variable = "aws:SourceArn"
        values   = [aws_s3_bucket.this[statement.value].arn]
      }
      condition {
        test     = "StringEquals"
        variable = "aws:SourceAccount"
        values   = [var.account_id]
      }
    }
  }
}

resource "aws_s3_bucket_policy" "this" {
  for_each = local.buckets

  bucket = aws_s3_bucket.this[each.key].id
  policy = data.aws_iam_policy_document.tls_only[each.key].json
}
