# Stable, non-secret live inputs belong in version control so every operator
# plans against the same identity foundation and federation allowlist.
project_id      = "psd401-prr-identity"
organization_id = "482073499306"

aws_runtimes = {
  prod = {
    account_id = "338414773271"
    # The EC2 host role (infra/terraform/prod/iam.tf). The CDK runtime role it
    # replaced is no longer trusted, so a recreated role of that name isn't
    # either (docs/decisions/0005-terraform-migration.md, step 8).
    role_names = ["psd401-prr-prod-host"]
  }
}
