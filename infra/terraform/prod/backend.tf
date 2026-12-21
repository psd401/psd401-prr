# Partial backend configuration. CI writes backend.hcl (the shared state
# bucket, key psd401-prr/prod/terraform.tfstate, region) from the private
# environment file with PSD401/.github scripts/iac/resolve_env_file.py, so
# nothing here names the account. backend.hcl is gitignored. To validate
# locally: terraform init -backend=false.
terraform {
  backend "s3" {
    use_lockfile = true
  }
}
