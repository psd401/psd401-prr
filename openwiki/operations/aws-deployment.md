---
type: Operations
title: AWS Production Deployment
description: The production deployment path for prr.psd401.net - the single CDK command that releases the psd401-prr-prod stack, what the release does on the host, the Terraform state and google-identity roots, the runtime configuration contract, the alarms, and what changes when the ADR 0005 Terraform cutover happens.
tags: [operations, deployment, aws, cdk, terraform, production, release]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T08:16:58.523Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-b8281912f974a5b10096a56c
    resource: repo://apps/configuration/management/commands/import_environment_settings.py
  - id: openwiki-source-c38ab1fc09ade61eba672fca
    resource: repo://config/runtime_secrets.py
  - id: openwiki-source-d77a9b418e99ecc4c3e8e73f
    resource: repo://docs/aws-deploy.md
  - id: openwiki-source-7bec2303ede6d921844f36aa
    resource: repo://docs/decisions/0005-terraform-migration.md
  - id: openwiki-source-e2fbade91419226c970833fb
    resource: repo://infra/cdk/lib/app.ts
  - id: openwiki-source-c85ca179847b024ede914f75
    resource: repo://infra/cdk/lib/config.ts
  - id: openwiki-source-ecdf6298a0cb124ebc44967d
    resource: repo://infra/cdk/lib/prr-hosting-stack.ts
  - id: openwiki-source-5be3be7ecc4a0af947830f2a
    resource: repo://infra/cdk/lib/shared-subnet.ts
  - id: openwiki-source-6c2c40ac54fb0e17fe82fa0f
    resource: repo://infra/cdk/lib/terraform-state-stack.ts
  - id: openwiki-source-f821d3a23ba0a9110e02ccbc
    resource: repo://infra/cdk/README.md
  - id: openwiki-source-2ea24a6cba5186255e818cc1
    resource: repo://infra/cdk/rehearsal/README.md
  - id: openwiki-source-94282d70dd6eb5295805c25f
    resource: repo://infra/cdk/test/app.test.ts
  - id: openwiki-source-165feff2f09c69b768e91e60
    resource: repo://infra/cdk/test/prr-hosting-stack.test.ts
  - id: openwiki-source-92093b862030757e6abbfc73
    resource: repo://infra/cdk/test/stateful-logical-ids.test.ts
  - id: openwiki-source-0e3f21dba352afd8b178b66e
    resource: repo://infra/terraform/google-identity/variables.tf
  - id: openwiki-source-1630363a87708fe2a476fe0c
    resource: repo://infra/terraform/google-identity/versions.tf
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---

# AWS Production Deployment

Production (`prr.psd401.net`) is released by one CDK deployment of the
`psd401-prr-prod` stack. Until the cutover step in
[ADR 0005](../../docs/decisions/0005-terraform-migration.md), `infra/cdk/`
(TypeScript, run with bun) is the only AWS provisioning path for this
application: changes to its AWS resources are made there and nowhere else. There
is no console, CLI, or Terraform path for this application's resources. The
production environment is the only deployed target; the development environment
was decommissioned on 2026-10-13, and the CDK app builds only the production
configuration.

## The release command

From a checkout of merged `main`, run this command:

```bash
cd infra/cdk && bunx cdk deploy psd401-prr-prod --require-approval never --profile psd401-prr-prod
```

