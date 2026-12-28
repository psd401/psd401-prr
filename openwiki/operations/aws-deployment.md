---
type: Operations
title: AWS Deployment Infrastructure
description: How the production host for prr.psd401.net is provisioned and released on AWS after ADR 0005 - the prod Terraform root, the GitHub Deploy workflow and host release script, the google-identity root, the runtime secret and alarms, and the shared subnet and identity dependencies.
tags: [operations, deployment, aws, terraform, production, release, infrastructure]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-6766b7a0c14857435d2077c9
    resource: repo://.github/workflows/deploy.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-a67563a8278184de8264e7af
    resource: repo://apps/api/tests/test_iac_gates.py
  - id: openwiki-source-b8281912f974a5b10096a56c
    resource: repo://apps/configuration/management/commands/import_environment_settings.py
  - id: openwiki-source-c38ab1fc09ade61eba672fca
    resource: repo://config/runtime_secrets.py
  - id: openwiki-source-98221cf371eb3ccb21532739
    resource: repo://deploy/rehearsal/README.md
  - id: openwiki-source-bf9ab27dcaa173c5eba37fe0
    resource: repo://deploy/rehearsal/rehearse.sh
  - id: openwiki-source-ee35d60fd303c45ef9d1e8ca
    resource: repo://deploy/release.sh
  - id: openwiki-source-d77a9b418e99ecc4c3e8e73f
    resource: repo://docs/aws-deploy.md
  - id: openwiki-source-7bec2303ede6d921844f36aa
    resource: repo://docs/decisions/0005-terraform-migration.md
  - id: openwiki-source-a82e9e4bab95313fb6b2e6f2
    resource: repo://exceptions.yml
  - id: openwiki-source-99979295602078ea128e65ed
    resource: repo://infra/aws/prr-compose.sh
  - id: openwiki-source-1e6e137f00b2ad6ceb63350d
    resource: repo://infra/terraform/google-identity/README.md
  - id: openwiki-source-0e3f21dba352afd8b178b66e
    resource: repo://infra/terraform/google-identity/variables.tf
  - id: openwiki-source-1630363a87708fe2a476fe0c
    resource: repo://infra/terraform/google-identity/versions.tf
  - id: openwiki-source-7aaea89ff31dff5373ba4d4c
    resource: repo://infra/terraform/prod/alarms.tf
  - id: openwiki-source-e3a15987bb1f45215ec904eb
    resource: repo://infra/terraform/prod/bedrock.tf
  - id: openwiki-source-fe1671d9a02200695d791e4f
    resource: repo://infra/terraform/prod/buckets.tf
  - id: openwiki-source-3ac11969bdaa80e266ec5927
    resource: repo://infra/terraform/prod/host.tf
  - id: openwiki-source-53d8d3945e8840cd506ae130
    resource: repo://infra/terraform/prod/iam.tf
  - id: openwiki-source-16dd3f546be322f747dbe9cb
    resource: repo://infra/terraform/prod/providers.tf
  - id: openwiki-source-42d2b0bdadb969f80a22be97
    resource: repo://infra/terraform/prod/psd.auto.tfvars
  - id: openwiki-source-0bfeb3d3312fd707c6a185ce
    resource: repo://infra/terraform/prod/secret.tf
  - id: openwiki-source-80aca1933e9cd486078dd670
    resource: repo://infra/terraform/prod/ssm.tf
  - id: openwiki-source-abd3868b1efcd6338497bb85
    resource: repo://infra/terraform/prod/variables.tf
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# AWS Deployment Infrastructure

Production (`prr.psd401.net`) runs on one EC2 host. Its infrastructure is the
Terraform root `infra/terraform/prod/`, and a merge to `main` releases the
application through the GitHub `Deploy` workflow. The production stack was
first built with CDK and then adopted into Terraform in place under
[ADR 0005](../../docs/decisions/0005-terraform-migration.md). The CDK code and the
state stacks were deleted on 2026-12-22, so no CDK path remains. Production is
the only deployed environment; the development environment was decommissioned on
2026-10-13.

The page covers the release path, what each Terraform root owns, the guards that
protect retained data, what the host release script does, and the dependencies
that live in other repositories.

## What owns what

