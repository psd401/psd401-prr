---
type: Operations
title: AWS Production Deployment
description: The production deployment path for prr.psd401.net - the single CDK command that releases the psd401-prr-prod stack, the Terraform state and google-identity roots, the runtime configuration contract, and the gates that must hold before merge and deploy.
tags: [operations, deployment, aws, cdk, terraform, production, release]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-14T08:21:12.744Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-b8281912f974a5b10096a56c
    resource: repo://apps/configuration/management/commands/import_environment_settings.py
  - id: openwiki-source-c38ab1fc09ade61eba672fca
    resource: repo://config/runtime_secrets.py
  - id: openwiki-source-d77a9b418e99ecc4c3e8e73f
    resource: repo://docs/aws-deploy.md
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
  - id: openwiki-source-0e3f21dba352afd8b178b66e
    resource: repo://infra/terraform/google-identity/variables.tf
  - id: openwiki-source-1630363a87708fe2a476fe0c
    resource: repo://infra/terraform/google-identity/versions.tf
generated: { by: "openwiki/0.9.0", at: "2026-12-14T08:21:12.744Z" }
---

# AWS Production Deployment

Production (`prr.psd401.net`) is released by one CDK deployment of the
`psd401-prr-prod` stack. That stack is the only AWS provisioning path: changes
to AWS resources for this application are made in `infra/cdk/` (TypeScript, run
with bun) and nowhere else. There is no console, CLI, or Terraform path for this
application's resources. The production environment is the only deployed target;
the development environment was decommissioned on 2026-10-13, and the CDK app
builds only the production configuration.

## The release command

From a checkout of merged `main`, run the command below, where
`<production profile>` is the operator's AWS CLI profile for the production
account:

```bash
cd infra/cdk && bunx cdk deploy psd401-prr-prod --require-approval never --profile <production profile>
```

