# Tags come from default_tags only (standard 08), with two exceptions on the
# instance: its Name, and the psd401-prr-backup tag the old snapshot policy
# selects until psd:backup replaces it.
provider "aws" {
  region              = "us-west-2"
  allowed_account_ids = [var.account_id]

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
