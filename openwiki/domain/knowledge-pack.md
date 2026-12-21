---
type: Domain
title: Knowledge Pack for Advisory Context
description: The Records Officer's knowledge pack that gives the request-intent advisory its district context - role-account mappings with dates, noise senders, and per-system search notes. Covers the three models, the audited staff API, how the advisory input is built and cut to budget, how the pack is fingerprinted, the Knowledge screen, and the advisory-only limit on what the pack may influence. Read before editing the pack, its API, or the intent advisory input.
tags: [domain, knowledge-pack, advisory-ai, records-officer, audit, configuration]
openwiki:
  roles: [domain, integration, architecture]
  change_kinds: [knowledge-pack, advisory-input, staff-api, audit]
  source_paths: [apps/records/models.py, apps/records/migrations/0051_knowledge_pack.py, apps/api/resources/knowledge.py, apps/records/advisory_ai.py, apps/records/scoping.py, apps/records/directory.py, apps/api/capabilities.py, apps/api/urls.py, frontend/src/pages/Knowledge.tsx, frontend/src/nav.ts]
  symbols: [KnowledgeRoleAccount, KnowledgeNoiseSender, KnowledgeSystemNote, KnowledgeRoleAccountSerializer, KnowledgeNoiseSenderSerializer, KnowledgeSystemNoteSerializer, _AuditedKnowledgeViewSet, _unique_race_as_validation, _request_intent_context, _build_advisory_input, advisory_input_sha256]
  test_paths: [apps/api/tests/test_knowledge_pack.py, apps/records/tests/test_advisory_knowledge.py, frontend/src/pages/Knowledge.test.tsx]
  invariants:
    - "Only a Records Officer can read or write the pack; the read-only agent identity is refused on every endpoint."
    - "Every create, update, and delete writes exactly one audit row named knowledge.<entity>_<verb>, in the same transaction as the write, with before and after snapshots."
    - "The pack is advisory input only. Nothing in it routes a request, places a hold, starts a collection, or reaches a requester."
    - "Only active noise senders are sent to the model. Each record system's slug, name, and keywords are always kept when the input is cut to fit."
    - "A context that does not fit the input budget is cut and the run is marked truncated; an edit that changes what is sent changes the input fingerprint."
    - "A record system has at most one search-notes row, and re-seeding the system registry never touches it."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_knowledge_pack apps.records.tests.test_advisory_knowledge --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T08:16:58.523Z
sources:
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-30681c2b5e980e313434f901
    resource: repo://apps/api/permissions.py
  - id: openwiki-source-0bd23b64b1e1e9045834e2a1
    resource: repo://apps/api/resources/knowledge.py
  - id: openwiki-source-0715316febd1afbb0b9ad176
    resource: repo://apps/api/tests/test_knowledge_pack.py
  - id: openwiki-source-a076f7a2a2aa9cd04138bd1d
    resource: repo://apps/records/advisory_ai.py
  - id: openwiki-source-adc0903d23427593b8028f67
    resource: repo://apps/records/directory.py
  - id: openwiki-source-6f43a274fe7cc9d633a5e738
    resource: repo://apps/records/exemption_logs.py
  - id: openwiki-source-f0166d583e06c086abaf00a1
    resource: repo://apps/records/migrations/0051_knowledge_pack.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-68353ffeab71f6d15faf0577
    resource: repo://apps/records/scoping.py
  - id: openwiki-source-dc1639a763c7bb8f7a32d7b4
    resource: repo://apps/records/tests/test_advisory_knowledge.py
  - id: openwiki-source-4801112b78d2b1b84bbc5e38
    resource: repo://apps/records/vault_counts.py
  - id: openwiki-source-b29acd87238b24577ade73bb
    resource: repo://docs/advisory-ai.md
  - id: openwiki-source-dcaf88e74f4edde4b525f0b9
    resource: repo://docs/compliance-rules.md
  - id: openwiki-source-454c9bcdde0b77b35e0fc994
    resource: repo://frontend/src/App.tsx
  - id: openwiki-source-07bbd86ea5bb5a1bc5f59fde
    resource: repo://frontend/src/nav.ts
  - id: openwiki-source-f2e21e96283bbe4a8204caaf
    resource: repo://frontend/src/pages/Knowledge.test.tsx
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---

# Knowledge Pack

The knowledge pack is what a Records Officer knows and the intent advisory cannot
work out from a request alone: who held a role and when, which senders are district
mass mail, and how each record system is actually searched. The request-intent
advisory reads it to scope a search the way the officer would.

The pack informs suggestions only. It never decides an outcome. It never routes a
request, places a hold, starts a collection, changes status, or reaches a requester.
The advisory boundary in [advisory AI](advisory-ai.md) keeps every model output
non-applying until a person acts, [compliance](compliance.md) rule 6 limits
requester-facing automation to two paths, and neither of those paths reads the pack
([compliance rules](../../docs/compliance-rules.md)).

