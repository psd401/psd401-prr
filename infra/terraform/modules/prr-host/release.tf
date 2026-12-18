# The application release (docs/aws-deploy.md, "The release pull"). CI zips
# the merged commit (git archive, without infra/cdk and infra/terraform), this
# uploads it and then points current.json at it. The host's timer
# (infra/aws/run-release-pull.sh) checks the zip's SHA-256, runs the release's
# own infra/aws/prr-release.sh, and writes status/<request>.json, which the
# merge's workflow waits for. Nothing here reaches into the host.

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
# a zip, and its result, is needed only until its deploy has run. The pointer
# stays: only its old versions expire.
resource "aws_s3_bucket_lifecycle_configuration" "releases" {
  bucket = aws_s3_bucket.releases.id

  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }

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
    id     = "expire-old-status"
    status = "Enabled"
    filter {
      prefix = "status/"
    }
    expiration {
      days = 90
    }
    noncurrent_version_expiration {
      noncurrent_days = 7
    }
  }

  rule {
    id     = "expire-old-pointers"
    status = "Enabled"
    filter {
      prefix = "current.json"
    }
    noncurrent_version_expiration {
      noncurrent_days = 7
    }
  }
}

# Whoever can write a release or the pointer gets root on the host (the
# release pull runs the release's own script), so only the merge's deploy
# role may write them; and only the host's runtime role reports a result,
# so CI can't be told a release passed by anyone else. Versioning keeps
# every earlier object.
locals {
  release_writer_arns = ["arn:aws:iam::${var.account_id}:role/psd-deploy-${var.repo}-${var.environment}"]
  status_writer_arns  = ["arn:aws:iam::${var.account_id}:role/${var.repo}-${var.environment}-runtime"]
}

data "aws_iam_policy_document" "releases_tls_only" {
  statement {
    sid       = "OnlyTheDeployRoleWritesReleases"
    effect    = "Deny"
    actions   = ["s3:PutObject", "s3:DeleteObject", "s3:DeleteObjectVersion", "s3:PutObjectAcl", "s3:PutObjectTagging", "s3:RestoreObject"]
    resources = ["${aws_s3_bucket.releases.arn}/releases/*", "${aws_s3_bucket.releases.arn}/current.json"]
    principals {
      type        = "AWS"
      identifiers = ["*"]
    }
    condition {
      test     = "ArnNotEquals"
      variable = "aws:PrincipalArn"
      values   = local.release_writer_arns
    }
  }
  statement {
    sid       = "OnlyTheHostWritesStatus"
    effect    = "Deny"
    actions   = ["s3:PutObject", "s3:DeleteObject", "s3:DeleteObjectVersion", "s3:PutObjectAcl", "s3:PutObjectTagging"]
    resources = ["${aws_s3_bucket.releases.arn}/status/*"]
    principals {
      type        = "AWS"
      identifiers = ["*"]
    }
    condition {
      test     = "ArnNotEquals"
      variable = "aws:PrincipalArn"
      values   = local.status_writer_arns
    }
  }
  statement {
    sid       = "TlsOnly"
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

# Written after the zip, so the host never reads a pointer to a missing
# release. Every field is one the host checks before it uses it.
locals {
  release_pointer = jsonencode({
    request_id           = var.release_request
    release_id           = var.release_id
    key                  = local.release_key
    sha256               = filesha256(var.release_archive)
    bedrock_profile_arns = join(",", [for m in var.advisory_models : "${m}=${aws_bedrock_inference_profile.advisory[m].arn}"])
  })
}

resource "aws_s3_object" "pointer" {
  bucket       = aws_s3_bucket.releases.id
  key          = "current.json"
  content      = local.release_pointer
  content_type = "application/json"

  depends_on = [aws_s3_object.release]
}
