---
type: Operations
title: Operator Management Commands
description: The Django management commands operators run by hand - settings-store and registry seeding, audited sign-in recovery, readiness and status gates, NextRequest import and cutover, file and timeline migration, backfills and repairs, activation, and read-only verifications - with the guard each enforces and which ones are dry-run by default or refuse to run without an explicit confirmation.
tags: [operations, management-commands, migration, readiness, seeding, runbook]
openwiki:
  roles: [operations, delivery]
  change_kinds: [management-command, migration, readiness-gate, seed]
  source_paths: [apps/records/management/commands/, apps/configuration/management/commands/, apps/correspondence/management/commands/, apps/audit/management/commands/, apps/integrations/gmail/management/commands/, apps/correspondence/operations.py, apps/records/nextrequest_migration.py, apps/records/nextrequest_files.py, apps/records/legacy_timeline.py, docker/entrypoint.sh, AGENTS.md]
  symbols: [gmail_inbound_status_snapshot, readiness_snapshot, plan_nextrequest_import, assess_nextrequest_cutover, commit_nextrequest_plan, activate_legacy_request, commit_entries, commit_corrections, build_plan, commit_plan, seed_systems, seed_exemptions, import_environment_settings, verify_settings_secrets]
  test_paths: [apps/correspondence/tests/test_operations.py, apps/records/tests/test_systems.py, apps/records/tests/test_nextrequest_migration.py, apps/records/tests/test_legacy_timeline.py, apps/records/tests/test_nextrequest_files.py, apps/correspondence/tests/test_casework_fixture_command.py, apps/configuration/tests/test_settings_store.py, apps/configuration/tests/test_verify_settings_secrets.py, apps/records/tests/test_external_initial_response.py, apps/records/tests/test_migrated_case_status_audit.py]
  invariants:
    - Import, migration, and backfill commands are dry runs unless `--commit` is passed; a file migration commit also requires the plan digest from the reviewed dry run, and a NextRequest import commit requires the exact plan digest the service re-checks.
    - Activation of imported open requests refuses to run without `--confirm-live-triage`.
    - Readiness and status commands print fixed codes and exit nonzero when the dependency is not ready, so a shell gate can branch on the exit code.
    - Legacy timeline import records history only and never changes a request's status.
    - The casework fixture seeder and performance measurement refuse to run unless `PRR_TEST_FIXTURE_SEED_ENABLED` is set.
    - Settings-store import writes only keys with no stored row and refuses the whole run when a deployed non-secret value for such a key is invalid.
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.correspondence.tests.test_operations apps.records.tests.test_systems --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8f8411897d961f5846a8330f
    resource: repo://apps/audit/management/commands/export_audit_log.py
  - id: openwiki-source-b8281912f974a5b10096a56c
    resource: repo://apps/configuration/management/commands/import_environment_settings.py
  - id: openwiki-source-509b78a99c04892a0b53fdee
    resource: repo://apps/configuration/management/commands/recover_sign_in_setting.py
  - id: openwiki-source-5998baeb9c6d10c495be9d0d
    resource: repo://apps/configuration/management/commands/verify_settings_secrets.py
  - id: openwiki-source-81ec69d3e1e6ed250a3faddf
    resource: repo://apps/configuration/runtime.py
  - id: openwiki-source-61576f862b5b74c070832d02
    resource: repo://apps/configuration/services.py
  - id: openwiki-source-942f073a202e34a40c2c7d06
    resource: repo://apps/configuration/tests/test_settings_store.py
  - id: openwiki-source-e1a3b756a6b86933346e1051
    resource: repo://apps/correspondence/management/commands/catch_up_inbound_mailbox.py
  - id: openwiki-source-dc6b224d6a9f50fb3eccb12d
    resource: repo://apps/correspondence/management/commands/check_correspondence_readiness.py
  - id: openwiki-source-1edce3bb1a62243bc4287239
    resource: repo://apps/correspondence/management/commands/check_message_templates.py
  - id: openwiki-source-c1979d103589c07c717df034
    resource: repo://apps/correspondence/management/commands/gmail_inbound_status.py
  - id: openwiki-source-e85e35240231911d673e5f53
    resource: repo://apps/correspondence/management/commands/measure_casework_performance.py
  - id: openwiki-source-9f2545cbcd0cc979026f64f3
    resource: repo://apps/correspondence/management/commands/reparse_quarantined_inbound.py
  - id: openwiki-source-168603299ec427a861c8e467
    resource: repo://apps/correspondence/management/commands/seed_casework_test_fixture.py
  - id: openwiki-source-7f31d8e2348ec25300b1888c
    resource: repo://apps/integrations/gmail/management/commands/verify_gmail.py
  - id: openwiki-source-9477d44d94aa5a77d785e98e
    resource: repo://apps/records/legacy_timeline.py
  - id: openwiki-source-815320cbeef0d86bf7b515ef
    resource: repo://apps/records/management/commands/activate_nextrequest_import.py
  - id: openwiki-source-943b89b74d7c90ebe2b993d4
    resource: repo://apps/records/management/commands/annotate_legacy_response_gap.py
  - id: openwiki-source-362c3a7eecf0dd355683a919
    resource: repo://apps/records/management/commands/attest_external_initial_responses.py
  - id: openwiki-source-5246164a8ddf086df0ebd9d3
    resource: repo://apps/records/management/commands/audit_migrated_case_status.py
  - id: openwiki-source-0ca207fa664917130ef17e1d
    resource: repo://apps/records/management/commands/backfill_case_titles.py
  - id: openwiki-source-c40614c7207f0a91ddf7364e
    resource: repo://apps/records/management/commands/backfill_record_email_metadata.py
  - id: openwiki-source-2c65c4dd680f66c05b8f60e2
    resource: repo://apps/records/management/commands/backfill_vault_custodians.py
  - id: openwiki-source-4d29c5ca79fc617dbe7537d2
    resource: repo://apps/records/management/commands/check_nextrequest_cutover.py
  - id: openwiki-source-57258422ea5b01aa9bd7db22
    resource: repo://apps/records/management/commands/fold_duplicate_record_copies.py
  - id: openwiki-source-3869138896b6b3064cb27b4b
    resource: repo://apps/records/management/commands/import_legacy_timeline.py
  - id: openwiki-source-dead7bc3774fd74c7392c436
    resource: repo://apps/records/management/commands/nextrequest_import_files.py
  - id: openwiki-source-cd7dab8633140ac49bf170b7
    resource: repo://apps/records/management/commands/nextrequest_import.py
  - id: openwiki-source-ab81fa5784f18c3bc6afc20a
    resource: repo://apps/records/management/commands/provision_mcp_readonly.py
  - id: openwiki-source-c882f66c860e096f999d0c36
    resource: repo://apps/records/management/commands/record_document_reconciliation.py
  - id: openwiki-source-6de9acb0c284820b4340dc08
    resource: repo://apps/records/management/commands/record_vault_scope.py
  - id: openwiki-source-793c3024c8dbdb4fc6fb19e7
    resource: repo://apps/records/management/commands/recover_stale_intake.py
  - id: openwiki-source-7090e2de47c614e3bcfa8bb8
    resource: repo://apps/records/management/commands/retire_closed_case_inbox_rows.py
  - id: openwiki-source-1592036436cd501798d4cd92
    resource: repo://apps/records/management/commands/seed_exemptions.py
  - id: openwiki-source-c2d34ba9b3539cc104171bf0
    resource: repo://apps/records/management/commands/seed_systems.py
  - id: openwiki-source-c853b6b2155630a4704fe218
    resource: repo://apps/records/management/commands/verify_advisory_ai.py
  - id: openwiki-source-50847984d74a9dff215bb959
    resource: repo://apps/records/management/commands/verify_alta.py
  - id: openwiki-source-11bc3834fe7b3710a4407922
    resource: repo://apps/records/nextrequest_migration.py
  - id: openwiki-source-4a32d55d851a78c30f32bffc
    resource: repo://apps/records/service_identities.py
  - id: openwiki-source-438b62806f7beb89db780304
    resource: repo://apps/records/tests/test_systems.py
  - id: openwiki-source-b86fec2b4b0cdbd8ca3d5157
    resource: repo://config/e2e_settings.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
  - id: openwiki-source-ee35d60fd303c45ef9d1e8ca
    resource: repo://deploy/release.sh
  - id: openwiki-source-b39c2a237ec6484b934d931f
    resource: repo://docker/entrypoint.sh
  - id: openwiki-source-80aca1933e9cd486078dd670
    resource: repo://infra/terraform/prod/ssm.tf
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Operator management commands

