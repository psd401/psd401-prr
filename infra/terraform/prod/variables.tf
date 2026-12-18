variable "repo" {
  description = "GitHub repo name, org omitted. Names every resource and the psd:repo tag. CI also exports TF_VAR_repo from the repository name."
  type        = string

  validation {
    condition     = var.repo == "psd401-prr"
    error_message = "This root module belongs to psd401-prr."
  }
}

variable "application" {
  description = "psd:application tag (standard 12 cost attribution)."
  type        = string
}

variable "environment" {
  description = "Deployment environment for this root module."
  type        = string
  default     = "prod"

  validation {
    condition     = var.environment == "prod"
    error_message = "This root module is infra/terraform/prod; environment must be \"prod\"."
  }
}

variable "owner" {
  description = "psd:owner tag: the GitHub login that owns the app."
  type        = string
}

variable "data_classification" {
  description = "psd:data-classification tag. Requester records and FERPA material make this student-pii."
  type        = string

  validation {
    condition     = contains(["public", "internal", "student-pii", "partner-pii"], var.data_classification)
    error_message = "data_classification must be public, internal, student-pii or partner-pii."
  }
}

variable "account_alias" {
  description = "Account alias from the private environment file (CI exports TF_VAR_account_alias). Informational here."
  type        = string
  default     = "prod"
}

variable "alerts_topic_name" {
  description = "The shared alerts topic every alarm notifies (standard 08, \"Connect to the shared tiers\"). CI exports TF_VAR_alerts_topic_name from the private environment file."
  type        = string
  default     = "psd-alerts"
}

variable "hostname" {
  description = "Public hostname the release checks after it starts the new containers."
  type        = string
  default     = "prr.psd401.net"
}
