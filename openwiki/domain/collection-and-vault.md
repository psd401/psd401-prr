---
type: Domain
title: Collection and Vault
description: How PRR records are collected through the RecordSystem registry, collection suggestions and urgent collection tasks, and Google Vault - the reviewed count, the human-gated collection and export, the count-only export for Drive and Chat, the two unattended Vault actions, and the resumable ingest of exports into RecordItems. Use it to find the gates, per-source states, and tests for each step.
tags: [domain, collection, vault, record-systems, ingest, google-vault, drive, chat, scoping]
openwiki:
  roles: [domain, integration, workflow]
  change_kinds: [vault, collection, record-system, ingest, scoping]
  source_paths: [apps/records/vault_counts.py, apps/records/vault_collections.py, apps/records/vault_ingest.py, apps/records/vault_metadata.py, apps/records/scoping.py, apps/records/tasks.py, apps/records/triage.py, apps/records/collection_suggestions.py, apps/records/models.py, apps/integrations/vault/client.py, apps/api/vault_counts.py, apps/api/resources/record_systems.py, apps/api/resources/collection_tasks.py]
  symbols: [VaultCountRun, CollectionTask, CollectionSuggestion, suggest_from_keywords, VaultIngestRun, VaultMessageArtifact, ScopingSession, ScopeIteration, request_vault_count, queue_vault_collection, start_vault_collection, ingest_completed_export, route_to_systems, poll_vault_exports, ingest_vault_export, start_scoping, continue_scoping, rerun_scoping, rescope, queue_automatic_vault_collection, run_sources, source_count_summary, collectable_sources, SOURCE_KINDS, source_query, ensure_count_export]
  test_paths: [apps/records/tests/test_systems.py, apps/records/tests/test_vault_counts.py, apps/records/tests/test_vault_collections.py, apps/records/tests/test_vault_ingest.py, apps/records/tests/test_vault_tasks.py, apps/records/tests/test_vault_scope_recovery.py, apps/records/tests/test_vault_custodian_metadata.py, apps/records/tests/test_vault_source_counts.py, apps/records/tests/test_vault_source_collections.py, apps/records/tests/test_vault_source_ingest.py, apps/records/tests/test_vault_client_sources.py, apps/records/tests/test_scoping.py, apps/records/tests/test_approve_and_collect.py, apps/api/tests/test_vault_counts.py, apps/api/tests/test_collection_tasks.py]
  invariants:
    - "A Vault count estimates a search universe; it never creates a hold, export, collection task, status change, or requester message."
    - "A Vault collection starts only from a completed count, with no blocking collection deposit gate, the same reviewed scope hash, at least one collectable source, and a current Records Officer."
    - "A Vault collection creates one CollectionTask per collectable source; a source that counted exactly zero is not exported, and a source whose count is unavailable or still running is exported."
    - "Every Vault message or Drive file becomes a RecordItem only after its raw bytes are retained and scanned; a RecordItem is never a responsiveness decision."
    - "Exactly two Vault actions can run unattended: the automatic intent count under iterative scoping, which only counts, and, only when PRR_TRUST_SCOPE_MODE is auto, the collection of a finished automatic session's final count recorded trigger=automatic."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_vault_counts apps.records.tests.test_vault_collections apps.records.tests.test_vault_source_counts apps.records.tests.test_vault_source_collections --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T08:16:58.523Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-854f1666d5e9b8c2146798f0
    resource: repo://apps/api/resources/record_systems.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-a9b519e6225fa6a8b75ec5fb
    resource: repo://apps/integrations/vault/client.py
  - id: openwiki-source-a076f7a2a2aa9cd04138bd1d
    resource: repo://apps/records/advisory_ai.py
  - id: openwiki-source-f112a0d535762cbac358ba14
    resource: repo://apps/records/collection_suggestions.py
  - id: openwiki-source-f7c2801d8d72abf235735dc9
    resource: repo://apps/records/collection_supersession.py
  - id: openwiki-source-c2d34ba9b3539cc104171bf0
    resource: repo://apps/records/management/commands/seed_systems.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-991c3302a730642b75f8f610
    resource: repo://apps/records/notifications.py
  - id: openwiki-source-68353ffeab71f6d15faf0577
    resource: repo://apps/records/scoping.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-2ec205c58941db7b43afb1f9
    resource: repo://apps/records/triage.py
  - id: openwiki-source-2d648343e8c3d4b1037aed3b
    resource: repo://apps/records/vault_collections.py
  - id: openwiki-source-4801112b78d2b1b84bbc5e38
    resource: repo://apps/records/vault_counts.py
  - id: openwiki-source-7fe962edc3ab90fa500251fc
    resource: repo://apps/records/vault_ingest.py
  - id: openwiki-source-0765842614566d11a45aa42f
    resource: repo://apps/records/vault_metadata.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---