The pack holds no statute or rule citations of its own. Its entries are operational
facts the officer enters. The legal citations that appear elsewhere in the system,
such as the RCW 42.56.210(3) exemption log, are produced from separate records and
do not read the pack (see [Relationship to other records](#relationship-to-other-records)).

The pack is maintained from the Configuration > Knowledge screen. It is a separate
store from the system registry, so editing it does not change how a request is
routed to a system. Rule 8 keeps routing with the registry
([collection and Vault](collection-and-vault.md#the-system-registry-and-triage)).

```mermaid
flowchart LR
    S[Knowledge screen] -->|records officer CRUD| A[Knowledge API]
    A -->|one audit row per write| L[(audit log)]
    A --> M[(Knowledge models)]
    M -->|read when an intent run builds input| I[_request_intent_context]
    I --> P[request-intent advisory payload]
    P -->|advisory only| O[officer decides]
```

*The pack flows one way: officer edits, the intent advisory reads it, and an officer still decides every outcome.*

## Data model

All three models live in `apps/records/models.py` and were added by migration
`0051_knowledge_pack`.

| Model | Holds | Constraints and notes |
|---|---|---|
| `KnowledgeRoleAccount` | A role (free text, up to 200 characters), the district account that held it, an optional start and end date, and a note of up to 500 characters | `knowledge_role_account_range_ordered` refuses an end before a start. Either end may be open. Ordered by role, then start date. |
| `KnowledgeNoiseSender` | A sender to exclude: kind `domain`, `address`, or `list`, a value, a note, and an `active` flag | Unique on `(kind, value)`. The API lowercases the value before it is checked. |
| `KnowledgeSystemNote` | The officer's search notes for one `RecordSystem` | One-to-one with the system through `on_delete=PROTECT`, so the system cannot be deleted while notes exist. Kept in its own table, so re-seeding the registry does not change it. |

A role account answers questions such as "who held this role during the dates the
request reaches", which is how the advisory identifies the mailbox to search. The
account address is a field the officer enters; the code does not derive it.

## Staff API and audit

`apps/api/resources/knowledge.py` registers three viewsets under `/api/staff/knowledge/`
(`role-accounts/`, `noise-senders/`, `system-notes/`). `apps/api/urls.py` auto-discovers
every resource module and calls its `register()`, so this module needs no hand-written
route.

- **Access.** `allowed_roles` is `RECORDS_OFFICER` only, and `allow_readonly_agent`
  is `False`. The pack names staff accounts, and editing it steers what the advisory
  proposes, so neither direction is open to a read-only identity. The permission check
  otherwise lets the read-only agent identity make safe-method requests, and this flag
  is what removes that access here. Admin and liaison users are refused on both GET and
  POST for all three endpoints. The read-only agent token is refused on GET for all three
  endpoints, while the same token reads an ordinary staff resource
  (`test_every_endpoint_refuses_anyone_but_a_records_officer`,
  `test_the_read_only_agent_identity_cannot_read_the_pack`).
- **Writes.** `_AuditedKnowledgeViewSet` runs each create, update, and delete in one
  transaction with one `AuditLog` row, named `knowledge.<entity>_<created|updated|deleted>`
  (for example `knowledge.role_account_created`, `knowledge.noise_sender_updated`).
  Create records an `after` snapshot, update records `before` and `after`, and delete
  records `before` only. The snapshots come from `_role_account_snapshot`,
  `_noise_sender_snapshot`, and `_system_note_snapshot`. This is the append-only audit
  rule from compliance rule 4.
- **Concurrency.** `_unique_race_as_validation` turns a database unique-constraint loss
  into the same validation error that a duplicate check would give. The rollback
  leaves no audit row.
- **Validation.** Noise-sender values are normalized to lowercase and checked against
  their kind. A domain must be an exact DNS name, an address must be an email, and a
  list accepts its posting address or a domain-shaped list ID. Duplicates are checked on
  the normalized value. A role account's end date may not precede its start date. A
  system note is bound to its system when it is created and cannot move to another
  system on update.

These writes are catalogued as `knowledge.*` rows in the capability catalog
(`apps/api/capabilities.py`), all limited to the `/configuration/knowledge` screen.
Compliance rule 10 requires every staff-UI outcome to have such an agent-accessible
primitive ([agent parity](../architecture/agent-parity.md)).

## How the advisory reads the pack

`_build_advisory_input` in [`apps/records/advisory_ai.py`](../../apps/records/advisory_ai.py)
builds the request-intent payload. For that kind it calls `_request_intent_context`
with the character budget left after the request description and the case messages.
The payload is schema version 10 (`_REQUEST_INTENT_SCHEMA_VERSION`).

- **Systems first, always kept.** Every active record system contributes its `slug`,
  `name`, and `triage_keywords`. Those are the only vocabulary `record_system_slugs`
  may use. These three fields are never cut. The system list itself is not bounded, so
  a registry too large for the ceiling exceeds it rather than losing systems.
- **Detail next, one system at a time.** For each system, custodian title and email,
  retention days and note, the search checklist, and the officer's search notes are
  added as a group. If that group does not fit, the group is dropped for that system,
  the run is marked truncated, and the next system is still tried.
- **Role accounts and noise senders last.** All role accounts are candidates, and only
  active noise senders are. Each entry is appended only if the whole context still fits
  under the budget; an entry that does not fit is skipped, and later entries are still
  tried.
- **Bounded text.** A search checklist or search note longer than 2,000 characters is
  shortened to 2,000 characters and marks the run truncated. The other free-text
  fields, such as the retention note and role-account note, are not cut by this code.
- **Truncation.** Any cut, including an over-long description, sets the run's
  `truncated` value. The run records it, and the worker compares it on execution.
- **Fingerprint.** `advisory_input_sha256` hashes the payload as it was cut to fit,
  together with the attachment manifest. It is not a hash of the whole pack. An edit
  that changes what is sent therefore changes the fingerprint; an edit that falls
  outside the budget does not. When the worker runs, a changed digest or a changed
  `truncated` value fails the run as `source_changed` instead of proposing from stale
  context. The worker checks this both before the model call and again before it
  applies the proposal.

Two data flows follow from this design. The custodian contact, the role-account
addresses, the noise-sender values, and the search notes are part of what is sent to
the provider when advisory AI is on, because they are in the payload passed to
`invoke_advisory_model`. The instruction tells the model to use the pack as the
officer's own knowledge, and it still does not authorize any action
([advisory AI boundary](advisory-ai.md#boundary)).

The noise senders have a second consumer. The iterative-scoping refinement payload
(`_refinement_payload` in `apps/records/scoping.py`) sends up to 200 active noise
senders, ordered by kind and value, to the scope-refinement call. The request-intent
instruction tells the model to fill `exclude_senders` from those senders, and
`vault_query_from_intent` in `apps/records/vault_counts.py` turns them into Gmail
exclusion terms (`-from:`) in the Vault query. Only that query is then counted; no
hold, export, or collection starts from the pack
([iterative scoping](collection-and-vault.md#iterative-scoping-from-intake-intent)).

## Relationship to other records

- **System registry.** The pack is not a second system registry and does not replace
  the custodian data on `RecordSystem`. Re-seeding preserves district-entered custodian
  and retention edits (compliance rule 8), and the search notes are a separate row
  that re-seeding does not touch.
- **District directory.** `apps/records/directory.py` reads role accounts as known
  people when it syncs the district directory, so a role-account edit can change a
  directory entry. This is a directory fact only; it does not alter advisory routing.
- **Exemption log.** `apps/records/exemption_logs.py` generates the RCW 42.56.210(3)
  exemption and withholding log from `Installment`, `RecordItem`, and their exemption
  citations. It does not import or read the knowledge models, so pack edits cannot
  change an exemption log.

## Staff screen

`frontend/src/pages/Knowledge.tsx` is the Records Officer screen at
`/configuration/knowledge`, registered as a route in `frontend/src/App.tsx`.
[Staff frontend](../architecture/staff-frontend.md) lists it in the configuration
navigation (`frontend/src/nav.ts`) with the `records_officer` role only. The screen
calls the three `/api/staff/knowledge/` endpoints, and `Knowledge.test.tsx` covers its
sections. The server still enforces the role; the client check is only a convenience.

## Change guidance

- **Where to start.** For a new field on an entry, change the model and migration,
  then the matching serializer and snapshot function, then the screen. The snapshot
  must include the new field, or its audit row will not show the change.
- **Keep the advisory-only rule.** A new use of the pack must not reach a status,
  hold, collection, or correspondence. Add a test that the output cannot apply.
  The advisory boundary in [advisory AI](advisory-ai.md#boundary) requires this.
- **Keep the input budget.** A new field in the payload counts against the budget
  in `_request_intent_context`. Test the truncation path
  (`test_the_context_stays_under_the_input_ceiling_and_reports_truncation`). Any new
  field also changes the fingerprint, so a queued run fails rather than reusing old
  context.
- **Do not expose the pack to the agent identity.** Keep `allow_readonly_agent = False`.
- **Keep the record-level rule.** Entries name roles and district accounts. The
  officer guidance says to use role titles and district accounts, never student names
  ([casework staff guide](../../docs/casework-staff-guide.md)).
- **Non-goals.** The pack is not a second system registry, and it does not replace
  the custodian data on `RecordSystem`.
- **Escalate** to the advisory boundary rules in [advisory AI](advisory-ai.md) if a
  change would let model output write the pack.
- **Documentation drift.** [`docs/advisory-ai.md`](../../docs/advisory-ai.md) describes
  the request-intent input as schema version 6 in one section and version 8 in another,
  but the code sets version 10. Use the code value, and correct the docs when that
  section is next revised.

Focused checks: `apps/api/tests/test_knowledge_pack.py` for access, the read-only agent
refusal, audit, validation, and races, and
`apps/records/tests/test_advisory_knowledge.py` for the input shape, fingerprint,
truncation, and the role-account and noise-sender sections. Run both with the validation
command in the front matter.
