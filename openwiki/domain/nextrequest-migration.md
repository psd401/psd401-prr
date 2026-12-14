---
type: Domain
title: NextRequest Migration and Legacy Import
description: How open and closed requests from the legacy NextRequest system are planned, reviewed by digest, committed as local evidence, activated for live triage, and assessed for cutover. Explains the fail-closed import gates and the legacy timeline, attachment, and response-gap annotations. Read before running or changing any legacy import command.
tags: [domain, migration, legacy, nextrequest, import, cutover]
openwiki:
  roles: [domain, operations]
  change_kinds: [migration, legacy-import, cutover]
  source_paths: [apps/records/nextrequest_migration.py, apps/records/nextrequest_files.py, apps/records/legacy_timeline.py, apps/records/management/commands/nextrequest_import.py, apps/records/management/commands/activate_nextrequest_import.py, apps/records/management/commands/check_nextrequest_cutover.py]
  symbols: [plan_nextrequest_import, commit_nextrequest_plan, activate_legacy_request, assess_nextrequest_cutover, build_plan, commit_plan, plan_entries, commit_entries, LegacyImportBatch, LegacyRequestImport, LegacyRequestActivation]
  test_paths: [apps/records/tests/test_nextrequest_migration.py, apps/records/tests/test_nextrequest_files.py, apps/records/tests/test_legacy_timeline.py, apps/records/tests/test_legacy_response_gap.py, apps/records/tests/test_migrated_case_status_audit.py, apps/records/tests/test_vault_scope_recovery.py, apps/records/tests/test_document_reconciliation.py, apps/records/tests/test_retire_closed_case_inbox_rows.py]
  invariants:
    - "Planning reads the export and mapping only; it never touches the database."
    - "Only an exact, issue-free plan whose digest a current Records Officer supplies can commit."
    - "Committing creates local legal and evidence rows only; it does not email a requester, notify a custodian, or start a hold."
    - "Live triage and preservation run only through an explicit per-request activation."
    - "A source ID can be imported once; a repeated identical plan returns the existing batch."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_nextrequest_migration apps.records.tests.test_nextrequest_files --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-07T08:18:29.136Z
sources:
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
  - id: openwiki-source-4d29c5ca79fc617dbe7537d2
    resource: repo://apps/records/management/commands/check_nextrequest_cutover.py
  - id: openwiki-source-3869138896b6b3064cb27b4b
    resource: repo://apps/records/management/commands/import_legacy_timeline.py
  - id: openwiki-source-dead7bc3774fd74c7392c436
    resource: repo://apps/records/management/commands/nextrequest_import_files.py
  - id: openwiki-source-cd7dab8633140ac49bf170b7
    resource: repo://apps/records/management/commands/nextrequest_import.py
  - id: openwiki-source-c882f66c860e096f999d0c36
    resource: repo://apps/records/management/commands/record_document_reconciliation.py
  - id: openwiki-source-6de9acb0c284820b4340dc08
    resource: repo://apps/records/management/commands/record_vault_scope.py
  - id: openwiki-source-7090e2de47c614e3bcfa8bb8
    resource: repo://apps/records/management/commands/retire_closed_case_inbox_rows.py
  - id: openwiki-source-5a564d20f9d824fefee7394e
    resource: repo://apps/records/nextrequest_files.py
  - id: openwiki-source-11bc3834fe7b3710a4407922
    resource: repo://apps/records/nextrequest_migration.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-35494b76eb8175edaa7c84ec
    resource: repo://docs/nextrequest-migration.md
generated: { by: "openwiki/0.9.0", at: "2026-12-07T08:18:29.136Z" }
---

# NextRequest Migration and Legacy Import

Before the active system, requests were handled in NextRequest. This page explains the
one-time path that moves those cases into the PSD401 PRR system. It is a legal-evidence
migration, so every step fails closed and every committed row is attributable to a named
Records Officer.

The migration is a sequence of separate gates. Each gate is a different command or
service call, and none of them implies the next one.

