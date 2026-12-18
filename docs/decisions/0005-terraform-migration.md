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
| Instance profile, runtime role `psd401-prr-prod-runtime` | imported last, with `psd-boundary-instance-psd401-prr` | Its policy fits that boundary only after the secret and Bedrock rows below. Until then psd-aws-infra lists it in `hand_built_resources` (RUNBOOK.md §5 step 5, option a), so the pipeline can't pass or change it. |
| Security group `psd401-prr-prod` and its 80/443 ingress, all-outbound egress | group imported; each rule its own `aws_vpc_security_group_*_rule`, imported | Standard 08 allows 80/443 from anywhere on a public web front end. |
| Elastic IP association | `aws_eip_association`, imported | psd-aws-infra imports the allocation and lists it in `elastic_ips`. |
| Key pair `psd401-prr-prod` | not managed | Standard 08 launches use no key pair (Session Manager only). The running host keeps its key until it is next rebuilt; the pair is deleted then. |
| Buckets `psd401-prr-{access-logs,records,backups}-prod` | imported with their versioning, encryption, public-access block, policies, logging, object lock | `psd:backup` decided per bucket in the PR that imports them. |
| Secret `psd401-prr/prod/runtime` | replaced by `psd401-prr-prod-runtime` | The module reaches secrets named `psd401-prr-*` only. A person copies the value (never generated); `PRR_RUNTIME_SECRET_ID` moves in the same release; the old secret is deleted after. |
| Four CloudWatch alarms `psd401-prr-prod-*` | imported | Actions move to the shared `psd-alerts` topic (standard 08 "Connect to the shared tiers"). |
| SNS topic `psd401-prr-prod-alarms` and its email subscription | deleted with the stack | Every alarm notifies both it and `psd-alerts` until then. |
| DLM policy and its role | deleted with the stack | Standard 08 "Backups": app repos write no DLM. The instance carries `psd:backup = daily-14d` (psd-aws-infra's AWS Backup plan, live today) from the next CDK deploy, so both run until the stack is deleted, and a person checks for an AWS Backup recovery point first. The role is renamed `dlm-snapshots-psd401-prr-prod`, outside the `psd401-prr-*` pattern the deploy role may pass to EC2. |
| SSM document `psd401-prr-prod-email-diagnostics` | imported | Needs `ssm` support in the module. |
| SSM association `psd401-prr-prod-application` (the deploy script) | `aws_ssm_association` with the same script | The source archive comes from `git archive` of the merged commit, uploaded to a new `psd401-prr-releases-prod` bucket, instead of a CDK asset. Needs `ssm` support in the module. |
| Bedrock grants on system inference profiles | application inference profiles tagged `psd:repo = psd401-prr` | The module's instance boundary allows Bedrock only through the app's own application inference profiles; the advisory model list moves to their ARNs. |
| `CDKMetadata`, outputs, CDK bootstrap asset | dropped | Not imported (standard 08). |
| Stack `psd401-prr-terraform-state` (bucket `psd401-prr-terraform-state-338414773271`) | `infra/terraform/google-identity` state moves to `psd-tfstate-psd401-us-west-2`; the bucket is retired after | Separate, later step. |

## Recovery point

Today the host has 48 hourly and 14 daily DLM snapshots, so a lost root volume
loses at most about an hour of PostgreSQL. With AWS Backup only, that becomes
about a day; the daily application backup (`docs/backups.md`) stays, and the
audit stream keeps an off-host copy of the audit trail about 15 minutes behind.
The CIO accepted the daily recovery point on 2026-12-18, as the standard 08
"Backups" plan the CIO approved on 2026-11-01 already sets for every host.

## Order of work

Each line is a pull request unless it says otherwise. Steps marked **person**
are done by a person; agents never apply, import or deploy against the account.

1. psd-aws-infra: the app's entry in `local.apps` with no services: its plan
   and deploy roles and boundaries (psd401/psd-aws-infra#296, merged
   2026-12-18).
2. This repo, CDK, **person deploys it** (the normal deploy command):
   - every resource Terraform takes over is `Retain`, and termination
     protection is off;
   - `psd:repo = psd401-prr` on every resource (the deploy role changes only
     EC2 resources carrying that tag, and can't add it to one that lacks it);
   - `psd:backup = daily-14d` on the instance, alongside DLM;
   - the DLM role renamed out of the `psd401-prr-*` pattern;
   - every alarm notifies `psd-alerts` as well as the stack's own topic.
3. psd-aws-infra: `ssm` in `modules/app-bootstrap` (command documents named
   `<repo>-*`, sent only to the app's own tagged instances).
4. psd-aws-infra: the entry's services (`ec2`, `s3`, `secretsmanager`,
   `cloudwatch`, `bedrock`, `ssm`), `metric_namespaces`, `elastic_ips`, and
   the runtime role in `hand_built_resources`. The Elastic IP allocation is
   imported there too.
5. This repo: `infra/terraform/prod/` with the `import` blocks (all but the
   runtime role and its instance profile), the release path (releases bucket,
   deploy command document, deploy workflow), the new secret, the Bedrock
   application inference profiles, and a plan workflow on pull requests. The
   runtime role (still CDK's) gains read of the new secret and the profiles;
   **a person copies the secret value** and deploys that with CDK.
6. **Person:** check that AWS Backup has a recovery point for the host, then
   delete the CloudFormation stack `psd401-prr-prod`. DLM and the stack's
   alarm topic go with it; everything else stays.
7. Merge step 5 and approve its apply. The first plan after import shows no
   changes beyond the imports. From here a merge deploys from GitHub.
8. psd-aws-infra: take the runtime role out of `hand_built_resources`; this
   repo imports it and its instance profile with the instance boundary, and
   drops the old secret and the system inference profile grants.
9. This repo: delete `infra/cdk/`, amend ADR 0002 and `docs/aws-deploy.md`,
   and update `AGENTS.md`.

Until step 7 a deploy is still the CDK command, run by a person. Between steps
6 and 7 no deploy runs.
