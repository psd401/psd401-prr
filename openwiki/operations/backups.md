---
type: Operations
title: Application Backup and Restore
description: The recovery layers for PSD401 PRR - the EBS snapshot policy, the daily PostgreSQL plus audit-ledger application backup with its manifest commit marker, the 15-minute audit stream, monitoring, and the restore verifier. The release script takes a backup before migrating, but the source does not enforce the restore drill that docs/backups.md requires before migration-bearing releases.
tags: [operations, backups, restore, postgresql, audit, production, object-lock]
openwiki:
  roles: [operations]
  change_kinds: [backup, restore, release-gate]
  source_paths:
    - infra/aws/run-app-backup.sh
    - infra/aws/backup_manifest.py
    - infra/aws/verify-app-backup-restore.sh
    - infra/aws/install-app-backup.sh
    - infra/aws/prr-app-backup@.timer
    - infra/aws/run-audit-ship.sh
    - infra/aws/prr-audit-ship@.timer
  symbols: [backup_manifest, run-app-backup.sh, manifest.json]
  test_paths:
    - apps/api/tests/test_backup_system.py
  invariants:
    - "A backup prefix without manifest.json is incomplete and must never be restored."
    - "The host can create a new backup object only when its key does not already exist; it cannot list, read, overwrite, or delete backups."
    - "A migration-bearing release requires a complete backup taken by the same release before cutover."
  validation_commands:
    - "PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_backup_system --settings=config.test_settings"
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T08:16:58.523Z
sources:
  - id: openwiki-source-164e2da859b5277df81c7d94
    resource: repo://.github/workflows/ci.yml
  - id: openwiki-source-004343a30eca86a7975707a4
    resource: repo://apps/api/tests/test_backup_system.py
  - id: openwiki-source-41e09c94331d89c8f5a048af
    resource: repo://docs/backups.md
  - id: openwiki-source-239092618702c742c5ffccc8
    resource: repo://infra/aws/backup_manifest.py
  - id: openwiki-source-b3c623ca5d46d77fde0a03cb
    resource: repo://infra/aws/install-app-backup.sh
  - id: openwiki-source-c054310992478fe1b082a44a
    resource: repo://infra/aws/prr-app-backup%40.timer
  - id: openwiki-source-daf37ac0a24b42850fb30f51
    resource: repo://infra/aws/prr-audit-ship%40.timer
  - id: openwiki-source-7181abb065a53edfbbe5e2ae
    resource: repo://infra/aws/report-disk-usage.sh
  - id: openwiki-source-d76c2d976fe5508d0426bfb3
    resource: repo://infra/aws/run-app-backup.sh
  - id: openwiki-source-de78048feeb7c780f5dad98b
    resource: repo://infra/aws/run-audit-ship.sh
  - id: openwiki-source-4b4357cda682272ae58ee686
    resource: repo://infra/aws/verify-app-backup-restore.sh
  - id: openwiki-source-ecdf6298a0cb124ebc44967d
    resource: repo://infra/cdk/lib/prr-hosting-stack.ts
  - id: openwiki-source-165feff2f09c69b768e91e60
    resource: repo://infra/cdk/test/prr-hosting-stack.test.ts
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---

# Application backup and restore

Production has two independent recovery layers, both described in
[`docs/backups.md`](../../docs/backups.md), plus a 15-minute audit stream that
narrows the loss window between daily backups. This page is the wiki's summary
of them and of the release ordering that depends on them.

- **Whole-host disaster recovery.** AWS Data Lifecycle Manager (DLM) snapshots
  the instance's EBS volume daily and hourly. It is not records retention.
- **Application backup.** A daily systemd timer (`prr-app-backup@prod.timer`)
  writes a PostgreSQL custom-format dump and a canonical, independently readable
  audit-ledger export to the production backup bucket. The manifest written last
  is the commit marker.
- **Audit stream.** A 15-minute timer ships newly added audit rows to the same
  bucket as separate objects. It is not a complete backup and is not manifest-committed.

The repository's `scripts/` directory holds no backup tooling. The backup,
verifier, and installer scripts live under `infra/aws/`.

## Schedule and installation

