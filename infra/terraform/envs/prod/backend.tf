# The account's shared app state bucket, which psd-aws-infra creates
# (psd-dev-standards standard 08, "State bucket"; psd-aws-infra RUNBOOK.md
# §5). Only PRR's CI roles and break-glass can read or write under
# psd401-prr/. One state per environment; never workspaces.
terraform {
  backend "s3" {
    bucket       = "psd-tfstate-psd401-us-west-2"
    key          = "psd401-prr/prod/terraform.tfstate"
    region       = "us-west-2"
    use_lockfile = true
  }
}