```mermaid
flowchart LR
    A["Mapped CSV export"] --> B["plan_nextrequest_import: pure, no DB writes"]
    B -->|issues block| X["Fix source or mapping"]
    B -->|ready plan with digest| C["commit_nextrequest_plan: Records Officer, exact digest"]
    C --> D["Imported cases as local evidence"]
    D --> E["activate_legacy_request: per open case, explicit"]
    E --> F["Footage holds and collection tasks"]
    D --> G["assess_nextrequest_cutover: fail-closed report"]
```

Caption: planning, committing, and live activation are three separate authorities.
Cutover assessment reads the committed batch and reports blockers without changing it.

## Planning

`plan_nextrequest_import(source, mapping)` in
[`apps/records/nextrequest_migration.py`](../../apps/records/nextrequest_migration.py) is
pure. It:

- requires strict UTF-8 CSV, bounded in bytes, rows, and field size, with no NUL bytes;
- checks that every mapped header exists and that headers are unique;
- normalizes each row, including timestamps read in the source time zone;
- rejects duplicate source IDs within the export;
- returns a `NextRequestPlan` with `source_sha256`, `mapping_sha256`, and a `plan_sha256`
  computed over the rows and issues.

A plan with issues is not ready. The management command `nextrequest_import` is a dry run
by default and exits nonzero while any row is blocked. Committing requires `--commit`
together with `--expected-plan-sha256` for the reviewed digest. `--operator` must name an
active staff user, and the commit then requires current Records Officer authority.

## Committing

`commit_nextrequest_plan` runs only when the supplied digest equals the plan digest,
using a constant-time comparison. It also refuses a plan that has blocked rows, and it
refuses source IDs already imported by another plan. A committed batch is recorded in
`LegacyImportBatch`. Each imported case is a `PublicRecordsRequest` with a `Requester`, a
`LegacyRequestImport` link back to its source ID, and the statutory due date computed by
[`deadlines`](compliance.md). Repeating the same plan returns the existing batch and
creates nothing new.

Each committed case also receives timeline `StatusEvent` rows: the import record, the
statutory due date, and either the historic initial-response event or a response-gap note.
A case with source attachments gets a note saying those files were not migrated. Restoring a
non-received workflow status goes through the canonical `transition()` service.

Commit creates local rows only. It does not queue correspondence, notify a custodian, or
start an external hold. Historical timeline notes and response annotations are separate,
explicit steps described below.

## Activation

Imported open cases stay dormant until `activate_legacy_request` runs for one import. It:

- requires a current Records Officer;
- refuses closed cases;
- runs the same footage triage and system routing used for new intake
  ([footage](footage.md), [collection and Vault](collection-and-vault.md));
- records one `LegacyRequestActivation` and an audit entry, and returns the existing
  activation on a repeat.

The `activate_nextrequest_import` command is the operator path for this step.

## Cutover assessment

`assess_nextrequest_cutover(plan)` is a read-only, fail-closed report. It blocks when:

- the plan is not ready, or the exact plan has not been committed;
- the committed row count or source IDs differ from the reviewed plan;
- an open imported case has no activation.

It warns, and does not block, when a case retains a source estimate that must be checked
against requester correspondence, or when a case left attachments in the source system.
The `check_nextrequest_cutover` command prints this report for a source and mapping pair.

## Companion imports

- **Attachments.** `nextrequest_files.py` plans and commits a staged manifest of files
  (`nextrequest_import_files`, dry-run unless `--commit`). It expands archives within depth
  limits, rejects path-traversal members, and hashes and scans each file before it is
  stored as a record or an intake attachment (`_sha256_file`, `_scan_or_fail`).
- **Timeline notes.** `legacy_timeline.py` is run through the `import_legacy_timeline`
  command with a harvested JSON file. It plans dated history notes for each imported case
  and is dry-run unless `--commit`. Entries are appended as `StatusEvent` rows only. The
  import never edits a request's description, never rewrites an existing `StatusEvent`, and
  never changes a request's status. Re-running the same harvest adds nothing, because
  duplicate notes are detected by exact text. When a later message contradicts a
  no-response note, a correction note is appended and the original stays in place. Notes
  that change what an officer must do (the response-gap, correction, and retained-attachment
  notes) are flagged so a bounded, recency-limited timeline view still shows them.