That command is the whole release procedure. No step may sit between the merge
to `main` and this command, and local or CI test results are not prerequisites
for running it ([AGENTS.md](../../AGENTS.md); [docs/aws-deploy.md](../../docs/aws-deploy.md)).
The gates that do apply run before merge; see [Before merge and deploy](#before-merge-and-deploy).

## Stacks and what they own

The stacks are assembled by `createPrrApp()` in
[`infra/cdk/lib/app.ts`](../../infra/cdk/lib/app.ts), which `bin/prr.ts`
synthesizes. The production stack `psd401-prr-prod` is constructed with
termination protection **off**: ADR 0005 requires every resource that Terraform
will adopt to be deletable with its data retained, and the stack is built that
way. The instance itself has API termination disabled. The separate
`psd401-prr-terraform-state` stack carries termination protection and
bootstraps Terraform state (see [Terraform state and identity roots](#terraform-state-and-identity-roots)).
The district tag set is applied to every resource at the app level. The hosting
stack overrides the data classification to `student-pii` because it holds
FERPA-covered records ([`prr-hosting-stack.ts`](../../infra/cdk/lib/prr-hosting-stack.ts)).

The hosting stack owns the production instance, its root volume and backup
policy, the records and backups buckets, the runtime role and secret, and the
alarm topic. Every CloudFormation resource in the stack is marked `Retain` by an
aspect, except the Data Lifecycle Manager snapshot policy and its role and the
stack's alarm topic, which ADR 0005 retires with the stack. Deleting the stack
therefore leaves the instance, its Elastic IP association, the buckets, and the
runtime secret in place.

## Before merge and deploy

These conditions hold before the release command is run from merged `main`:

- **Merge gates.** AGENTS.md requires the test suite to pass, the frontend and
  `infra/cdk` gates in [`docs/development.md`](../../docs/development.md), and at
  least 80 percent patch coverage on added lines. These gate the merge. The
  release command does not require their results to be present.
- **Synthesis gate.** `cdk synth` fails on any unacknowledged cdk-nag
  AwsSolutions or CfnGuard finding. Each acknowledgment sits beside its resource
  with a reason. Agents may propose one, but a human reviews and merges it.
- **Instance-replacing changes.** Run `cdk diff` before any deploy that touches
  the production instance. A new AMI id, a different subnet id, or any change to
  the instance's `SubnetId` replaces the host, and its Docker state is lost. The
  root volume that holds PostgreSQL is retained with `DeleteOnTermination: false`.
- **Runtime secret seeded.** The stack creates the runtime secret empty. Every
  Django process refuses to start until an operator seeds it with the live keys
  (see [Runtime secret and environment files](#runtime-secret-and-environment-files)).
  Seeding was done once on 2026-10-14 and is repeated only deliberately.
- **Host environment files reused.** Each release reuses the production host's
  private `.env` and `.env.app`. Never copy an example environment file over
  either one.

## Terraform state and identity roots

Two Terraform-related roots sit beside the production stack, and neither
provisions this application's resources:

- The `psd401-prr-terraform-state` CDK stack bootstraps one private, versioned,
  retained S3 bucket for Terraform state, encrypted with S3-managed keys, with
  SSL enforced and data classification `internal`
  ([`terraform-state-stack.ts`](../../infra/cdk/lib/terraform-state-stack.ts)). It
  is a separate stack because a backend cannot create its own storage. Its
  classification is `internal`, because state holds project, organization, and
  role identifiers but no records or requester data.
<!-- openwiki: broken internal link [../../infra/terraform/google-identity] file "../../infra/terraform/google-identity" does not exist. Fix the href or restore the target, then delete this comment. -->
- The Terraform root in [`infra/terraform/google-identity/`](../../infra/terraform/google-identity)
  keeps its state in that bucket under its own key, with native S3 lockfile
  locking (`use_lockfile`). Its `aws_runtimes` variable accepts only the
  production account and role pair, and the runtime role's name is the contract
  it matches ([`variables.tf`](../../infra/terraform/google-identity/variables.tf);
  [`versions.tf`](../../infra/terraform/google-identity/versions.tf)). See
  [Google Identity](../architecture/google-identity.md).

## What one release does

```mermaid
flowchart TD
  M["Merge to main"] --> A["cdk deploy uploads repo as S3 asset"]
  A --> B["SSM association runs deploy script on host"]
  B --> C{"Lock and start mode"}
  C -->|partial runtime| X["Hard failure"]
  C -->|all three services live: warm| D["Backup before migrate"]
  C -->|no service live: cold| E["Bring up db redis clamav, then web worker beat disabled, then backup"]
  D --> F["Migrate, import settings, verify settings secrets"]
  E --> F
  F --> G["Replace clamav, converter, and web"]
  G --> H["Replace beat and worker, Gmail poll proof when enabled"]
  H --> I["Public /request and asset probe"]
  I --> J["Point cdk-current at release, prune housekeeping"]
  G -. "failure, warm only" .-> R["Restore previous image and runtime"]
  H -. "failure, warm only" .-> R
```

The diagram is the release path from merge to the public probe. The rollback
branch applies only to a warm start.

CDK packages the repository as an application asset and uploads it to the CDK
asset bucket. The asset excludes `.env` and `.env.*` files, `openwiki/`, `docs/`
screenshots, `frontend/` build output and dependencies, local agent scratch
directories, Terraform state and variable files, `node_modules`, and the CDK and
frontend test directories, so the host never receives operator-held secrets,
generated wiki pages, or a second copy of the tests
([`prr-hosting-stack.ts`](../../infra/cdk/lib/prr-hosting-stack.ts)).

The deployment itself is an SSM association (`AWS-RunShellScript`) that targets
the production host. The association allows a 3300-second command timeout and a
3600-second wait for success, so CloudFormation does not report success until the
host script finishes. The script is generated by the CDK stack, not hand-written on
the host, and the host reads it from the association.

On the host the script:

1. takes a non-blocking deployment lock (`/srv/prr/deployment.lock`) and exits
   with `application_deployment_lock_failed` rather than running concurrently;
2. unpacks the asset into `/srv/prr/cdk-releases/<hash>/` and builds the image
   from it, tagged by release;
3. reuses the host's existing private `.env` and `.env.app` files. It writes a
   copy of the runtime `.env.app` into the release and links `.env` to the host's
   runtime configuration; the CDK asset never carries those files;
4. classifies the start mode. If `web`, `worker`, and `beat` are all running, the
   release is a **warm** replacement. If none is running, it is a **cold** start
   for a stopped stack. A partial runtime (some but not all services live) is a
   hard failure, because its live evidence cannot be trusted;
5. for a warm start, takes an application backup before any migration
   ([backups.md](backups.md));
6. for a cold start, brings up the database, Redis, and ClamAV, starts `web`,
   `worker`, and `beat` in the disabled Gmail mode, waits for `web` to be healthy,
   and then takes the same backup. The backup is still a restore point before
   `manage.py migrate`;
7. runs `manage.py migrate`, then `import_environment_settings` in the worker
   service (the only service that sees the Gmail activation overlay), then
   `verify_settings_secrets`;
8. replaces the ClamAV scanner when its configuration changed, waits for it to be
   healthy, does the same for the converter sandbox, and then replaces `web`;
9. replaces `beat` and `worker`, and verifies the Gmail inbound poll in the
   enabled Gmail mode (see below);
10. probes the public intake form over HTTPS (see below);
11. points `/srv/prr/cdk-current` at the new release and records its version;
12. runs housekeeping (image, build-cache, and release pruning), which is non-fatal.

### Rollback and cold-start boundary

The ERR trap is armed before the first mutation and disarmed only after the
public probe succeeds, immediately before `/srv/prr/cdk-current` moves. On a
**warm** start, a failure after the first mutation restores the previous image
(through a local tag, so Compose does not try to pull a bare digest), restores
the previous scanner configuration, recreates `web`, `worker`, `beat`, and
`caddy` on the previous runtime, and then verifies that restored runtime. A
**cold** start has no previous image or runtime to restore. A failure there
leaves the staged release, the unchanged `cdk-current` pointer, and the container
state in place, and the script reports `application_cold_start_rollback_unavailable`
([`prr-hosting-stack.ts`](../../infra/cdk/lib/prr-hosting-stack.ts);
[rehearsal scenarios](../../infra/cdk/rehearsal/README.md)).

Housekeeping runs only after the new containers are verified healthy and the
rollback trap is disarmed. It has three parts, and they differ in how they treat
unreadable state:

- **Images.** Superseded images are removed with a plain `docker rmi`, never a
  forced one, and the build cache is pruned. An image whose record cannot be read
  is treated as pinning nothing, but Docker still refuses to remove any image a
  container, running or stopped, references.
- **Release directories.** Only release-hash directories are candidates. The
  prune keeps the live release, every release a container's compose working
  directory or bind mount points into, every release the deployment record names,
  and the three most recent. If the container inventory or a present but unreadable
  deployment record cannot be read, it deletes nothing and reports
  `release prune skipped:`.
- **Reporting.** The deploy output records the release-directory count and the
  free space on the root filesystem.

Housekeeping cannot undo a successful deployment.

## Gmail inbound and the public form

A release preserves an inbound Gmail activation that was already approved, but
only from the exact private activation overlay
(`/srv/prr/.gmail-inbound-activation.compose.yml`), whose content the script
validates. Whether inbound polling is on is decided by the Gmail switches in the
application's settings store, not by the overlay file. The deployment gates its
continuity proof on the stored switches, and it fails if the store cannot be read
rather than treating the mailbox as off.

When inbound is enabled, the release:

- checks the Gmail mailbox and converts stored eligible unmatched receipts for the
  exact mailbox and inbound identity, then replays the durable Gmail checkpoint.
  It reports only aggregate reconciled and remaining counts;
- requires the checkpoint to fall inside the bounded resync window;
- enqueues a new minute-scheduled poll after `beat` is replaced, and requires the
  replacement `worker` to complete that exact task and advance the checkpoint
  before the deployment succeeds.

A failed or missing post-deploy poll fails the deployment, which then rolls back on
a warm start. Intake is therefore not silently left disabled by a release.

The same transaction performs a non-submitting HTTPS check of `/request`. It
requires both signed-form bootstrap cookies and fetches the built JavaScript
asset. The probe proves the public form bootstrap is served. It does not submit to
the API and creates no synthetic public-records request.

## Runtime secret and environment files

Production keeps `DJANGO_SECRET_KEY` and `PRR_SETTINGS_ENCRYPTION_KEY` in the AWS
Secrets Manager secret `psd401-prr/prod/runtime`, not in host env files, once
`PRR_RUNTIME_SECRET_ID` is set in `docker-compose.aws.yml`. The CDK stack creates
the secret empty and retains it on stack deletion. The stack never writes its
value; an operator seeds it once from the live keys, and a new or generated key
would strand every stored setting. Every Django process reads the secret through
the instance role at start and refuses to start if it is missing, unreadable, or
malformed ([`runtime_secrets.py`](../../config/runtime_secrets.py)). The stack's
runtime role's only Secrets Manager permission is `GetSecretValue` on this secret.

The host's `.env` and `.env.app` files are not created by the release. The release
reuses them, and the deployment script refuses inline copies of the runtime keys
when the secret id is set. Every deploy runs `verify_settings_secrets`, which fails
the deployment if stored settings secrets do not decrypt under the release's key.

Settings that a district tunes (switches, limits, domains, Google identities, and
sign-in) are changed in the application at **Configuration > District settings**,
not by a release. Only the bootstrap set stays in `.env.app`; the rest were
imported once and a later `.env.app` line for them does nothing
([docs/aws-deploy.md](../../docs/aws-deploy.md);
[configuration.md](../architecture/configuration.md)). The import runs in the
worker service right after `migrate`, is idempotent, and never overwrites a stored
decision. If a deployed value for a key that has not been imported yet is one the
application would refuse (out of bounds or malformed), the import fails before
writing anything and names each such key, so the deploy fails and rolls back.
Fix the named value in `.env.app` and redeploy.

## Alarms and notifications

The stack creates four CloudWatch alarms. Each one notifies the stack's own SNS
topic `psd401-prr-prod-alarms` and the account's shared `psd-alerts` topic, on both
ALARM and OK transitions:

- `psd401-prr-prod-app-backup-missing-or-failed` (daily application backup);
- `psd401-prr-prod-root-disk-filling` (root volume at or above 80%);
- `psd401-prr-prod-gmail-inbound-missing-or-failed` (two consecutive failed health
  values or two minutes of missing poll telemetry);
- `psd401-prr-prod-audit-stream-behind` (the 15-minute off-host audit stream more
  than an hour behind, or silent for an hour).

All four treat missing data as breaching, so a stopped backup job, a stopped disk
reporter, a silent Gmail poll, or a stopped audit stream raises an alarm rather
than reading as healthy. The stack's topic emails the addresses in `alarmEmails`
in [`config.ts`](../../infra/cdk/lib/config.ts). Each recipient must confirm AWS's
subscription email before it receives anything. The alarm for inbound Gmail notes
that a compose invocation made without the activation overlay silently disables
polling, so production must be operated through `prr-compose`
([backups.md](backups.md#monitoring-and-failure-response);
[background-jobs.md](../architecture/background-jobs.md#gmail-poll-telemetry)).

## Infrastructure boundaries

The hosting stack does not own, and must not change or release:

- the VPC, the internet gateway, the Route 53 zone and DNS records, the Elastic IP
  allocation, or the CDK bootstrap stack. The production Elastic IP is a pinned
  allocation the stack only associates;
- the production subnet, which belongs to psd-aws-infra. The stack finds it by its
  standard tags and fails synth unless exactly one subnet matches
  ([`shared-subnet.ts`](../../infra/cdk/lib/shared-subnet.ts));
- any shared DMZ route table, NACL, or subnet, which the stack never references.

Some changes replace the production instance (see [Before merge and deploy](#before-merge-and-deploy)).
The stack retains the instance, its Elastic IP association, the buckets, and the
runtime secret, and the instance has API termination disabled.

The security group admits only ports 80 and 443. There is no SSH ingress; AWS
Systems Manager is the management path. The runtime role's name is a contract:
the Terraform `google-identity` root matches it to federate keyless Google
lookups, so renaming it or calling as a user rather than the role breaks those
lookups ([Google Identity](../architecture/google-identity.md)).

The runtime role's S3 grant is scoped to application namespaces. Backups are
write-only: the role can add objects under the app-backups prefix, conditioned on
`if-none-match` and SSE-S3, but cannot read or delete the backups already there.

The fixed Systems Manager email diagnostics and inbound-activation documents are
parameter-free. The runtime role cannot read Parameter Store, and no
parameterized or general deployment document exists.

## Terraform cutover (ADR 0005)

[ADR 0005](../../docs/decisions/0005-terraform-migration.md) is accepted as a plan
and is in progress. It moves the production stack from CDK to Terraform in place,
by adopting the existing resources with `import` blocks. Until its cutover step
(order step 7 below), `infra/cdk/` stays the only provisioning path, and the CDK
command in [The release command](#the-release-command) is still the release path.

The ADR's order of work:

1. psd-aws-infra gives the app its entry, with its plan and deploy roles and
   boundaries.
2. A person deploys the CDK app with the pre-move changes. Most of them are
   already in this repository: resources Terraform will adopt are `Retain`, the
   production stack's termination protection is off, `psd:repo` is set on every
   resource, the instance carries `psd:backup = daily-14d`, the DLM role is renamed
   outside the `psd401-prr-*` pattern, and every alarm also notifies `psd-alerts`.
3. psd-aws-infra adds `ssm` support to its app bootstrap module.
4. psd-aws-infra adds the app's services, metric namespaces, Elastic IP allocation,
   and the runtime role to its hand-built list.
5. This repository adds `infra/terraform/prod/` with `import` blocks, the release
   path (a releases bucket, a deploy command document, a deploy workflow), a new
   runtime secret, and a plan workflow on pull requests. A person copies the secret
   value and deploys that with CDK.
6. A person checks that AWS Backup has a recovery point for the host and then
   deletes the CloudFormation stack `psd401-prr-prod`. The DLM policy and the
   stack's alarm topic go with it.
7. **Cutover.** Merging step 5 and approving its apply shows a first plan with no
   changes beyond the imports. From here a merge to `main` deploys from GitHub,
   and the reviewer's approval in the `prod` environment is the gate. Between
   steps 6 and 7 no deploy runs.
8. psd-aws-infra takes the runtime role out of its hand-built list, and this
   repository imports the role and its instance profile.
9. This repository deletes `infra/cdk/`, amends ADR 0002 and `docs/aws-deploy.md`,
   and updates AGENTS.md.

What changes at cutover:

- **Deploy trigger.** A merge to `main` runs `terraform apply` through the deploy
  role, instead of a person running the CDK command.
- **Source archive.** The release archive is a `git archive` of the merged commit,
  uploaded to a new releases bucket, instead of a CDK asset. The SSM deployment
  script keeps the same behaviour: Gmail activation checks, cold and warm starts,
  and rollback.
- **Recovery point.** Host snapshots move from DLM (hourly and daily) to AWS Backup
  (daily). A lost root volume could then lose about a day of PostgreSQL rather
  than about an hour. The daily application backup and the 15-minute off-host
  audit stream remain. The CIO accepted this on 2026-12-18.
- **Secret and key pair.** The runtime secret is replaced by a new secret; a
  person copies the value, which is never generated, and the old secret is deleted
  afterwards. The instance launches without a key pair, which Terraform does not
  manage.
- **Dropped.** `CDKMetadata`, the stack outputs, and the CDK bootstrap asset are not
  imported.

Until step 7, a deploy is still the CDK command run by a person, and the procedures
above are the operative ones.

## Synthesis gates and tests

`infra/cdk` is gated at synthesis. The app applies the cdk-nag AwsSolutions pack
and the CfnGuard validator, and treats every unacknowledged finding as an error,
so `cdk synth` (including the credential-free synth in CI) fails on any new
finding. Each acknowledgment sits beside its resource, carries a reason, and needs
human review. Agents may propose one; they do not merge one
([`app.ts`](../../infra/cdk/lib/app.ts)).

The unit tests in `infra/cdk/test/` assert the stack's template and the deploy
script's text: tag sets, retention, termination protection, subnet lookup, rollback
ordering, release and image pruning, and the alarms. They cannot prove what the
script does on a host. The logical-ID pin tests in
[`stateful-logical-ids.test.ts`](../../infra/cdk/test/stateful-logical-ids.test.ts)
fail when a stateful resource's logical ID changes, because a changed ID means
CloudFormation replaces the resource. The rehearsal harness in `infra/cdk/rehearsal/`
runs the synthesized deploy script in an Ubuntu container against stubbed Docker,
systemctl, and curl. It covers warm, cold, and partial runtimes, and failure
injection for migrate, backup, stop, and Gmail verification
([rehearsal README](../../infra/cdk/rehearsal/README.md)). Run `bun run rehearse`
from `infra/cdk` when the deploy script changes.

## Operating boundaries

- Release only from merged `main` with the single command above.
- Do not change production resources outside `infra/cdk/`, and do not run a
  console or CLI change against them.
- Do not release a new environment or a second production stack. Production is the
  only deployed target.
- Do not rotate the runtime secret or create a new settings key as a routine step.
- Check the Gmail switches in **Configuration > District settings** before treating
  a failing inbound alarm as a fault.
- Operator steps that run on the host go through `prr-compose`, not
  `docker compose` ([deployment.md](deployment.md)).
