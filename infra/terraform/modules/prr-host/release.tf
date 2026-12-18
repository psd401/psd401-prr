# The application release (docs/aws-deploy.md, "Deploy"). CI zips the merged
# commit (git archive, without infra/cdk and infra/terraform), this uploads it,
# and the association's command fetches it on the host, builds the image,
# backs up, migrates, swaps containers and rolls back on failure. Changing the
# command re-runs the association, and Terraform waits for it to succeed.

resource "aws_s3_bucket" "releases" {
  #checkov:skip=CKV_AWS_144:Release zips are rebuilt from git; a second-Region copy adds nothing
  #checkov:skip=CKV_AWS_145:SSE-S3; the zips are the public repository's own source
  #checkov:skip=CKV_AWS_18:Only the deploy role writes and the runtime role reads; CloudTrail records both
  #checkov:skip=CKV2_AWS_62:Nothing consumes bucket events
  bucket = "${var.repo}-releases-${var.environment}"
}

resource "aws_s3_bucket_versioning" "releases" {
  bucket = aws_s3_bucket.releases.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "releases" {
  bucket = aws_s3_bucket.releases.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "releases" {
  bucket                  = aws_s3_bucket.releases.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "releases" {
  bucket = aws_s3_bucket.releases.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# A rollback goes to a release still on the host (/srv/prr/cdk-releases), so
# a zip is needed only until its deploy has run.
resource "aws_s3_bucket_lifecycle_configuration" "releases" {
  bucket = aws_s3_bucket.releases.id

  rule {
    id     = "expire-old-releases"
    status = "Enabled"
    filter {}
    expiration {
      days = 90
    }
    noncurrent_version_expiration {
      noncurrent_days = 7
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

data "aws_iam_policy_document" "releases_tls_only" {
  statement {
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.releases.arn, "${aws_s3_bucket.releases.arn}/*"]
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
}

resource "aws_s3_bucket_policy" "releases" {
  bucket = aws_s3_bucket.releases.id
  policy = data.aws_iam_policy_document.releases_tls_only.json
}

locals {
  release_key = "releases/${var.release_id}.zip"
}

resource "aws_s3_object" "release" {
  bucket       = aws_s3_bucket.releases.id
  key          = local.release_key
  source       = var.release_archive
  source_hash  = filemd5(var.release_archive)
  content_type = "application/zip"

  depends_on = [aws_s3_bucket_public_access_block.releases]
}
