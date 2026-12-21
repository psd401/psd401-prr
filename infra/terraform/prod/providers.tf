# Tags come only from default_tags (standard 08), never per resource. The
# one exception is Name, which AWS shows as the resource's name, and the
# per-resource psd:backup values the shared AWS Backup plan selects on.
provider "aws" {
  region = "us-west-2"

  default_tags {
    tags = {
      "psd:application"         = var.application
      "psd:environment"         = var.environment
      "psd:owner"               = var.owner
      "psd:managed-by"          = "terraform"
      "psd:repo"                = var.repo
      "psd:data-classification" = var.data_classification
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
data "aws_partition" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  region     = data.aws_region.current.region
  partition  = data.aws_partition.current.partition
  # Every named resource is <repo>-<env>-*: the deploy role from
  # psd-aws-infra's modules/app-bootstrap reaches only psd401-prr-* names.
  name = "${var.repo}-${var.environment}"
}