# Collection and Vault

Collection is how a PRR case gathers candidate records from the district's
systems. It has three parts: a registry of systems, a per-system **collection
task**, and a Google Vault path that counts, collects, and ingests Gmail, Drive,
and Chat exports. Every step is human-initiated except two unattended Vault
actions, described under [iterative scoping](#iterative-scoping-from-intake-intent).
Records found here go to review, and review decides responsiveness.

## The system registry and triage

`RecordSystem` is the district's registry. Each system has a custodian title,
retention profile, triage keywords, and an adequate-search checklist. It is
seeded by `manage.py seed_systems`, and a re-seed keeps district-entered
custodian and retention edits. Staff CRUD is in
[`apps/api/resources/record_systems.py`](../../apps/api/resources/record_systems.py).
Its `destroy` action refuses every delete with HTTP 405 and tells staff to set
`active=false`, because registry rows are referenced by collection tasks.

Each system's `search_checklist` is the adequate-search procedure for that source. An urgent
task copies it into the collection task's instructions (`apps/records/triage.py`), an approved
suggestion does the same through `default_instructions()`, and the collection-task notice carries
it too ([background jobs](../architecture/background-jobs.md#staff-alerts)).
Some seeded entries are off-system custodian sources with `RecordSystem.Integration.MANUAL`
and no connector. The personal-devices entry is one. Its checklist points to the human
personal-device search directive in `templates/sops/personal-device-search.md`. That SOP is
not rendered by code. Before changing registry or triage scope, read
[`docs/custodian-gap-analysis.md`](../../docs/custodian-gap-analysis.md), which
`AGENTS.md` names as required reading for that change.

Intake calls `triage.route_to_systems()` in
[`apps/records/triage.py`](../../apps/records/triage.py). It matches the request description
against each active system's triage keywords, and what happens next depends on the system:

- **Urgent systems** (`urgent_hold`, such as bus video) get a manual `CollectionTask` at once.
  The task is created once per request and system, carries the custodian and checklist in its
  instructions, is due one business day out instead of five, and is paired with a `TRIAGE`
  status event and a `triage.system_matched` audit row.
- **Every other match** becomes a `CollectionSuggestion` in
  [`apps/records/collection_suggestions.py`](../../apps/records/collection_suggestions.py), one
  per request and system, with the matched keywords as its reason. No task is opened and no one
  is notified until a Records Officer decides it. `approve()` opens the task (due five business
  days out, with the system's default assignee unless the officer names one), and `dismiss()`
  needs a reason of at least 10 characters.

The AI request reading adds suggestions too. `suggest_from_intent()` suggests each active
non-Google system the reading names in `record_system_slugs`, using the reading's summary as the
reason. Vault systems are left out, because Vault scoping covers them. This path assigns nothing
either. The footage path is separate. See [Footage triage](footage.md).

`notify_collection_task()` sends the task notice. For an urgent system it is marked URGENT and
sent immediately to the system's custodian, or to the Records Officers when no custodian is set,
with the PRA supervisor copied. Other task notices are ordinary, non-immediate staff
notifications.

A `CollectionTask` has a `kind` (`vault_mail`, `vault_drive`, `vault_chat`, or `manual`), a
`state` (`pending`, `running`, `ingesting`, `complete`, or `failed`), a `trigger`
(`manual` or `automatic`), and an optional `assigned_to`. Changing `assigned_to` is the one
explicit handoff into the [work queue](work-queue.md). Tasks are not deleted, because they
are the working record. A database constraint allows at most one Vault task per count and
source.

## The Vault path

Google Vault is reached through a keyless, delegated identity in
[`apps/integrations/vault/client.py`](../../apps/integrations/vault/client.py).
The module docstring lists the flow: matter, hold, export, poll, and download.
Django owns every decision around it.

```mermaid
flowchart TD
    A[Count request by Records Officer or intake intent] --> B[VaultCountRun pending]
    B --> C[execute_vault_count runs start_vault_count]
    C --> D{Count complete}
    D -->|no| E[Count failed or retried]
    D -->|yes| F[Officer reviews scope and count]
    F --> G[queue_vault_collection with the reviewed input hash]
    G --> H[One CollectionTask pending per collectable source, execute_vault_collection]
    H --> I[Export created per source, state running]
    I --> J[poll_vault_exports every 10 minutes]
    J --> K[ingest_vault_export, state ingesting]
    K --> L[RecordItems, state complete]
```

Caption: the Vault path. The count from an intake intent can start without a named
officer. With `PRR_TRUST_SCOPE_MODE=auto`, a finished automatic scoping session can also
start the collection (`queue_automatic_vault_collection`) without one; see
[iterative scoping](#iterative-scoping-from-intake-intent). Each source (Gmail, Drive,
Chat) has its own task and export. The count and collection sections below give the
per-source rules.

### Count

`VaultCountRun` in [`apps/records/models.py`](../../apps/records/models.py)
keeps the provenance of a count: scope, custodian emails, date range, input
SHA-256, trigger (`manual` or `automatic`), and the Vault matter. `request_vault_count()`
creates it, and refuses a second count while one is pending or running on the same request.
`start_vault_count()` and `advance_vault_count()` in
[`apps/records/vault_counts.py`](../../apps/records/vault_counts.py) run it.
`vault_count_enabled()` reports whether the delegated identity is configured. The
count does no more than estimate. It creates no hold, export, collection task, or
requester message.

A count covers every source in `VaultCountRun.sources`, in the order Gmail, Drive, Chat
(`run_sources()`, with `vault.SOURCES` in [`apps/integrations/vault/client.py`](../../apps/integrations/vault/client.py)).
A run with an empty `sources` list is a Gmail-only count, which is what every count before
migration `0062_vault_drive_and_chat` is.

- **Gmail** uses `matters.count`, started by `start_vault_count()`.
- **Drive and Chat** cannot use `matters.count`, which Vault rejects for those corpora.
  They use a count-only export (`vault.ensure_count_export()`). Its total is read from the
  export's statistics once it completes, and the export is then deleted. A count-only export
  is never downloaded. The reason is recorded in the client's module docstring.
- **Per-source state** lives in `VaultCountRun.source_counts`: `counting`, `counted`, or
  `unavailable`, each with a plain-language reason. A source still running after
  `COUNT_EXPORT_TIMEOUT` (four hours) is reported unavailable. A rate-limited export is
  retried until that same timeout. A count-only export that finishes `FAILED` keeps the
  total Vault reports for it, marked as Google's reported total and not as a finished count;
  a zero total is not kept, so that source stays uncounted. The run completes once every
  source is counted or unavailable (`_complete_if_settled()`), and it stores the sum of
  counted sources as `total_count`.
- **Staff view.** `source_count_summary()` gives one row per source with no provider
  identifiers. `apps/api/vault_counts.py` exposes it as `source_counts`, and `collectable`
  is true only for a complete run with at least one collectable source.
- **District-wide scope.** Vault's entire-organization method is Gmail-only. A Drive or Chat
  count of "all district accounts" needs the staff organizational unit set in
  `PRR_VAULT_STAFF_ORG_UNIT_ID` (`source_query()` builds an org-unit query and raises
  `StaffOrgUnitMissing` without one). The unit is copied onto the run as `org_unit_id`. Without
  it, Drive and Chat show as unavailable with a reason, and only Gmail is searched.

The staff API serializers in [`apps/api/vault_counts.py`](../../apps/api/vault_counts.py)
enforce the scope rule before a count is requested. `VaultCountRequestSerializer`
requires at least one custodian account for an `accounts` scope and forbids custodian
accounts for an `entire_org` scope, and it rejects a date range that ends before it starts.
`VaultCountRunSerializer` is read-only and exposes the run's provenance and the linked
collection task's state and retry eligibility. Its focused test is
`apps/api/tests/test_vault_counts.py`.

### Query construction

`vault_query_from_intent()` in `apps/records/vault_counts.py` assembles the Vault query
text from a proposal's terms. Each required term is quoted and joined with AND. The
alternative terms become one parenthesized OR group, and any term that repeats a required
term is dropped. The staff UI builds the same string with `proposedVaultQuery()` in
[`frontend/src/vaultQuery.ts`](../../frontend/src/vaultQuery.ts), so the officer's Count
button and the automatic intake count scope the same search. Both suites read one shared
case file, `frontend/src/vaultQueryCases.json`. A change to either side that is not
mirrored fails `VaultQueryFromIntentTests` in `apps/records/tests/test_scope_conversation.py`
or `frontend/src/vaultQuery.test.ts`. The UI side of the contract is described in
[staff frontend](../architecture/staff-frontend.md#helpers-that-mirror-server-contracts).

When the officer types a count into a letter, `scopeCountNotice()` in
`frontend/src/scopeCountNotice.ts` compares it with the latest Vault count. It warns
when the two differ, or when a count is still running. It never blocks sending, because
the district chose to leave that judgment with the officer. Its test is
`frontend/src/scopeCountNotice.test.ts`.

A finished count can also trigger a system draft. With `PRR_AI_AUTOMATIC_SCOPE_LETTER_ENABLED` on, the
`prepare-scope-letters` job drafts the informational scope letter from the latest count before any
records are pulled. The draft is never sent, and collection still needs the human gate below. See
[correspondence](correspondence.md#scope-conversation-letter).

### Collection

`queue_vault_collection()` in
[`apps/records/vault_collections.py`](../../apps/records/vault_collections.py) is
the human gate. It requires, in order:

1. Vault configured.
2. No open deposit gate for the collection scope (`assert_deposit_gate_clear`; see
   [fees and deposits](fees-and-deposits.md#deposit-gates)).
3. A `COMPLETE` count with its matter evidence.
4. An `expected_input_sha256` equal to the count's hash. If the scope changed
   after review, it refuses.
5. At least one collectable source. `collectable_sources()` drops a source that counted
   exactly zero, and drops Drive or Chat on a district-wide count with no org unit. A
   source that is unavailable or still counting stays in, because a missing count is not
   evidence that nothing is there. If every source counted zero, the refusal says so.
6. A current Records Officer (for a person-started collection).

It creates one `CollectionTask` per collectable source, each with its own `kind`
(`SOURCE_KINDS` maps `mail`, `drive`, and `chat` to `vault_mail`, `vault_drive`, and
`vault_chat`). Every task shares the count's terms, custodians, and date range. A repeated
call creates nothing new for a source that already has a task. A task that failed before its
export can be requeued alone. A failed task whose export already exists, or whose count was
superseded, refuses a new collection, and the officer must count again. The task's
instructions say that an entire-organization scope does not claim an organization-wide hold.
Named custodians are refined later for a targeted hold.

Holds follow the source, the scope, and the trigger. A Gmail collection places a targeted
hold only when the count names custodian accounts (the `accounts` scope). An entire-organization
collection places no hold. A Drive or Chat collection places a hold only when a person starts
it and the scope names custodians. An automatic Drive or Chat collection creates the export
without a new hold (`start_vault_collection()`, and `test_an_automatic_chat_collection_adds_no_hold`
in `apps/records/tests/test_vault_source_collections.py`).

Each `start_vault_collection()` call is a transaction. If a deposit gate opened after queueing,
it fails the task with no export and keeps any preservation hold already placed. Provider
faults in `execute_vault_collection` are retried with bounded budgets: a Vault rate limit
(HTTP 429) waits two minutes per try, and other faults back off up to five minutes. Once a
budget is spent, the task fails with a fixed, content-free code.

### Export polling and ingest

The `poll_vault_exports` beat task (every 10 minutes, from `config/celery.py`) advances running
exports. A completed export moves its task to `ingesting` and enqueues ingest, unless a
collection deposit is open, in which case the task waits. An export Vault reports `FAILED`
moves its task to `failed` with a staff status event. The same task reconciles abandoned ingest
claims and advances Drive and Chat counts (`_advance_vault_counts()`). `ingest_vault_export` in
[`apps/records/vault_ingest.py`](../../apps/records/vault_ingest.py) is resumable:

- `VaultIngestRun` holds a lease token and heartbeat. A stale claim is
  reconciled, not duplicated.
- **Per source.** Gmail and Chat exports are MBOX messages and take the message path, so a
  Chat message is stored with `source_system` `google_vault_chat`. A Drive export is a set
  of files. `_process_drive_file()` ingests each one as a candidate record and keeps the
  original bytes. Downloads of export objects are bounded by `PRR_VAULT_EXPORT_MAX_BYTES`,
  and the whole export by `PRR_VAULT_EXPORT_TOTAL_MAX_BYTES`. An object over the limit fails the
  export with a reported `export_too_large` error rather than ingesting part of it. Ingested
  Drive and Chat records enter review like Gmail records.
- `VaultExportObject` records each file of the export with its sizes and digests.
  Archives are bounded (member count and expanded bytes), and messages are capped.
- Each message is retained as raw bytes before any conversion. `VaultMessageArtifact`
  holds the digest and the quarantine and scan state. A message is quarantined, scanned
  by ClamAV, and only then written as an immutable object. `convert_message_to_searchable_pdf()`
  renders the message to a text PDF and OCRs it, and the result becomes a `RecordItem`.
- Duplicate messages are detected with `_message_duplicate()`, which matches on the
  Message-ID and body digest together. A duplicate that was superseded earlier returns to
  review when a new collection finds it (see below).
- Custodian facts come from the export's metadata CSV. `vault_metadata.py`
  reads it so that one message names every account it was delivered to. Attachable
  accounts are limited to the exact domains in `PRR_CUSTODIAN_ACCOUNT_DOMAINS`; other
  mailboxes are counted and dropped, never listed. `RecordItemCustodian` stores the kept
  rows. Each message's parsed header facts and body digest are stored by
  `parse_email_metadata`, and the review tags derived from them are in
  [record facts and tags](record-facts-and-tags.md).

A completed ingest starts the record-review advisories described in
[Advisory AI](advisory-ai.md). Those are proposals only.

## Superseding an over-broad collection

A Vault export can bring in far more than the request asked for. The Records Officer
can take that collection's undecided records out of review without deleting them.
`supersede_collection()` in
[`apps/records/collection_supersession.py`](../../apps/records/collection_supersession.py)
does the work. The staff endpoint is `POST /api/staff/collection-tasks/{id}/supersede/`
(`CollectionTaskViewSet.supersede` in
[`apps/api/resources/collection_tasks.py`](../../apps/api/resources/collection_tasks.py)).
Its capability entry, `collection_tasks.supersede`, is `high` risk and requires human
confirmation, so an agent can only propose it. See [agent parity](../architecture/agent-parity.md).
On the Collect stage, `CollectionCards` in `frontend/src/case/CollectionCards.tsx` shows the action
only on a `complete` Vault collection (Gmail, Drive, or Chat) to a Records Officer. It
needs a reason of at least 20 characters, and its confirmation states how many unreviewed records
leave review before the call is made ([staff frontend](../architecture/staff-frontend.md#case-stages-and-views)).

```mermaid
stateDiagram-v2
    [*] --> unreviewed: ingest creates RecordItem
    unreviewed --> superseded: supersede_collection (Records Officer)
    superseded --> responsive: review_record (one record at a time)
    superseded --> unreviewed: collection finds same message (restore_superseded_record)
    unreviewed --> responsive: review_record
```

Caption: `superseded` is a `RecordItem.ReviewState`. Reviewed records do not enter it.

The rules, all enforced in `supersede_collection()`:

- Only a current Records Officer may supersede, and the reason must be at least
  `MIN_SUPERSESSION_REASON` (20) characters after trimming.
- Only a completed Vault collection task can be superseded. Only records of that task still
  `unreviewed` change. A record a reviewer already decided is left alone. Nothing is deleted,
  and the records keep their custody chain.
- Each change writes one `record.reviewed` audit row per record. A
  `CollectionSupersession` row records the reason, the actor, and the count. The
  `CollectionSupersession` model is append-only (`AppendOnlyModelMixin`). A
  `collection.superseded` audit row and a requester-hidden `StatusEvent` follow, and work
  reconciliation is scheduled for the affected records.
- A second call on the same task changes nothing and writes no new supersession row. A
  re-scope (`rescope()`) can still record a zero-count supersession so that the replaced
  collection is never again the current one.

Superseded records leave the working set in these places:

- The record-item list hides them unless `review_state=superseded` is requested. Detail
  endpoints still return them (`apps/api/resources/records_misc.py`).
- `bulk_review_records` refuses them, because each must be reconsidered on purpose.
  `review_record` can still decide one at a time (`apps/records/review.py`).
- Installment packaging refuses them (`apps/records/production.py`). See
  [installments and release](installments-and-release.md).

When a later collection finds the same message, Vault ingest calls
`restore_superseded_record()` from `_mark_duplicate()` in
[`apps/records/vault_ingest.py`](../../apps/records/vault_ingest.py). The record moves to the
new collection, returns to `unreviewed`, its reviewer fields are cleared, and the restore is
audited as `record.restored_by_collection`. A narrower re-collection therefore cannot quietly
hide a message that it still considers relevant.

Focused test: `apps/records/tests/test_collection_supersession.py`.
`SupersedeCollectionServiceTests` covers scope, append-only evidence, the no-op retry, the reason
and role gates, release refusal, and bulk-review refusal. `SupersedeCollectionApiTests`
covers the endpoint status codes and the list and retrieval behavior. The test
`test_a_recollected_message_returns_to_review` in `RecollectionRestoresSupersededRecordsTests`
covers the restore path.

Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_collection_supersession --settings=config.test_settings`.

## Iterative scoping from intake intent

`apps/records/scoping.py` turns an intake intent proposal into a Vault scope that a
person can review before any hold or export. Its module docstring states the rule:
scoping counts only. It never holds, exports, writes a status, or reaches a requester.

With `PRR_AI_AUTOMATIC_REQUEST_INTENT_ENABLED` on, a completed automatic intent proposal
that says the message asks for records, has usable search terms, and either maps the request to an active Vault-backed system or names the people whose mail is asked for calls `start_scoping()`. The
session is a `ScopingSession` with a `max_iterations` copied from
`PRR_INTENT_MAX_COUNT_ITERATIONS`, and its first `ScopeIteration` is counted through
`_queue_iteration()` with `trigger=automatic`:

- The scope is the named district mailboxes (an `accounts` scope) when the proposal names
  any, and the whole organization otherwise. Custodians outside the configured district
  domain are dropped before counting.
- When a count completes, `continue_scoping()` reads the total and the busiest custodian
  accounts, then asks the advisory model either to stop or to propose a tighter query. A
  usable refinement becomes the next iteration, and the loop repeats.
- The session stops for one of these reasons, recorded in `stop_reason`: the model says
  stop; the iteration limit is reached; the refinement is unusable or repeats an earlier
  scope; the model is unavailable, so the last count stands; or a count fails, which
  marks the session `failed`. The last completed count is the proposed scope.
- An officer can start a fresh run with `rerun_scoping()`. It needs a reason of at least
  10 characters and runs even when nothing changed. Its trigger is `manual`.

```mermaid
stateDiagram-v2
    [*] --> running: start_scoping counts iteration 1
    running --> running: continue_scoping counts a tighter query
    running --> complete: model stops, limit reached, or refinement unusable or repeated
    running --> failed: a count fails
    complete --> [*]
    failed --> [*]
```

Caption: a session's end is the only state change. A `complete` automatic session with
`PRR_TRUST_SCOPE_MODE=auto` may also schedule a collection, described below.

### The two unattended Vault actions

AGENTS.md rule 11 allows exactly two Vault actions without a person:

1. **Automatic intent counts** of Gmail, Drive, and Chat, run by iterative scoping. These
   only count. They never hold, collect, change status, or reach the requester. Drive and
   Chat, which Vault's `matters.count` does not support, are counted with a count-only export
   that is never downloaded and is deleted once its count is read. `count-export-ast-guard`
   in `apps/records/tests/test_compliance.py` pins that the count path cannot call the
   download, hold, export, collection, or record-creating functions, and that only
   `vault_counts.py` calls `ensure_count_export` and `delete_export`.
2. **Automatic collection**, only in the in-app `PRR_TRUST_SCOPE_MODE=auto` (its default is
   `suggest`, under which nothing is collected automatically): the export of a finished
   automatic scoping session's final count, on a request with no Vault collection yet,
   recorded `trigger=automatic`. That export covers every source that counted above zero or
   could not be counted, places Gmail's targeted hold only, and places no Drive or Chat hold.
   AGENTS.md rule 11 allows nothing wider. `_finish()` schedules
   `_collect_automatically()` after commit for a finished automatic session.
   That calls `queue_automatic_vault_collection()` on the session's final completed count.
   The call is refused unless the session is automatic and complete, the count is the
   session's final count, and the request has no Vault collection yet. The task is recorded
   `trigger=automatic` with no actor. It exports every source that counted above zero or
   could not be counted (Gmail, Drive, and Chat, as `collectable_sources()` decides), one
   `CollectionTask` per source, and it is the same export the officer's collection would start.
   The purpose is to get the proposed scope into review without a person in the loop, and
   nothing else. The deposit gate and the per-source hold rule are the same as for an officer's
   collection: Gmail gets a targeted hold only for named mailboxes, and Drive or Chat get no
   hold on an automatic collection. `automatic-collection-ast-guard` pins that
   `scoping.py` is the only caller.

Two details of the automatic path matter for changes. The code skips the automatic collection
when the final count's summed `total_count` is zero (`_collect_automatically()`). A count
where Gmail counted zero and Drive or Chat could not be counted therefore sums to zero and is
not collected automatically, even though rule 11 describes collecting every source that counted
above zero or could not be counted. Treat that gap as open until a decision resolves it. The
automatic path also never starts from an officer's re-run (`trigger=manual`), and it never adds
a second collection to a request.

### Collection from the approved scope

Two paths start a Vault collection from a scope:

- **Officer-approved.** The Records Officer starts `queue_vault_collection()` from the
  Collection tab, or calls `rescope()`. Re-scoping requires a reason of at least
  `MIN_SUPERSESSION_REASON` characters and a finished current collection. It queues the
  new collection first, which checks the reviewed count hash, and then supersedes the
  previous collection's unreviewed records, one task per source (see
  [superseding an over-broad collection](#superseding-an-over-broad-collection)).
- **Automatic, only in trust-scope `auto` mode.** Described above.

AGENTS.md rule 11 records the district decision and its volume risk. See
[advisory AI](advisory-ai.md) for the switches that start the intent proposal.

Focused tests:

- `apps/records/tests/test_scoping.py`: `test_the_agent_reads_the_breakdown_tightens_then_stops`,
  `test_the_iteration_limit_stops_without_asking_the_model`,
  `test_a_refinement_with_no_subject_terms_is_unusable`,
  `test_a_refinement_that_repeats_a_scope_stops`, `test_a_failed_count_fails_the_session`,
  `test_rerun_needs_a_reason_and_runs_even_when_nothing_changed`, and
  `test_scoping_only_counts`.
- `apps/records/tests/test_approve_and_collect.py`: `test_a_finished_automatic_session_collects_its_final_scope`,
  `test_suggest_mode_collects_nothing`, `test_auto_mode_never_collects_from_an_officers_rerun`,
  `test_auto_mode_never_adds_a_second_collection`, `test_auto_mode_skips_a_zero_count`, and
  `test_rescope_supersedes_the_old_collection_and_collects_the_new_scope`.
- Multi-source behavior: `apps/records/tests/test_scoping.py::test_automatic_counts_search_gmail_drive_and_chat`
  (the automatic count covers all three sources), `test_vault_source_collections.py`
  (`QueueTests` for one task per source, zero-count skipping, every-source-zero refusal,
  district-wide without an org unit, and requeue of only the failed handoff; `StartTests`
  for hold rules), and `test_approve_and_collect.py::test_auto_mode_counts_a_drive_task_as_an_existing_collection`.

Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_scoping apps.records.tests.test_approve_and_collect --settings=config.test_settings`.

## Change guidance

- Any new Vault operation must sit behind the same count, review hash, and officer
  gate. Do not widen either unattended path (the automatic count or the `auto` collection) to
  another operation; AGENTS.md rule 11 lists both. Do not describe Vault data access outside
  these defined export paths in new docs.
- Keep the expected-hash check. It is what stops a collection from running on a
  scope a person did not review.
- For ingest changes, keep retention before conversion, and keep
  `ingest_vault_export` idempotent under re-runs.
- Use `apps.records.tests.test_vault_*` for ingest behavior. Use
  `apps/api/tests/test_vault_counts.py` for the staff API contract.
- Supersession changes must keep the evidence append-only and keep the restore path in
  `_mark_duplicate()`. Run `apps.records.tests.test_collection_supersession` with them.
- Changes to the automatic zero-total skip in `_collect_automatically()` must be reconciled
  with rule 11's wording at the same time.

Related: [Requests](requests.md) (the case that owns these tasks),
[Work queue](work-queue.md) (collection and record-review work items),
[Compliance](compliance.md) (human-only and count-only rules).
