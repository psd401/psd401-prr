# ADR 0005: production's AWS moves to Terraform, applied only by CI on merge

- **Status:** Accepted
- **Date:** 2026-12-18
- **Decided by:** the CIO, in the PRR security-audit work of 2026-12-18:
  "Build the CI deploy path" (no deploy from a laptop), then "Prep PRR, then
  move it to Terraform".

## Context

Production was a CDK stack deployed from an engineer's machine
(ADR 0002). psd-dev-standards standard 08 makes Terraform the AWS tool, has
agents and people never apply against a real account from a laptop, and puts
the apply in CI: a merge to `main` applies the saved plan through the repo's
OIDC deploy role in a protected environment (standard 08, "PR flow" step 4,
"Saved-plan handoff", "Plan encryption").

Until now `test_iac_gates` held that no workflow applies Terraform, because
this repository's only Terraform root (`infra/terraform/google-identity`) is
applied by hand by a Google admin.

## Decision

- `infra/terraform/envs/prod` adopts the CDK stack's resources with import
  blocks (docs/aws-deploy.md, "Moving production to Terraform").
- `.github/workflows/terraform-prod.yml` is the only workflow that changes
  Terraform state. On a merge to `main` its plan job plans the merge commit
  as the read-only plan role, lists every change in the run summary, and
  seals the plan with age. Its apply job runs in the `prod` environment after
  the required reviewer approves, opens that sealed plan, and applies exactly
  it as `psd-deploy-psd401-prr-prod`. It never plans again, imports from the
  command line, or destroys.
- `google-identity` stays a hand-applied root; no workflow touches it.

## Enforcement

`apps/api/tests/test_iac_gates.py`,
`test_only_the_prod_workflow_applies_and_only_a_saved_plan`: one apply
command in one workflow, in the `prod` environment, main-only, after the
sealed plan is opened; no `terraform plan` in the
apply job; only `tfplan.age` leaves the plan job; the change list is in the
summary and on the PR. It replaces `test_no_workflow_applies_or_imports_terraform`.
