# TFLint for PRR's AWS Terraform (psd-dev-standards standard 08, CI layer):
# the bundled terraform ruleset for HashiCorp style, and the aws ruleset at
# the version psd-aws-infra pins. CODEOWNERS covers this file: loosening a
# rule here is a human-review item.
config {
  call_module_type = "local"
}

plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

plugin "aws" {
  enabled = true
  version = "0.49.0"
  source  = "github.com/terraform-linters/tflint-ruleset-aws"
}