Operators run these Django management commands by hand, from a host or container with
the production settings, during migration, cutover, backfill, and readiness work. Most of
them touch live records, so each command's `--help` and module docstring are the first
reference. This page groups them by job and states the guard each one enforces. The
migration procedure they belong to is in [NextRequest migration](../domain/nextrequest-migration.md).

Every command lives under a `management/commands/` package in an app, and `manage.py`
loads `config.settings` by default. Developer-facing commands such as
`makemigrations` are run with `--settings=config.test_settings`, as [AGENTS.md](../../AGENTS.md)
documents.

## Commands the deployment runs

Two groups run without an operator at deploy time. The container entrypoint
([`docker/entrypoint.sh`](../../docker/entrypoint.sh)) runs them in local and Compose flows:

- With `RUN_MIGRATIONS=true`, it runs `migrate`, then `import_environment_settings`.
- With `AUTO_SEED=true`, it runs `seed_exemptions`, then `seed_systems`.

Production does not use that entrypoint path. The production release runs
[`deploy/release.sh`](../../deploy/release.sh), which the SSM release document in
`infra/terraform/prod` executes from the uploaded commit. That script runs `migrate`, then
`import_environment_settings` in the `worker` service, then `verify_settings_secrets`, all
before the `web` container is recreated; see [deployment](deployment.md) and
[AWS deployment](aws-deployment.md). The settings-store commands are described below.