That command is the whole release procedure. No step may sit between the merge
to `main` and this command, and local or CI test results are not prerequisites
for running it ([AGENTS.md](../../AGENTS.md); [docs/aws-deploy.md](../../docs/aws-deploy.md)).
The gates that do apply run before merge; see [Before merge and deploy](#before-merge-and-deploy).

## Stacks and what they own

The stacks are assembled by `createPrrApp()` in
[`infra/cdk/lib/app.ts`](../../infra/cdk/lib/app.ts), which `bin/prr.ts`
synthesizes. The production stack is constructed as `psd401-prr-prod` and
carries termination protection. It sits beside a separate
`psd401-prr-terraform-state` stack, which also carries termination protection and
bootstraps Terraform state (see [Terraform state and identity roots](#terraform-state-and-identity-roots)).
The district tag set is applied to every resource at the app level. The hosting
stack overrides the data classification to `student-pii` because it holds
FERPA-covered records ([`prr-hosting-stack.ts`](../../infra/cdk/lib/prr-hosting-stack.ts)).

The hosting stack owns the production instance, its root volume and backup
policy, the records and backups buckets, the runtime role and secret, and the
alarm topic.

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
  retained S3 bucket for Terraform state, encrypted with S3-managed keys. It is a
  separate stack because a backend cannot create its own storage. Its data
  classification is `internal`, because state holds project, organization, and
  role identifiers but no records or requester data.
<!-- openwiki: broken internal link [../../infra/terraform/google-identity] file "../../infra/terraform/google-identity" does not exist. Fix the href or restore the target, then delete this comment. -->
- The Terraform root in [`infra/terraform/google-identity/`](../../infra/terraform/google-identity)
  keeps its state in that bucket under its own key, with native S3 lockfile
  locking. Its `aws_runtimes` variable accepts only the production account and
  role pair, and the runtime role's name is the contract it matches. See
  [Google Identity](../architecture/google-identity.md).

## What one release does

```mermaid
flowchart TD
  M["Merge to main"] --> A["cdk deploy uploads repo as S3 asset"]
  A --> B["SSM association runs deploy script on host"]
  B --> C{"Lock and start mode"}
  C -->|all three services live: warm| D["Backup before migrate"]
  C -->|no service live: cold| E["Bring up db redis clamav, then web worker beat disabled, then backup"]
  D --> F["Migrate, import settings, verify settings secrets"]
  E --> F
  F --> G["Replace clamav and web"]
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
directories, Terraform state and variable files, and `node_modules`, so the host
never receives operator-held secrets or generated wiki pages
([`prr-hosting-stack.ts`](../../infra/cdk/lib/prr-hosting-stack.ts)).

The deployment itself is an SSM association (`AWS-RunShellScript`) that targets
the production host. The association allows a 3300-second command timeout and a
3600-second wait for success, so CloudFormation does not report success until the
host script finishes. The script is generated by the CDK stack, not hand-written on
the host, and the host reads it from the association.

On the host the script:

1. takes a non-blocking deployment lock (`/srv/prr/deployment.lock`) and exits
   with a lock failure rather than running concurrently;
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
   healthy, and then replaces `web`;
9. replaces `beat` and `worker`, and verifies the Gmail inbound poll in the
   enabled Gmail mode (see below);
10. probes the public intake form over HTTPS (see below);
11. points `/srv/prr/cdk-current` at the new release and records its version;
12. runs housekeeping (image and release pruning), which is non-fatal.

### Rollback and cold-start boundary

The ERR trap is armed from before the first mutation until the public probe
succeeds. On a **warm** start, a failure after the first mutation restores the
previous image (through a local tag, so Compose does not try to pull a bare
digest) and recreates `web`, `worker`, `beat`, and `caddy` on the previous
runtime, then verifies that restored runtime. A **cold** start has no previous
image or runtime to restore. A failure there leaves the staged release, the
unchanged `cdk-current` pointer, and the container state in place, and the script
reports `application_cold_start_rollback_unavailable`
([`prr-hosting-stack.ts`](../../infra/cdk/lib/prr-hosting-stack.ts)).

Housekeeping runs only after the new containers are verified healthy and the
rollback trap is disarmed. It removes superseded images that no container uses
and that the deployment record does not pin, prunes the build cache, and deletes
superseded release directories while keeping the live release, any directory the
deployment record or a container references, and the three most recent. If the
container inventory or a present but unreadable deployment record cannot be read,
it deletes nothing and reports `release prune skipped:`. Housekeeping cannot undo a
successful deployment.

## Gmail inbound and the public form

A release preserves an inbound Gmail activation that was already approved, but
only from the exact private activation overlay
(`/srv/prr/.gmail-inbound-activation.compose.yml`). Whether inbound polling is on
is decided by the Gmail switches in the application's settings store, not by the
overlay file. The deployment gates its continuity proof on the stored switches,
and it fails if the store cannot be read rather than treating the mailbox as off.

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
runtime role has read access to this secret only.

The host's `.env` and `.env.app` files are not created by the release. The release
reuses them, and the deployment script refuses inline copies of the runtime keys
when the secret id is set. Every deploy runs `verify_settings_secrets`, which fails
the deployment if stored settings secrets do not decrypt under the release's key.

Settings that a district tunes (switches, limits, domains, Google identities, and
sign-in) are changed in the application at **Configuration > District settings**,
not by a release. Only the bootstrap set stays in `.env.app`; the rest were
imported once and a later `.env.app` line for them does nothing
([docs/aws-deploy.md](../../docs/aws-deploy.md);
[configuration.md](../architecture/configuration.md)). If a deployed value for a
key that has not been imported yet is one the application would refuse (out of
bounds or malformed), the import fails before writing anything and names each such
key, so the deploy fails and rolls back. Fix the named value in `.env.app` and
redeploy.

## Alarms and notifications

The stack creates three CloudWatch alarms, each wired to the single SNS topic
`psd401-prr-prod-alarms` for both ALARM and OK transitions:

- `psd401-prr-prod-app-backup-missing-or-failed` (daily application backup);
- `psd401-prr-prod-root-disk-filling` (root volume at or above 80%);
- `psd401-prr-prod-gmail-inbound-missing-or-failed` (two failed health values or
  missing telemetry).

Missing data is treated as breaching on all three. The topic emails the addresses in
`alarmEmails` in [`config.ts`](../../infra/cdk/lib/config.ts). Each recipient must
confirm AWS's subscription email before it receives anything. The alarm for
inbound Gmail notes that a compose invocation made without the activation overlay
silently disables polling, so production must be operated through `prr-compose`
([backups.md](backups.md#monitoring-and-failure-response);
[background-jobs.md](../architecture/background-jobs.md#gmail-poll-telemetry)).

## Infrastructure boundaries

The hosting stack does not own, and must not change or release:

- the VPC, the internet gateway, the Route 53 zone and DNS records, the Elastic IP
  allocation, or the CDK bootstrap stack;
- the production subnet, which belongs to psd-aws-infra. The stack finds it by its
  standard tags and fails synth unless exactly one subnet matches
  ([`shared-subnet.ts`](../../infra/cdk/lib/shared-subnet.ts));
- any shared DMZ route table, NACL, or subnet, which the stack never references.

Some changes replace the production instance (see [Before merge and deploy](#before-merge-and-deploy)).
The stack retains the instance, its Elastic IP association, the buckets, and the
runtime secret, and both stacks have termination protection.

The security group admits only ports 80 and 443. There is no SSH ingress; AWS
Systems Manager is the management path. The runtime role's name is a contract:
the Terraform `google-identity` root matches it to federate keyless Google
lookups, so renaming it or calling as a user rather than the role breaks those
lookups ([Google Identity](../architecture/google-identity.md)).

The fixed Systems Manager email diagnostics and inbound-activation documents are
parameter-free. The runtime role cannot read Parameter Store, and no
parameterized or general deployment document exists.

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
script does on a host. The rehearsal harness in `infra/cdk/rehearsal/` runs the
synthesized deploy script in an Ubuntu container against stubbed Docker, systemctl,
and curl. It covers warm, cold, and partial runtimes, and failure injection for
migrate, backup, stop, and Gmail verification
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