- **Response gaps.** The `annotate_legacy_response_gap` command adds an explicit statement
  for each migrated case with no recorded first response, for cases imported before the
  importer wrote that statement. The note never asserts that nobody replied. Running it
  again does not duplicate the note.
- **Initial-response attestation.** The `attest_external_initial_responses` command lets a
  Records Officer record a first response that went out through another channel and that
  the migration cannot reconstruct. It accepts a CSV, the NextRequest closure archive, or a
  blanket `--remaining-migrated` statement. The statement is append-only and is recorded
  through `record_external_initial_response()`. That service sends nothing, changes no
  status, and starts no response clock. It refuses a case that already has a first response
  on record. The command is dry-run unless `--commit` ([requests](requests.md)).
- **Vault search scope.** The `record_vault_scope` command writes the Google Vault searches that
  produced the source system's exports onto each migrated case timeline. Those searches
  survive only as export-bundle names, so the note records the named searches and the
  custodian mailboxes they covered. It says the scope is partial. Search terms and date
  bounds are not recoverable and are not invented. The command is dry-run unless `--commit`.
- **Document reconciliation.** The `record_document_reconciliation` command writes a per-case count of
  what the source system held against what migrated. It separates loose uploads from
  export containers that were deliberately left out, so a district can state the number
  of files it chose not to move. It is dry-run unless `--commit`.
- **Inbox cleanup.** The `retire_closed_case_inbox_rows` command is a one-time repair. It retires the
  requester-email Inbox rows (`INBOUND_REPLY` and `EMAIL_INTAKE` work items) still waiting
  on cases that closed before closure started retiring them. It applies the disposition
  `handle_case_inbox_items` would have applied, attributed to the `--actor` Records
  Officer. It is dry-run unless `--commit`. See [work queue](work-queue.md).
- **Status audit.** The `audit_migrated_case_status` command only reads. It lists migrated cases in a
  terminal status, and terminal cases with no first response on record, for a person to
  review. It changes no status and writes no `StatusEvent`. Corrections go through
  `services.transition()` as reasoned, per-case decisions ([requests](requests.md)).

## Invariants and change guidance

- Keep planning pure. Any new check belongs in `_normalize_row` or `plan_nextrequest_import`
  so it appears in the digest and blocks the commit.
- Do not add a side effect to `commit_nextrequest_plan` that contacts a requester or an
  external system. Activation is the only path to live triage.
- A new import field must be part of the normalized row and the plan digest, or a reviewed
  digest can cover data the officer never saw.
- Migrated cases are subject to the same status and audit rules as new cases. See
  [requests](requests.md) for transitions and [compliance](compliance.md) for the statutory
  boundary.

Focused tests: `apps/records/tests/test_nextrequest_migration.py` (planning, digest,
commit, activation, cutover), `apps/records/tests/test_nextrequest_files.py` (attachments),
`apps/records/tests/test_legacy_timeline.py` (timeline notes), and
`apps/records/tests/test_legacy_response_gap.py` and `test_migrated_case_status_audit.py`
(response annotations and status audit), `test_vault_scope_recovery.py` (recovered Vault
scope), `test_document_reconciliation.py` (document counts), and
`test_retire_closed_case_inbox_rows.py` (Inbox repair).

Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_nextrequest_migration apps.records.tests.test_nextrequest_files --settings=config.test_settings`.

## Related concepts

- [Requests](requests.md): the status model that imported cases enter.
- [Compliance](compliance.md): the deadline math used to compute a statutory due date at import.
- [Record review and handling](record-review-and-handling.md): what happens to attachments after they are quarantined.
- [Background jobs](../architecture/background-jobs.md): the watchdogs that act on imported open cases after activation.
- [Operator management commands](../operations/operator-commands.md): the dry-run, commit, and activation commands that drive each step on this page.
