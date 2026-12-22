terraform {
  required_version = "~> 1.17.0"

  # This system's own state bucket, made by psd-gcp-infra (pipeline.tf,
  # "prr-identity"): no Google root keeps its state in S3
  # (psd-dev-standards standards 08 and 14).
  backend "gcs" {
    bucket = "psd-prr-identity-tfstate"
    prefix = "google-identity"
  }

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 7.0, < 8.13"
    }
  }
}
