variable "repo" {
  description = "GitHub repository name, without the organization (psd:repo)."
  type        = string
}

variable "application" {
  description = "Application name (psd:application)."
  type        = string
}

variable "environment" {
  description = "Environment this root deploys (psd:environment)."
  type        = string

  validation {
    condition     = var.environment == "prod"
    error_message = "This root is envs/prod; environment must be \"prod\"."
  }
}

variable "owner" {
  description = "Owner of the application (psd:owner)."
  type        = string
}

variable "data_classification" {
  description = "psd:data-classification; PRR holds student records."
  type        = string

  validation {
    condition     = contains(["public", "internal", "student-pii"], var.data_classification)
    error_message = "data_classification must be public, internal or student-pii."
  }
}

variable "account_id" {
  description = "AWS account production runs in (psd401)."
  type        = string
}

variable "vpc_id" {
  description = "Shared VPC the host's security group is in (psd-aws-infra network.tf)."
  type        = string
}

variable "subnet_id" {
  description = "PRR's subnet in the shared VPC (psd-aws-infra network.tf, psd401-prr-prod)."
  type        = string
}

variable "elastic_ip_allocation_id" {
  description = "The host's Elastic IP allocation, held by psd-aws-infra."
  type        = string
}

variable "alarm_email" {
  description = "Mailbox the alarm topic emails."
  type        = string
}

variable "advisory_models" {
  description = "Bedrock system inference profiles PRR's advisory AI may call, each copied into an application inference profile (docs/advisory-ai.md)."
  type        = list(string)
}

variable "legacy_runtime_secret_arn" {
  description = "ARN of psd401-prr/prod/runtime, the runtime secret's first name. The runtime role reads it until production has run on the psd401-prr-* name; then the grant and the secret go."
  type        = string
}

variable "instance_profile_name" {
  description = "The host's instance profile, named by CloudFormation. Renaming it replaces it."
  type        = string
}

variable "host_ami" {
  description = "Image the host was launched from (Ubuntu 24.04, Canonical). Ignored after launch."
  type        = string
}


variable "release_id" {
  description = "Commit SHA of the release to deploy (CI sets TF_VAR_release_id)."
  type        = string

  validation {
    condition     = can(regex("^[0-9a-f]{40}$", var.release_id))
    error_message = "release_id must be a full 40-character commit SHA."
  }
}

variable "release_archive" {
  description = "Path to the release zip CI built with git archive (TF_VAR_release_archive)."
  type        = string
}

variable "release_request" {
  description = "This release request's id, the workflow run's id and attempt (CI sets TF_VAR_release_request). The host deploys each request once."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{1,20}-[0-9]{1,6}$", var.release_request))
    error_message = "release_request must be <run id>-<run attempt>."
  }
}