- **`infra/terraform/prod/`** owns the production host and everything attached to
  it: the instance, its security group and Elastic IP association, the runtime
  role and instance profile, the four buckets (access logs, records, backups, and
  releases), the runtime secret, the Run Command documents, the CloudWatch alarms,
  and the application inference profiles for Bedrock.
- **`infra/terraform/google-identity/`** owns the shared Google identity project
  and its keyless service accounts. It keeps its state in a Google Cloud Storage
  bucket and uses no AWS credentials. See [Google Identity](../architecture/google-identity.md).
- **psd-aws-infra** (another repository) owns the VPC and production subnet, the
  Elastic IP allocation, the deploy and plan roles, the shared `psd-alerts` topic,
  and the AWS Backup plan. The prod root reads or references these and never
  creates them.
- **`deploy/release.sh`** owns what happens on the host during a release. It is
  started by the SSM Run Command document in the prod root.

## The release path

```mermaid
flowchart TD
  M["Merge to main"] --> C["Deploy workflow detects infrastructure change"]
  C -->|prod root or exceptions changed| T["Reviewer approves prod environment then terraform apply"]
  C -->|otherwise| R
  T --> R["Reviewer approves prod environment then git archive uploaded"]
  R --> S["Run Command sends psd401-prr-prod-release to the host"]
  S --> L{"Start mode from live web worker beat"}
  L -->|partial runtime| X["Hard failure"]
  L -->|all three live| W["Warm: backup before any change"]
  L -->|none live| K["Cold: bring up db redis clamav then web worker beat then backup"]
  W --> G["Migrate then import settings then verify settings secrets"]
  K --> G
  G --> H["Replace clamav converter renderer and web"]
  H --> Q["Warm: stop old beat and worker then Gmail proof when store enabled"]
  Q --> V["Public request page and asset probe"]
  V --> P["Point cdk-current at the release then housekeeping"]
  H -. "failure after first change, warm only" .-> B["Restore previous image and runtime"]
  Q -. "failure after first change, warm only" .-> B
```

The diagram follows the workflow and `deploy/release.sh` from merge to the public
probe. The rollback branch applies only to a warm start. The `cdk-current` name
is the symlink the host kept from the CDK era; it still names the live release.

The `Deploy` workflow ([`deploy.yml`](../../.github/workflows/deploy.yml)) has
three jobs:

- **changes** compares the merge with the commit of the last successful Deploy run
  on `main`. If `infra/terraform/prod/` or `exceptions.yml` changed, or no comparable
  run exists, it marks the infrastructure as changed, so a change is not skipped
  after a cancelled or failed run.
- **prod** runs the reusable IaC checks against `infra/terraform/prod`. It plans
  with the read-only plan role on pull requests and on pushes. On a push that
  changed the infrastructure, it applies the saved plan with the deploy role only
  after a reviewer approves the `prod` GitHub environment.
- **release** runs on every push, after `prod`, in the same `prod` environment. It
  archives the merged commit with `git archive` of tracked files, uploads it to the
  releases bucket under its SHA-256, and sends the Run Command document with the
  archive hash and the commit id. It polls for up to 3500 seconds and prints only
  the status and the script's one-word failure codes. The host output stays in
  Systems Manager Run Command history because the repository's Actions logs are
  public.

Concurrency is one production change at a time, queued in merge order, never
cancelled halfway. The only steps between merge and the release are the
reviewer approvals; the test and rehearsal gates run before merge
([AGENTS.md](../../AGENTS.md)).

## The prod Terraform root

- **Tags and classification.** The provider sets the `psd:*` default tags on every
  resource (application, environment, owner, managed-by `terraform`, repo, and
  data classification). The committed `psd.auto.tfvars` sets the classification
  to `student-pii` because requester records and FERPA material are stored. The
  root validates that `repo` is `psd401-prr` and `environment` is `prod`, so it
  cannot be pointed at another application or environment.
- **Host.** One `t3a.large` instance with IMDSv2 required (hop limit 2), an
  encrypted 50 GiB gp3 root volume whose `delete_on_termination` is false, and the
  `psd:backup = daily-14d` tag that the psd-aws-infra backup plan selects.
  PostgreSQL, Redis, and the append-only audit trail live on that root volume.
