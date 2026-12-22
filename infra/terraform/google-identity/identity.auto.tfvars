# Stable, non-secret live inputs belong in version control so every operator
# plans against the same identity foundation and federation allowlist.
project_id      = "psd401-prr-identity"
organization_id = "482073499306"

aws_runtimes = {
  prod = {
    account_id = "338414773271"
    # The EC2 host role since the Terraform cutover, and the CDK runtime role
    # it replaced. Drop psd401-prr-prod-runtime from this list before the role
    # is deleted (docs/decisions/0005-terraform-migration.md, step 8), so a
    # recreated role of that name is never trusted.
    role_names = ["psd401-prr-prod-host", "psd401-prr-prod-runtime"]
  }
}