## Seeding the taxonomy and registry

| Command | What it writes | Re-run behavior | Source | Tests |
|---|---|---|---|---|
| `seed_exemptions` | Upserts the exemption citation taxonomy by `citation`: short name and `active=True` for each starter RCW, FERPA, and HIPAA entry. It does not set `requires_second_review`. | Each run overwrites `short_name` and `active` on the seeded citations; the second-review flag on an existing citation is left as it is. It prints a reminder that district counsel must review the set before production use. | `apps/records/management/commands/seed_exemptions.py` | `apps/api/tests/test_mcp_evals.py` and `test_mcp_client.py` call it; no dedicated module |
| `seed_systems` | Creates the record-system registry (`RecordSystem`) by `slug`, with custodian titles, retention notes, urgent-hold flags, triage keywords, and search checklists. | Creates missing systems. For an existing slug it refreshes only `triage_keywords` and `search_checklist` from the seed. District-entered custodian and retention fields are kept. | `apps/records/management/commands/seed_systems.py` | `apps/records/tests/test_systems.py` |

The seed encodes open district work: its output lists the to-dos that remain after a run
(assign custodian emails, verify retention windows with bus video first, and formalize
checklists into SOPs). The registry's
routing behavior is described in [collection and Vault](../domain/collection-and-vault.md#the-system-registry-and-triage).
Because a re-run refreshes the keyword and checklist fields, an edit an officer made to those
two fields on a seeded system is overwritten.

## Settings store

These run against the in-app settings store in `apps/configuration/`. District-tunable
values are read through `runtime.get()`, not `settings.PRR_*`; see
[configuration](../architecture/configuration.md).

| Command | Behavior | Source | Tests |
|---|---|---|---|
| `import_environment_settings` | One-time import of each deployed application-managed value into the store. Only keys with no stored row are written, so a later deploy never reverts a district decision, and a second run imports nothing. Only those keys are checked: each deployed non-secret value for a key with no stored row is coerced strictly, and if the registry refuses any of them the command raises before writing anything and names every refused key. Stored keys are never judged. Secrets are not range-checked; each one with no stored row is stored encrypted, and a blank deployed secret imports nothing. It logs a warning when an imported `True` switch would be refused by the Settings page, and logs an error (without failing) when the imported configuration would leave nobody able to sign in. | `apps/configuration/management/commands/import_environment_settings.py` | `apps/configuration/tests/test_settings_store.py` |
| `recover_sign_in_setting KEY --operator USER --reason TEXT` (with `--value`, or `--secret-from-stdin` for a secret) | Changes one sign-in setting from the host when nobody can sign in. See the recovery section below. | `apps/configuration/management/commands/recover_sign_in_setting.py` | `apps/api/tests/test_no_password_sign_in_outside_local.py` |
| `verify_settings_secrets` | Deploy gate. Exits nonzero unless every stored secret decrypts under the running key. It prints counts and key names only, never values. A row with empty ciphertext is skipped, and a row whose key the registry no longer has is named as retired rather than failing the deploy. | `apps/configuration/management/commands/verify_settings_secrets.py` | `apps/configuration/tests/test_verify_settings_secrets.py` |

### Sign-in recovery

`recover_sign_in_setting` is the audited recovery step for the case where Google sign-in
is broken and no staff member can reach the Settings page. An operator holding the AWS
break-glass role opens a shell on the host, records the break-glass under the incident
process, and runs the command. It changes exactly one sign-in setting. The change goes
through the same services path as the Settings page, so it writes the same history and
audit rows and applies the same authority and lockout checks. Requests for keys outside
the sign-in set are refused. The command requires `--operator`, a username for an active
staff account that is accountable for the change, and `--reason`. A secret is read from
stdin so it does not appear in the shell history or the process list. The AWS session log,
not the typed `--operator` name, is the identity of record. Treat this command as a
recorded repair of the sign-in configuration only; it is not a way to sign in.

## Readiness and status gates

These commands read state and never write to it. They print fixed codes, not hostnames,
bucket names, or requester data, and they exit nonzero when the dependency is unsafe.

| Command | Behavior | Source | Tests |
|---|---|---|---|
| `check_correspondence_readiness [--json]` | Runs the readiness checks from `readiness_snapshot()` (outbound transport, object storage, malware scanner, task broker, and Gmail transport) and exits nonzero unless the snapshot is `ready`. The officer-only API endpoint returns the same result ([correspondence](../domain/correspondence.md#operations-and-readiness)). | `apps/correspondence/management/commands/check_correspondence_readiness.py` | `apps/correspondence/tests/test_operations.py` |
| `gmail_inbound_status [--json]` | Reports the inbound poller's status and freshness from `gmail_inbound_status_snapshot()`. Exits nonzero when it is not healthy. The poll metrics it reflects are described in [background jobs](../architecture/background-jobs.md#gmail-poll-telemetry). | `apps/correspondence/management/commands/gmail_inbound_status.py` | `apps/correspondence/tests/test_operations.py` (the `gmail_inbound_status` JSON tests) |
| `check_nextrequest_cutover SOURCE_CSV MAPPING_JSON` | Plans the import in memory, then assesses it against the committed batch. Prints JSON with `ready`, `plan_sha256`, source and imported row counts, activated open rows, `blockers`, and `warnings`. Exits nonzero when blocked. It blocks when the plan has never been committed, when the committed row count or source IDs differ from the reviewed plan, or when an open imported request is not activated. | `apps/records/management/commands/check_nextrequest_cutover.py` | `apps/records/tests/test_nextrequest_migration.py` (cutover assessment) |

`check_nextrequest_cutover` is the gate the NextRequest runbook ([`docs/nextrequest-migration.md`](../../docs/nextrequest-migration.md)) uses before activation. Neither `deploy/release.sh` nor `docker/entrypoint.sh` invokes it; the release runs only `import_environment_settings` and `verify_settings_secrets` from the management commands, so the release path does not enforce the cutover gate.

## NextRequest import and migration

| Command | Default | Commit path | Source | Tests |
|---|---|---|---|---|
| `nextrequest_import SOURCE_CSV MAPPING_JSON --operator USER` | Dry run. Prints JSON with the plan digest and blocked issues, and exits nonzero when the plan is not ready. | `--commit` with `--expected-plan-sha256` from the reviewed run. `commit_nextrequest_plan` requires a current Records Officer, re-checks the digest with a constant-time compare, and refuses a plan with blocked rows. | `apps/records/management/commands/nextrequest_import.py` | `apps/records/tests/test_nextrequest_migration.py` |
| `nextrequest_import_files MANIFEST FILES_ROOT --operator USER` | Dry run (`build_plan`). Rows the manifest cannot classify block the run unless `--ambiguous-classification` resolves them. | `--commit` requires `--expected-plan-sha256` to equal the plan digest exactly (`commit_plan`), so the reviewed bytes are the stored bytes. Infected files are rejected and their evidence kept. | `apps/records/management/commands/nextrequest_import_files.py` | `apps/records/tests/test_nextrequest_files.py` |
| `import_legacy_timeline TIMELINE_JSON --operator USER` | Dry run. Prints case, entry, and kind counts and any blockers. | `--commit` (`commit_entries`), then `commit_corrections`, which supersedes earlier no-response notes the imported timeline disproves. | `apps/records/management/commands/import_legacy_timeline.py` | `apps/records/tests/test_legacy_timeline.py` |

The timeline importer is explicit about its limit: it "records history only." Whether a
migrated acknowledgment satisfies RCW 42.56.520 is a records officer's decision made
through the lifecycle service, not by the import. The post-import evidence commands are
listed in [NextRequest migration](../domain/nextrequest-migration.md#companion-imports).

## Activation

`activate_nextrequest_import BATCH_ID --operator USER [--source-id ID] --confirm-live-triage`
runs preservation and system routing for imported requests that are still open. It
excludes closed statuses and refuses with "No activation performed" unless
`--confirm-live-triage` is passed. The flag is a statement that the live hold and
notification integrations were verified first. Each request goes through
`activate_legacy_request()`, which requires a current Records Officer, returns the existing
activation if one exists, runs footage preservation and `route_to_systems`, and writes an
audit entry. Routing is the same registry-driven path described in
[collection and Vault](../domain/collection-and-vault.md#the-system-registry-and-triage).

## Backfills and repairs

Each of these writes to live cases. The first group is dry run by default and needs `--commit`
to write. Each names the officer or reviewer whose decision the run records.

| Command | Default and commit | What it does | Source |
|---|---|---|---|
| `record_vault_scope` | Dry run; `--commit` | Writes the Vault search scope recovered from export bundle names onto migrated cases. It records only the named searches and custodians, and the note says the scope is partial because terms and dates are not recoverable. | `apps/records/management/commands/record_vault_scope.py` |
| `record_document_reconciliation` | Dry run; `--commit` | Writes a per-case, document-by-document account of what came across from the retired system and what was deliberately left behind, including the count of export containers not migrated. | `apps/records/management/commands/record_document_reconciliation.py` |
| `annotate_legacy_response_gap` | Dry run; `--commit` | Appends a timeline note on imported cases whose source system logged no first response. It appends a `StatusEvent` and does not rewrite history. | `apps/records/management/commands/annotate_legacy_response_gap.py` |
| `retire_closed_case_inbox_rows` | Dry run; `--commit` | Retires requester-email Inbox rows still waiting on cases that were closed before closure retired them, through `handle_case_inbox_items`, with the reason `request_closed_backfill:<status>`. | `apps/records/management/commands/retire_closed_case_inbox_rows.py` |
| `attest_external_initial_responses` | Dry run; `--commit` | Records first-response attestations for cases answered outside this system. `--attested-by` must name a Records Officer. Each attestation goes through `record_external_initial_response()`, so it gets the same timeline note and audit entry as the Overview button. Sources are a CSV, the NextRequest closure archive, or `--remaining-migrated` as a blanket statement to use last. | `apps/records/management/commands/attest_external_initial_responses.py` |
| `backfill_vault_custodians` | Dry run; `--commit` | Attaches staff-account custodians from a retained Vault export metadata CSV to records ingested before that CSV was read. Accounts outside `PRR_CUSTODIAN_ACCOUNT_DOMAINS` are counted and never written. It changes no review state and releases, denies, and communicates nothing. | `apps/records/management/commands/backfill_vault_custodians.py` |
| `backfill_record_email_metadata` | Dry run; `--commit` | Fills email metadata (From, To, Cc, Date, Message-ID, and related headers) from retained raw Vault messages. Records whose raw message is missing or fails its digest are skipped. It reviews and communicates nothing. | `apps/records/management/commands/backfill_record_email_metadata.py` |
| `fold_duplicate_record_copies` | Dry run; `--commit` | Folds pre-deduplication per-mailbox copies of one message into the surviving record, one copy at a time, through `review_record` with `DUPLICATE`. Copies with a human review decision are skipped. Each fold re-reads the copy and survivor under a row lock. | `apps/records/management/commands/fold_duplicate_record_copies.py` |
| `backfill_case_titles` | Dry run; `--commit` | Queues advisory case-title proposals for cases that predate the feature, in bounded batches. It sends nothing, changes no status or deadline, and never touches the request description. Open cases only unless `--all`. | `apps/records/management/commands/backfill_case_titles.py` |
| `recover_stale_intake RECEIPT_ID --operator USER --reason TEXT --confirm` | Requires `--confirm` (and `--confirm-unlinked` for an unlinked receipt). | Marks one operator-verified stale intake receipt failed, with an incident-specific reason. It does not create or retry a legal request. | `apps/records/management/commands/recover_stale_intake.py` |
| `catch_up_inbound_mailbox` | Dry run; `--commit` | Lists unprocessed Gmail messages since `--after` with the likely outcome. `--commit` receives only the `--message-id` values named, and `--triage-only` puts them in the Inbox without opening a case. | `apps/correspondence/management/commands/catch_up_inbound_mailbox.py` |
| `reparse_quarantined_inbound` | Dry run; `--commit` | Re-parses whole-message quarantines named with `--receipt`, or every one with `--all`, with the current parser. | `apps/correspondence/management/commands/reparse_quarantined_inbound.py` |

A case opened from an old message keeps the message's real arrival time, so its statutory
deadline may already have passed when the case is created. The two inbound commands say so
in their docstrings.

The `fold_duplicate_record_copies` and `backfill_vault_custodians` docstrings are explicit
that they are human operations, and that no background task may invoke them; the
compliance tests include guards for that.

## Read-only checks and audits

| Command | Behavior | Source |
|---|---|---|
| `audit_migrated_case_status [--json]` | Lists migrated cases in a terminal status, or with no first response on record. It changes no status and writes no `StatusEvent`. | `apps/records/management/commands/audit_migrated_case_status.py` |
| `check_message_templates` | Validates each activated `AutomaticMessageTemplate` against the current `TemplateSpec`. Run it after any change to a template spec, and against production after a deploy that touches one. | `apps/correspondence/management/commands/check_message_templates.py` |
| `export_audit_log [--after-id ID] [--settle-seconds N]` | Streams the append-only `AuditLog` as canonical JSON Lines, as independently readable evidence beside database backups. `--after-id` resumes after a row id for the off-host stream. `--settle-seconds` stops at the first row newer than the settle window, and on PostgreSQL also before the oldest open write transaction, so a row still in flight is not skipped; it reports the held-back lag on stderr. | `apps/audit/management/commands/export_audit_log.py` |
| `verify_gmail` | Verifies Gmail credentials, delegation, scopes, and mailbox profile. It sends no mail. | `apps/integrations/gmail/management/commands/verify_gmail.py` |
| `verify_alta` | Signs in to Avigilon Alta and counts devices, recording heads, and device groups. With `--smoke-bookmark <device guid>` it also creates one 10-minute bookmark, reads it back, and deletes it. Output is ids, counts, and times only. | `apps/records/management/commands/verify_alta.py` |
| `verify_advisory_ai [--model]` | Verifies Bedrock advisory inference with synthetic data only, without reading or writing a request. | `apps/records/management/commands/verify_advisory_ai.py` |
| `provision_mcp_readonly USERNAME [--rotate]` | Provisions a noninteractive, read-only token for the MCP server through the shared integration-identity service. The token is printed once. Without `--rotate` it refuses an account that already has a token. `--rotate` deletes the current token and prints a replacement. The service refuses to repurpose an existing account that has interactive access, extra permissions, or a usable password. | `apps/records/management/commands/provision_mcp_readonly.py` |
| `build_eval_set --kind KIND --actor EMAIL` | Snapshots labelled examples from production decisions into an `EvaluationSet`, as references and labels, never text. It sends nothing. | `apps/records/management/commands/build_eval_set.py` |
| `evaluate_models` | Sends every example in an evaluation set to every listed model through the advisory provider path and stores an `EvaluationRun`, with per-model prices supplied by `--price`. | `apps/records/management/commands/evaluate_models.py` |

## Test fixtures and performance

- `seed_casework_test_fixture` writes deterministic synthetic casework (a 2,000-message case
  and a small awaiting-response case) for local and CI browser tests. It refuses to run
  unless `PRR_TEST_FIXTURE_SEED_ENABLED` is true. It defaults to `False` in `config/settings.py`
  and is set to `True` in the E2E and casework-performance settings modules. The browser lanes that use it are in
  [testing and quality gates](testing.md#lanes).
- `measure_casework_performance` also requires `PRR_TEST_FIXTURE_SEED_ENABLED`, and it requires
  PostgreSQL. It measures the summary and search endpoints against that fixture.

## Change guidance

- A new command that writes live data should follow the dry-run-then-commit shape above, and
  its commit path should be pinned to a digest or an explicit confirmation flag when the input
  can change between review and commit. Add it to the relevant test module.

```mermaid
flowchart LR
  A[Dry run: plan and print counts] --> B{Blocked?}
  B -- yes --> C[Correct the input and re-run]
  B -- no --> D[Review the printed digest or counts]
  D --> E[Commit with --commit and the pinned digest or confirmation flag]
```

- Keep output fixed-shape. Readiness and status commands must not print hostnames, bucket
  names, exception text, or requester data.
- Before running any command in this page against live data, read the command's module
  docstring. Do not infer its behavior from the names of the flags alone.

Focused check for changes to the readiness, status, or registry commands:

```bash
PYTHON_DOTENV_DISABLED=1 python manage.py test apps.correspondence.tests.test_operations apps.records.tests.test_systems --settings=config.test_settings
```