- **Network attachment.** The host finds its subnet with a data source and attaches
  to the Elastic IP allocation owned by psd-aws-infra. See
  [Network and identity dependencies](#network-and-identity-dependencies).
- **Runtime role.** `psd401-prr-prod-host` with an instance profile of the same
  name and the instance permission boundary of the `psd401-prr` repository. The
  role replaced the CDK-era runtime role, which had no boundary and could read a
  secret and system Bedrock profiles the boundary does not allow.
- **Buckets.** Four buckets: access logs, records, backups, and releases. Each is
  versioned, encrypted with SSE-S3, has all public access blocked, has
  `BucketOwnerEnforced` ownership, and has a TLS-only bucket policy. The backups
  bucket has object lock in compliance mode for 30 days. Noncurrent versions expire
  after 365 days for records and access logs, 35 days for backups, and the release
  archives expire after 90 days.
- **Runtime secret.** An empty Secrets Manager secret named `psd401-prr-prod-runtime`.
  Terraform never writes its value. See [Runtime secret and environment files](#runtime-secret-and-environment-files).
- **Run Command documents.** `psd401-prr-prod-email-diagnostics`, a read-only
  diagnostic, and `psd401-prr-prod-release`, the deploy command. The release
  document takes two hex parameters only (`releaseSha256` of 64 characters and
  `commitSha` of 40 characters), checks the archive's SHA-256 against the name it
  was uploaded under, unpacks it into `/srv/prr/cdk-releases/<sha256>`, and runs
  that commit's `deploy/release.sh` with a 3300-second timeout.
- **Bedrock.** Seven application inference profiles, each a copy of a US
  cross-region system profile. The app receives their ARNs through
  `PRR_BEDROCK_PROFILE_ARNS`, and the runtime role may invoke only those profiles and
  the foundation models behind them, in three US regions.
- **Alarms.** See [Alarms](#alarms).

The resources were adopted from the CDK stack or created new as the ADR 0005
resource map describes. The ADR lists the changes its first plan was expected to
show.

## Guards and what each one protects

- **`prevent_destroy`** on the host instance, the four buckets, and the runtime
  secret. A plan that would destroy them fails instead of deleting data or keys.
- **`disable_api_termination`** on the host instance, so a terminate call from the
  console or CLI is refused.
- **`ignore_changes`** on the instance's `ami`, `user_data`, `user_data_base64`,
  and `key_name`. A new image, a changed first-boot script, or a key-pair change
  does not reach the running host through Terraform. A change that would require
  replacing the instance, such as a new subnet, is refused by `prevent_destroy`,
  so the plan fails rather than replacing the database host.
- **Key pair.** The host has no key pair managed by Terraform and no SSH ingress,
  so Systems Manager is the only management path.
- **Checkov.** The Terraform roots are scanned in CI at one pinned version.
  Each skip sits beside its resource and cites an entry in
  [`exceptions.yml`](../../exceptions.yml) with a reason, an approver role, and an
  expiry within a year. An entry is a human-reviewed decision; a rule is never
  disabled for every resource.
- **Plan review.** A pull request that changes `infra/terraform/prod` posts the plan
  as a comment, and reviewers read it before merge.

## Host security boundary

- The security group admits TCP 80 and 443 from anywhere. Port 80 serves only the
  ACME HTTP-01 challenge and the redirect to HTTPS. Egress is open to all
  destinations. There is no SSH ingress.
- The runtime role's policy grants `secretsmanager:GetSecretValue` on the runtime
  secret and nothing else in Secrets Manager.
- Session Manager and Run Command calls use the SSM agent's actions. The role can
  describe and fetch only the two command documents above.
- S3 access is scoped by prefix. The role reads and writes the record prefixes
  of the records bucket, may delete objects only under the quarantine prefixes
  (so a malware-scan verdict can remove an unsafe upload), and may list versions
  only under those quarantine prefixes.
- Backups are write-only. The role may put objects under the `app-backups/`
  prefix of the backups bucket, and only with `If-None-Match` set and SSE-S3
  encryption. It holds no read, list, or delete grant on that bucket.
- The release archive is read-only to the host: `GetObject` under the `releases/`
  prefix of the releases bucket.
- `cloudwatch:PutMetricData` is limited by condition to the `PSD401/PRR` namespace.

## Host release script

`deploy/release.sh` runs on the host under bash. It is the same script the CDK
deploy ran before the cutover, so the Gmail activation checks, the cold and warm
starts, and the rollback did not change. The main steps are:

1. **Lock.** It re-executes itself under a non-blocking `flock` on
   `/srv/prr/deployment.lock`. A second run fails with
   `application_deployment_lock_failed` and exit code 75, so two releases never
   overlap.
2. **Parameters.** The release directory must be a 64-hex directory under
   `/srv/prr/cdk-releases` and the commit id must be 40 hex, or the script exits
   with `application_release_parameters_invalid`.
3. **Start mode.** The live `web`, `worker`, and `beat` containers decide it. All
   three running is a **warm** start. None running is a **cold** start. Any other
   mix fails with `application_partial_runtime_detected`.
4. **Gmail mode.** Each live container's compose config files and switch values
   must match one of two exact states, and the activation overlay must have
   exactly the expected content and be a root-owned 0600 file. Its presence
   decides whether the replacement containers start with inbound Gmail enabled.
5. **Runtime configuration.** It copies the `.env.app` that the running release
   uses into the new release, links `.env` to the host's private runtime file, and
   forces `RUN_MIGRATIONS=false` and `AUTO_SEED=false`. The host's private env
   files are reused; a release never copies an example file over them.
6. **Build and host units.** It builds the image from the release directory
   tagged with the commit, installs the backup, disk-usage, and audit-ship units
   and timers, and refreshes the AWS CLI snap. A failed CLI refresh is logged and
   does not stop the release.
7. **Backup.** On a warm start it runs the application backup unit before any
   container change. On a cold start it first brings up `db`, `redis`, and `clamav`,
   then starts `web`, `worker`, and `beat` with Gmail disabled, waits for `web`, and
   takes the same backup. A failed backup stops the release. The cold-start
   container starts are the first changes the release makes.
8. **Migrate and settings.** `manage.py migrate` runs in the new image. Then
   `import_environment_settings` runs in the `worker` service, and
   `verify_settings_secrets` runs in the release image. A failure here on a warm
   start restores the previous runtime.
9. **Replacement.** It brings up `clamav`, `converter`, and `renderer`, waits for
   each to be healthy, then force-recreates `web` and waits for it to report
   healthy or running. Compose recreates a service here only when its
   configuration changed.
10. **Beat and worker.** On a warm start it stops the previous `beat` and then the
    previous `worker`. The worker stop waits up to 600 seconds for running tasks,
    because a slow office conversion can outlast a shorter limit.
11. **Gmail proof.** The script reads `PRR_GMAIL_ENABLED` and
    `PRR_GMAIL_INBOUND_POLL_ENABLED` from the application settings store, failing
    if the store cannot be read. When both are on it runs the continuity proof
    described in [Gmail inbound and public intake](#gmail-inbound-and-public-intake).
    Warm and cold starts both run it.
12. **Public probe.** It fetches `/request` over HTTPS and checks the form
    bootstrap, then fetches the built JavaScript entry asset.
13. **Pointer and housekeeping.** Only after the probe does it disarm the ERR trap,
    repoint `/srv/prr/cdk-current` at the release, record the version, and run
    the non-fatal housekeeping described below.

## Rollback and cold-start boundary

The ERR trap is armed before the backup and before any change. It restores only
after `deployment_mutated` is set, which happens immediately before the first
container start. It is disarmed only after the public probe succeeds, immediately
before `cdk-current` is repointed. A TERM, INT, or HUP signal runs the same
restore.

On a **warm** start, the restore tags the previous image with a local
`psd401-prr:rollback-<commit>` tag, so Compose does not try to pull a bare digest.
It then recreates `clamav` and then `web`, `worker`, `beat`, and `caddy` on the
previous configuration and verifies the restored runtime, including its Gmail
switches.

On a **cold** start there is no previous runtime to restore. The script reports
`application_cold_start_rollback_unavailable`, leaves the staged release, the
unchanged `cdk-current` pointer, and the container state in place, and exits with
the original failure. An operator must repair the stack by hand from that state.

## Housekeeping

Housekeeping runs only after the new containers are verified and the trap is
disarmed. It cannot undo a successful release, and each part is non-fatal.

- **Images.** Every local image is removed with a plain `docker rmi` unless the
  deployment record `/srv/prr/deployed-release.json` pins its image id. Docker itself
  refuses to remove an image that a container still references. The build cache is
  pruned. The record is read if present; an unreadable record pins nothing for the
  image step.
- **Release directories.** Only 64-hex release directories are candidates. The
  prune keeps the release just deployed, the release the `cdk-current` symlink
  resolves to, every release the deployment record names, every release a
  container's compose working directory or bind mount points into (running or
  stopped), and the three most recent by modification time. If the container
  inventory cannot be read, or the deployment record exists but cannot be parsed,
  it deletes nothing and prints `release prune skipped:`.
- **Reporting.** The output includes the release-directory count and the free
  space on the root filesystem.

## Gmail inbound and public intake

The compose mode for inbound mail is decided by the activation overlay at
`/srv/prr/.gmail-inbound-activation.compose.yml`. Its presence means enabled, and
the wrapper [`prr-compose.sh`](../../infra/aws/prr-compose.sh) includes the overlay
on every compose call it makes. Operators must run host compose through
`prr-compose`. A plain `docker compose up` that omits the overlay silently turns
off inbound polling, and the CloudWatch inbound alarm is the only symptom.

When the settings store has both Gmail switches on, the release:

- verifies the Gmail mailbox, reconciles stored eligible unmatched receipts for the
  exact mailbox and inbound identity, and replays the durable Gmail checkpoint. It
  reports only aggregate counts;
- requires the checkpoint to fall inside the bounded resync window, or fails with
  `gmail_checkpoint_outside_resync_window`;
- recreates `beat`, waits for a new scheduled `poll_inbound_gmail` task to appear
  on the Celery queue, records the checkpoint time, and recreates `worker` and
  `caddy`;
- waits up to five minutes for that exact task to succeed with status `ok` and
  advance the checkpoint, and fails with `gmail_post_deploy_poll_not_completed`
  otherwise, naming why the task never counted.

A failed proof fails the release, which rolls back on a warm start. Intake is not
left silently disabled by a release.

The public-intake probe is non-submitting. It fetches `/request` with a cookie jar,
requires the `csrftoken` cookie and the `prr_public_intake` form cookie with the
expected host, path, and secure and HttpOnly flags, and fetches the module script
named in the page. It creates no public-records request and sends no form data.

## Runtime secret and environment files

The Django signing key and the settings-store key live in the Secrets Manager secret
`psd401-prr-prod-runtime`, read by every Django process at start through the
instance role. `docker-compose.aws.yml` sets `PRR_RUNTIME_SECRET_ID` to that name.
[`runtime_secrets.py`](../../config/runtime_secrets.py) enforces the contract:

- the secret must be a JSON object with exactly `DJANGO_SECRET_KEY` and
  `PRR_SETTINGS_ENCRYPTION_KEY`, every value a string, and a non-empty
  `DJANGO_SECRET_KEY`. A missing, unreadable, or malformed secret stops the
  process, and no error message carries a value;
- with the id set, neither key may also be present in the environment, so an
  inline copy in a host file refuses to start;
- the process receives the values in memory and never writes them into its
  environment, so child processes inherit no secret.

Terraform creates the secret empty and retains it. A person copies the live value
into it, and the value is never generated: a new key would sign out every session
and make the stored district settings unreadable. Rotating the keys is not a
routine step.

Only the bootstrap set stays in `.env.app`. Settings a district tunes are changed
in the application at **Configuration > District settings**. The first deployment
after they moved imports each deployed value once with
`import_environment_settings`; existing rows are never overwritten. If a deployed
value for a key that is not yet imported is one the registry refuses, the import
writes nothing, names each such key, and fails the release. A warm release then
rolls back. Fix the named value in `.env.app` and redeploy. The import runs
against a deployment that has already migrated, and it runs after the first
mutation on a warm start, so the rollback path covers it.

## Alarms

[`alarms.tf`](../../infra/terraform/prod/alarms.tf) defines five CloudWatch alarms
in the `PSD401/PRR` namespace. Each sends both its ALARM and OK transitions to the
shared `psd-alerts` topic (named by the `alerts_topic_name` variable). Who receives
those notifications is decided by that topic's subscriptions in psd-aws-infra.

- `psd401-prr-prod-app-backup-missing-or-failed` fires when the daily application
  backup metric is below 1 over one day.
- `psd401-prr-prod-root-disk-filling` fires when the root disk is at or above 80
  percent for two five-minute periods.
- `psd401-prr-prod-gmail-inbound-missing-or-failed` fires after two consecutive
  failed poll health values, or two minutes of missing poll telemetry.
- `psd401-prr-prod-audit-stream-behind` fires when the 15-minute off-host audit
  stream is more than an hour behind.
- `psd401-prr-prod-backup-not-post-quantum` fires when the host's AWS CLI cannot
  send backups over post-quantum TLS. It treats missing data as not breaching,
  because the backup-missing alarm already pages when no backup reports.

The first four treat missing data as breaching, so a stopped backup job, a stopped
disk reporter, silent Gmail poll telemetry, or a stopped audit stream raises an
alarm rather than reading as healthy.

## Network and identity dependencies

- **Subnet.** The host's subnet is a `data "aws_subnet"` lookup by the shared tags
  `psd:shared = network` and the name `psd401-prr-prod`. The provider fails the plan
  unless exactly one subnet matches. The subnet belongs to psd-aws-infra, and the
  prod root never creates, changes, or routes it.
- **Elastic IP.** The root only associates the Elastic IP allocation that
  psd-aws-infra owns, through an `aws_eip_association` on the instance. The
  allocation itself is not created or released by this root.
- **VPC, DNS, and CDK bootstrap.** The prod root manages no VPC, internet gateway,
  DNS zone or records, or shared DMZ resource.
- **Runtime role name.** The google-identity root's `aws_runtimes` allowlist for
  the production account names the host role `psd401-prr-prod-host`. Google
  federation trusts that exact role name for keyless group lookups and for the
  Gmail and Vault identities. Renaming the role, or calling Google as a user rather
  than as the role, breaks those lookups.
- **google-identity validation.** `aws_runtimes` accepts only the `prod` key, a
  12-digit account id, and role names that match a strict pattern. Adding another
  runtime is a reviewed change to that validation.

## Recovery point and ADR status

[ADR 0005](../../docs/decisions/0005-terraform-migration.md) is accepted and every
step in its order of work is done. Production has deployed from GitHub since
2026-12-21. The old runtime role, its instance profile, the old runtime secret, and
the CDK state stack were removed on 2026-12-22, and the old runtime secret remains
restorable until 2027-01-21.

The host recovery point changed from DLM hourly and daily EBS snapshots to a daily
AWS Backup recovery point (the `psd:backup = daily-14d` tag). A lost root volume can
now lose about a day of PostgreSQL instead of about an hour. The daily application
backup and the 15-minute off-host audit stream remain. The CIO accepted this
recovery point on 2026-12-18. The backup procedure itself is in
[backups.md](backups.md).

## Tests and verification

- The Python tests in `apps/api/tests/` assert the Terraform roots, the workflow,
  and the release script text. They cannot prove host behavior. Examples are
  `test_google_identity_infrastructure.py`, which checks the identity state and
  federation, `test_deployment_settings.py`, which checks the secret wiring and the
  GitHub-only deploy path, and `test_iac_gates.py`, which checks the pinned Checkov
  lane and the Terraform lane order.
- [`deploy/rehearsal/`](../../deploy/rehearsal/README.md) runs the real
  `deploy/release.sh` in an Ubuntu container against stubbed `docker`, `systemctl`,
  `curl`, and `aws`. Its scenarios cover warm, cold, and partial stacks, Gmail
  enabled and disabled, bad public-intake pages, and failure injection for migrate,
  backup, stop, and Gmail verification. CI runs it in the `release-rehearsal` job.
  Run `deploy/rehearsal/rehearse.sh` when the release script changes.
- [testing.md](testing.md) describes the general test gates.

## Operating boundaries

- Change production only through merged `main` and the Deploy workflow. Do not run
  `terraform apply`, a console change, or a CLI change against production resources
  from a laptop ([AGENTS.md](../../AGENTS.md)).
- Read a Terraform plan before any change that touches the host instance, its
  subnet, or its image. A plan that replaces the instance fails and should be
  treated as a redesign, not forced.
- Do not rotate the runtime secret, or generate a new settings key, as routine
  maintenance.
- Before treating a failing inbound-Gmail alarm as a fault, check the Gmail switches
  in **Configuration > District settings**; an intended pause is recorded there.
- Operate the host through `prr-compose`, not `docker compose`
  ([deployment.md](deployment.md)).