The backup timer fires daily at 09:30 UTC with up to 15 minutes of randomized
delay. It also fires 20 minutes after boot and is persistent, so a missed run
starts after the next boot. The unit runs one instance of
`prr-app-backup@%i.service`, a oneshot that runs as the `ubuntu` user with
the Docker socket and the backup state directory as its only writable paths.

`infra/aws/install-app-backup.sh` is the one-time turn-up path. It creates the
state directory under `/srv/prr/backups`, copies the backup helper and scripts
into root-owned locations (`/usr/local/lib/prr-backup/`, `/usr/local/sbin/`),
installs the service and timer units, installs the disk-usage reporter, enables
the backup timer, and immediately starts one backup. Production has already run
this installer; it is not a recurring update path. The installer does not read or
copy application secrets, and the backup commands run inside the already-running
web and database containers.

## What one successful run writes

Each run gets a UUID and writes one prefix:

```text
app-backups/YYYY/MM/DD/<backup-id>/
  audit.jsonl.gz
  database.dump
  manifest.json
```

`audit.jsonl.gz` is generated first and holds the complete append-only audit ledger
in primary-key order, produced by `manage.py export_audit_log` inside the web
container. `database.dump` is a `pg_dump --format=custom` export taken inside the
database container, and the run must pass `pg_restore --list` before it proceeds.
`manifest.json` records the release image identity, environment, creation time,
sizes, SHA-256 values, and the audit row count and max-ID boundary. It uploads
**last** and is the commit marker: a prefix without it is incomplete and must not
be restored.

Before the manifest is written, the script resolves exactly one running `web`,
`db`, `worker`, and `beat` container and requires `web`, `worker`, and `beat` to
share one image. That image ID is recorded in the manifest, so the backup is tied
to the release that was running when it was taken.

`infra/aws/backup_manifest.py` creates and verifies the manifest without AWS
access. Verification re-checks the exact manifest schema, the UTC timestamp, the
bucket and S3 prefix against the backup identity, each file's size, content type,
and SHA-256, and that the audit export matches its recorded boundary. It also
proves that a restored database contains at least the exported audit boundary. The
unit tests in [`apps/api/tests/test_backup_system.py`](../../apps/api/tests/test_backup_system.py)
exercise that module and the shell scripts.

All three uploads use `If-None-Match: *`, an S3 SHA-256 checksum, and AES256
server-side encryption. The job runs under a local `flock` lock, so a concurrent
run exits without creating a second backup. Temporary files live in a mode-700
work directory under the state directory and are removed on exit. The only
retained local artifact is `last-success.json`, which contains no secrets.

The job also checks the AWS CLI version before uploading. The Linux CLI offers the
hybrid post-quantum TLS key exchange that S3 accepts from version 2.34.54. An older
CLI still uploads, because a missed backup is worse than a classical handshake, but
the journal names the CLI as too old on every run.

```mermaid
sequenceDiagram
    participant Timer as prr-app-backup timer
    participant Script as run-app-backup.sh
    participant Web as web container
    participant DB as db container
    participant S3 as Backup bucket
    participant CW as CloudWatch
    Timer->>Script: start daily run
    Script->>Web: manage.py export_audit_log
    Script->>DB: pg_dump custom format, then pg_restore --list
    Script->>S3: upload audit and dump with no-overwrite
    Script->>S3: upload manifest last as commit marker
    Script->>CW: publish AppBackupSuccess 1
```

Caption: one successful run; the manifest upload is the step that makes the prefix restorable.

## Audit stream

