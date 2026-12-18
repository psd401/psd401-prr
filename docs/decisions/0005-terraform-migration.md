# ADR 0005: Move the production stack from CDK to Terraform

- **Status:** Accepted (plan; work in progress)
- **Date:** 2026-12-18
- **Decision:** the CIO, 2026-12-18: move the app to Terraform first, then
  deploy from GitHub, instead of a CDK deploy role with a written exception.
- **Supersedes:** nothing yet. ADR 0002 keeps holding until the cutover step
  below; then this ADR amends it.

## Context

psd-dev-standards 08 makes CDK transitional ("No new CDK apps"; any repo still
on CDK after 2027-04-13 is flagged) and gives app deploy roles only through
psd-aws-infra's `modules/app-bootstrap`, which grants Terraform apps a scoped
role and no CloudFormation. Today `bunx cdk deploy psd401-prr-prod` runs from a
person's laptop with an administrator profile.

The CIO chose Terraform first. Until the cutover, deploys keep running the way
they do now (ADR 0002, `docs/aws-deploy.md`).

## Target

- `infra/terraform/prod/` in this repo: the host and everything around it,
  adopted **in place** with `import` blocks, following standard 08 "Migrating
  from CDK to Terraform". The first plan after import shows no changes.
- State in `psd-tfstate-psd401-us-west-2`, key `psd401-prr/prod/...`; plan role
  `psd-plan-psd401-prr` on pull requests, deploy role
  `psd-deploy-psd401-prr-prod` in the `prod` GitHub Environment on merge (the
  reviewer's approval is the gate). Both come from psd-aws-infra.
- A merge to `main` deploys by `terraform apply`. The application release keeps
  the existing SSM deployment script unchanged in behavior (Gmail activation
  checks, cold and warm starts, rollback); only where the source archive comes
  from changes.

## Resource map

| CDK resource (stack `psd401-prr-prod`) | In Terraform | Notes |
|---|---|---|
| EC2 instance `psd401-prr-prod` | `aws_instance`, imported, `prevent_destroy` | `ami`, `user_data`, `key_name` in `ignore_changes`: the root volume holds PostgreSQL and the audit trail, and none of the three may force a replacement. |
| Instance profile, runtime role `psd401-prr-prod-runtime` | imported | The role policy must fit the module's instance boundary (Bedrock below). |
| Security group `psd401-prr-prod` and its 80/443 ingress, all-outbound egress | group imported; each rule its own `aws_vpc_security_group_*_rule`, imported | Standard 08 allows 80/443 from anywhere on a public web front end. |
| Elastic IP association | `aws_eip_association`, imported | psd-aws-infra imports the allocation and lists it in `elastic_ips`. |
| Key pair `psd401-prr-prod` | not managed | Standard 08 launches use no key pair (Session Manager only). The running host keeps its key until it is next rebuilt; the pair is deleted then. |
| Buckets `psd401-prr-{access-logs,records,backups}-prod` | imported with their versioning, encryption, public-access block, policies, logging, object lock | `psd:backup` decided per bucket in the PR that imports them. |
| Secret `psd401-prr/prod/runtime` | replaced by `psd401-prr-prod-runtime` | The module reaches secrets named `psd401-prr-*` only. A person copies the value (never generated); `PRR_RUNTIME_SECRET_ID` moves in the same release; the old secret is deleted after. |
| Four CloudWatch alarms `psd401-prr-prod-*` | imported | Actions move to the shared `psd-alerts` topic (standard 08 "Connect to the shared tiers"). |
| SNS topic `psd401-prr-prod-alarms` and its email subscriptions | retired | Replaced by `psd-alerts`. |
| DLM policy and its role | retired | Standard 08 "Backups": app repos write no DLM. The instance gets `psd:backup = daily-14d` (psd-aws-infra's AWS Backup plan). This drops the 48 hourly snapshots; the daily application backup and the audit stream stay. |
| SSM document `psd401-prr-prod-email-diagnostics` | imported | Needs `ssm` support in the module. |
| SSM association `psd401-prr-prod-application` (the deploy script) | `aws_ssm_association` with the same script | The source archive comes from `git archive` of the merged commit, uploaded to a new `psd401-prr-releases-prod` bucket, instead of a CDK asset. Needs `ssm` support in the module. |
| Bedrock grants on system inference profiles | application inference profiles tagged `psd:repo = psd401-prr` | The module's instance boundary allows Bedrock only through the app's own application inference profiles; the advisory model list moves to their ARNs. |
| `CDKMetadata`, outputs, CDK bootstrap asset | dropped | Not imported (standard 08). |
| Stack `psd401-prr-terraform-state` (bucket `psd401-prr-terraform-state-338414773271`) | `infra/terraform/google-identity` state moves to `psd-tfstate-psd401-us-west-2`; the bucket is retired after | Separate, later step. |

## Order of work

Each line is a pull request unless it says otherwise. Steps marked **person**
are done by a person; agents never apply, import or deploy against the account.

1. psd-aws-infra: the app's entry in `local.apps` with no services yet: its
   plan and deploy roles and boundaries (psd401/psd-aws-infra#296).
2. psd-aws-infra: import the Elastic IP allocation.
3. psd-aws-infra: `ssm` in `modules/app-bootstrap` (documents and associations
   named `<repo>-*`, run only on the app's own tagged instances).
4. This repo, CDK, **person deploys once (break-glass)**:
   - every resource `RETAIN`, termination protection off;
   - `psd:repo = psd401-prr` on every resource (the deploy role changes only
     EC2 resources carrying that tag and can't add it to one that lacks it);
     security group rules take no tags from CloudFormation, so a person tags
     the rules too;
   - `psd-boundary-instance-psd401-prr` (from step 1) on the runtime role;
   - the DLM policy and its role removed, and `psd:backup = daily-14d` on the
     instance, so no `psd401-prr-*` role is left without the instance boundary
     (psd-aws-infra RUNBOOK.md §5 step 5, option b).
5. psd-aws-infra: the entry's services (`ec2`, `s3`, `secretsmanager`,
   `cloudwatch`, `bedrock`, `ssm`), `elastic_ips` and `metric_namespaces`.
6. This repo: `infra/terraform/prod/` with the `import` blocks and a plan
   workflow on pull requests.
7. **Person:** delete the CloudFormation stack `psd401-prr-prod`. The resources
   stay.
8. Merge step 6 and approve its apply. The first plan after import shows no
   changes beyond the imports.
9. This repo: the release path (releases bucket, the association, the deploy
   workflow), the new secret and its value (**person copies it**), the alarms
   on `psd-alerts`, the Bedrock profiles. One PR each where they can be
   separated.
10. This repo: delete `infra/cdk/`, amend ADR 0002 and `docs/aws-deploy.md`,
    and update `AGENTS.md`.

Until step 8 a deploy is still the CDK command, run by a person. Between steps
7 and 8 no deploy runs.
