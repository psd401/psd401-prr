# ABOUTME: PRR production host and everything around it, adopted from CDK.
# ABOUTME: envs/prod calls this once; its tests run offline with a mock provider.

terraform {
  required_version = "~> 1.16.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.70"
    }
  }
}