A separate `prr-audit-ship@prod.timer` runs every 15 minutes (installed by each
release, see [Release ordering](#release-ordering)). It exports audit rows after a
stored cursor from the web container, gzips them, and uploads each batch as one
object under an `app-backups/audit-stream/` key that is named by its first and last
row ID. Uploads use the same no-overwrite, SHA-256, and AES256 conditions as the
daily backup. The job advances its local cursor only after the upload succeeds.
Rows are held back while a write transaction is open, and the job publishes the
lag as `AuditStreamLagSeconds`. A CDK alarm breaches when that lag exceeds one hour
or stops arriving. These batches do not carry a manifest, so the daily
manifest-committed backup remains the complete, verified ledger copy.

## Monitoring and failure response

Each completed run publishes `PSD401/PRR AppBackupSuccess=1` with the `prod`
environment dimension. A failed run publishes `0` when the AWS CLI is available.
The CDK alarm `psd401-prr-prod-app-backup-missing-or-failed` breaches when the
daily value is below 1 and also when daily data is missing. Its notifications go
to the stack's SNS alarm topic (see [Scope boundaries](#scope-boundaries)).

For an alarm:

1. Find the first failing command in `journalctl`. Later cleanup messages are not the cause.
2. Confirm the web and database containers are healthy and `/srv/prr` has free space.
3. Confirm the instance role can reach S3 and CloudWatch through IMDSv2.
4. Restart the service and require a new `manifest.json` URI. Never reuse or edit an incomplete prefix.
5. Run the restore drill if the failure involved PostgreSQL tooling, the manifest, checksums, or S3.

## Release ordering

In the production release script generated by
[`infra/cdk/lib/prr-hosting-stack.ts`](../../infra/cdk/lib/prr-hosting-stack.ts),
`run_application_backup` starts `prr-app-backup@prod.service` with a 600-second
timeout. If it does not complete, the script stops the unit, prints
`application_backup_unavailable`, and the release fails before any migration.
The same script installs the backup script, the disk-usage reporter, and the audit
stream units on every release.

- On a **warm** start (a running application exists), the backup runs before
  `release_manage migrate --noinput`.
- On a **cold** start, the script first brings up `db`, `redis`, and `clamav` and
  starts `web`, `worker`, and `beat` with Gmail and scheduled work disabled, then
  takes the backup, and only then runs the migration.

A migration-bearing release therefore always has a backup taken by the same release
before its migration. The CDK test suite asserts this ordering on both paths. The
rehearsal harness in [`infra/cdk/rehearsal/run.sh`](../../infra/cdk/rehearsal/run.sh)
checks it too: the backup is taken once, before the migrate step, and a failed
backup gate refuses to migrate.

The release script does not check restore-drill evidence. The stack contains no
check for pending migrations, no migration digest pin, and no drill-evidence
requirement before `release_manage migrate`. `docs/backups.md` describes a drill
that must be retained before migration-bearing or data-destructive deployments, so
that gate is documented but not enforced by the recurring release path. The
release mechanics are in [aws-deployment.md](aws-deployment.md).

## Restore verifier and the drill

The production host cannot read backups. A separately authorized operator selects a
prefix whose `manifest.json` exists and downloads the whole prefix only to a
protected recovery environment approved for requester and FERPA data. Developer
workstations use synthetic fixtures. The production application host must not hold
the backup or run the drill.

`infra/aws/verify-app-backup-restore.sh` (installed as `prr-verify-app-backup-restore`
by `infra/aws/install-app-backup.sh`) runs the restore check on one downloaded backup
directory. The operator points it at a copy of the helper from the same reviewed
release through the `PRR_BACKUP_HELPER` variable. The verifier:

1. Runs `backup_manifest.py verify` against `manifest.json`, which recomputes sizes and SHA-256 values.
2. Starts an ephemeral `postgres:16` container with `--network none`.
3. Restores `database.dump` with `pg_restore --exit-on-error --no-owner --no-acl` into a new database.
4. Fails if the restored `django_migrations` table is empty.
5. Compares the restored `audit_auditlog` count and maximum ID with the manifest's audit boundary through the helper's `verify-restored` subcommand, and fails if the restored database has fewer rows or a lower maximum ID than the export.

The container is removed on success or failure. The verifier never connects to an
application database. The test
`test_restore_drill_uses_an_ephemeral_networkless_postgres` in
[`apps/api/tests/test_backup_system.py`](../../apps/api/tests/test_backup_system.py)
asserts these mechanics, and the restore-evidence tests there assert that a restore
with too few rows or a lower maximum ID is rejected, and that boolean counts and
mismatched bucket or prefix identities are refused.

[`docs/backups.md`](../../docs/backups.md) gives the operational drill procedure. In
outline, the operator downloads the selected prefix into a protected temporary
directory, runs the verifier against it, records the manifest URI, release commit,
verifier output, and operator in the district operations log, and then removes the
downloaded artifacts under the recovery-host procedure. The drill must not run on the
live production application host. The runbook recommends a quarterly drill and one
after PostgreSQL major-version changes.

## Retention and deletion

The runtime role's only backup permission is `s3:PutObject` on the `app-backups/`
prefix, conditioned on `If-None-Match` and AES256 encryption. It has no delete,
list, or read permission on the backup bucket, and the stack defines no lifecycle
deletion rule for it.

The backup bucket is versioned and has Object Lock enabled with a default
compliance-mode retention of 30 days. In compliance mode, object versions cannot be
deleted or overwritten by anyone, including the root account, until that retention
expires. The bucket's removal policy is `RETAIN`, so deleting the stack does not
delete it. The 14-snapshot DLM setting is a recovery window for whole-host
snapshots, not authorization to dispose of application backups or public records.
Once the CIO records the governing retention schedule, encode it as a separate,
tested infrastructure change that preserves legal holds. Until then, backups
accumulate and must not be deleted.

## Host disk-usage reporter

The same installer also installs a second host timer. `prr-disk-usage@.timer` runs
`prr-report-disk-usage` (from
[`infra/aws/report-disk-usage.sh`](../../infra/aws/report-disk-usage.sh)) three
minutes after boot and every five minutes after that. The timer is frequent because
a disk fills between daily checks. The release transaction in
[`infra/cdk/lib/prr-hosting-stack.ts`](../../infra/cdk/lib/prr-hosting-stack.ts)
installs and enables the same units.

- The script reads the root mount (`PRR_DISK_MOUNT`, default `/`) with `df -P`, rejects
  an unreadable or impossible value, and publishes `RootDiskUsedPercent` to the
  `PSD401/PRR` namespace, dimensioned by environment. It is read-only and deletes nothing.
- CDK's `root-disk-filling` alarm breaches at 80% for two periods. Missing data also
  breaches, so a stopped reporter is visible rather than silently healthy.
- Deployments prune superseded images, which removes the cause that first filled the
  disk. The reporter covers other growth, such as database size, logs, or a conversion spike.
- Tests: `infra/cdk/test/prr-hosting-stack.test.ts` asserts the installed reporter command,
  the timer enablement, and the `RootDiskUsedPercent` metric. Run it with
  `cd infra/cdk && bun test test/prr-hosting-stack.test.ts` when you change the
  install commands or the alarm. The Python backup tests in `apps/api/tests/test_backup_system.py`
  do not cover the disk reporter.

## Tests and validation

- `apps/api/tests/test_backup_system.py` covers manifest creation and verification
  (including tampered artifacts, schema strictness, boolean counts, and identity
  checks), the restore-evidence boundary, the backup script's Docker routing and
  atomic-upload behavior, the post-quantum TLS version check, the networkless restore
  drill, the systemd unit hardening, the installer, and the CI ShellCheck coverage of
  the three backup scripts.
- The validation command for this area is
  `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_backup_system --settings=config.test_settings`.
- The CDK stack tests cover the release ordering, the write-only runtime policy, the
  Object Lock and DLM settings, the audit-stream alarm, and the backup and disk alarms;
  the rehearsal harness covers the backup-gate ordering.

## Scope boundaries

- The backup is not a records retention schedule (see [Retention and deletion](#retention-and-deletion)).
- The instance carries a `psd:backup` tag that a district-shared AWS Backup plan,
  defined outside this stack, uses to back up the host daily. That plan runs alongside
  DLM until the stack is deleted, at which point its retirement is governed by the
  decision recorded in ADR 0005.
- The alarms publish to the stack's SNS alarm topic, which emails the addresses in
  `alarmEmails` (`infra/cdk/lib/config.ts`). Changing who receives them is a CDK config
  change, and each new address must confirm its AWS subscription before it receives
  alarms. See [aws-deployment.md](aws-deployment.md).

## Related

- [deployment.md](deployment.md) — the production release command that triggers the backup step
- [aws-deployment.md](aws-deployment.md) — what a release verifies
- [object-storage-and-scanning.md](../architecture/object-storage-and-scanning.md) — the records and backup object stores
- [compliance.md](../domain/compliance.md) — the append-only audit trail that the backup exports
