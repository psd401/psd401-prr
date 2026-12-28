---
type: Domain
title: Matter Kinds
description: The case-level matter kind (public_records, litigation_discovery, ferpa_parent) that decides which law governs a case - its clock, letters, safety net, JLARC inclusion, case-number prefix, and intake restrictions. Explains ADR 0004 and where each rule is enforced.
tags: [domain, matter-kind, litigation, ferpa, rcw-42-56, adr-0004]
openwiki:
  roles: [domain, architecture]
  change_kinds: [matter-kind, statutory-rule, intake-boundary]
  source_paths: [apps/records/models.py, apps/records/intake.py, apps/records/deadlines.py, apps/records/response_due.py, apps/records/services.py, apps/records/jlarc.py, apps/records/tasks.py, apps/records/migrations/0046_matter_kinds.py, apps/correspondence/services.py, apps/api/resources/requests.py, docs/decisions/0004-matter-kinds.md]
  symbols: [MatterKind, MATTER_KIND_NUMBER_PREFIXES, MATTER_KIND_IMMUTABLE_MESSAGE, PublicRecordsRequest, FerpaIdentityVerification, ferpa_access_due, record_ferpa_identity_verification, merge_requests, PRA_STATUTORY_CORRESPONDENCE_KINDS, next_response_due, build_jlarc_report, classify_request_for_jlarc]
  test_paths: [apps/records/tests/test_matter_kinds.py, apps/records/tests/test_next_response_due.py, apps/records/tests/test_request_numbering.py, apps/records/tests/test_compliance.py]
  invariants:
    - "matter_kind is fixed at intake and cannot change through save(), queryset update(), bulk_update(), or the database."
    - "litigation_discovery never computes statutory_response_due and never sends requester correspondence."
    - "ferpa_parent uses a 45-calendar-day ferpa_access_due and never the RCW business-day engine."
    - "Only public_records matters can arrive through the public form or the intake mailbox."
    - "Cases governed by different law cannot be merged."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_matter_kinds --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-ff97d3f942968b14f2960ee5
    resource: repo://apps/correspondence/inbound.py
  - id: openwiki-source-682f11d617421566e93c2aa0
    resource: repo://apps/correspondence/services.py
  - id: openwiki-source-c08913ca729e871b9e0eaccb
    resource: repo://apps/correspondence/tests/test_interpretation_estimate_letter.py
  - id: openwiki-source-4ef58869297e4950f8423a8e
    resource: repo://apps/correspondence/tests/test_scope_letter_draft.py
  - id: openwiki-source-c088ae5f8a5c945721124905
    resource: repo://apps/records/deadlines.py
  - id: openwiki-source-3a3d10ce8b2d2034059d53a6
    resource: repo://apps/records/email_intake.py
  - id: openwiki-source-dafa38c288eaf26f5b6f3d9b
    resource: repo://apps/records/estimate_letters.py
  - id: openwiki-source-be3aaba2b7c353a5d67e3660
    resource: repo://apps/records/intake.py
  - id: openwiki-source-2d469a6994845f26fea9b7f3
    resource: repo://apps/records/jlarc.py
  - id: openwiki-source-6fee38d65456e57a251bbf56
    resource: repo://apps/records/migrations/0046_matter_kinds.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-1d7dc8aea2105047a2b3f09c
    resource: repo://apps/records/public_views.py
  - id: openwiki-source-5502667f4dfaccb754cd7d0a
    resource: repo://apps/records/response_due.py
  - id: openwiki-source-c88b83943a49ebde094131e5
    resource: repo://apps/records/scope_letters.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-abe776ca3fffa9655734e5c1
    resource: repo://apps/records/tests/test_matter_kinds.py
  - id: openwiki-source-add437e103f68962933b91b6
    resource: repo://apps/records/tests/test_next_response_due.py
  - id: openwiki-source-2e43a7f37b19fae7c17a3283
    resource: repo://apps/records/tests/test_request_numbering.py
  - id: openwiki-source-2de1487258186702b47b5302
    resource: repo://docs/decisions/0004-matter-kinds.md
  - id: openwiki-source-4dfffceb48cab543949ebbd4
    resource: repo://integrations/mcp/client.py
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Matter Kinds

A case has a **matter kind** that decides which law answers it. The kind is
fixed at intake and immutable. The governing decision is
[ADR 0004](../../docs/decisions/0004-matter-kinds.md), and AGENTS.md rule 13
repeats it as an architecture rule. Collection, the system registry,
triage, review, redaction, production, the [work queue](work-queue.md), and the
audit trail are shared by every kind. The *statutory* machinery is not.

## The three kinds

| `MatterKind` value | Governing law | Clock | Number prefix |
|---|---|---|---|
| `public_records` | RCW 42.56 (the default and every pre-existing row) | Five business days, `statutory_response_due` | `PRR-` |
| `litigation_discovery` | Counsel's records pull for a claim or lawsuit | None. The due date counsel sets goes in `estimated_completion` | `LIT-` |
| `ferpa_parent` | 34 CFR 99.10 for a parent or eligible student | 45 calendar days, `ferpa_access_due` | `FER-` |

The enum is `MatterKind` in [`apps/records/models.py`](../../apps/records/models.py).
`MATTER_KIND_NUMBER_PREFIXES` maps each kind to its prefix, and
`PublicRecordsRequest._next_number` runs an independent sequence per prefix for
each calendar year, so a number is never confused with a public records request
in mail, an export, or a court filing.

```mermaid
flowchart LR
  K["matter_kind fixed at intake"] --> P["public_records"]
  K --> L["litigation_discovery"]
  K --> F["ferpa_parent"]
  P --> PC["RCW 42.56.520 five-business-day clock"]
  P --> PL["Every PRA letter kind allowed"]
  P --> PR["Safety net and JLARC counts"]
  L --> LC["No statutory clock"]
  L --> LL["No requester correspondence at all"]
  L --> LR["Excluded from safety net and JLARC"]
  F --> FC["ferpa_access_due 45 calendar days"]
  F --> FL["Only letters with no RCW 42.56 assertion"]
  F --> FV["Records Officer identity verification"]
```

Caption: the kind-to-rule map. Each matter kind answers to one body of law, and
the clock, letters, safety net, and reports follow from that kind alone. Intake
channel gating (the public form and intake mailbox open only `public_records`)
is described under the immutability section below.

## What each kind does

- **Public records.** Unchanged. The day-5 safety net, the deadline watchdogs,
  JLARC counting, and the RCW letter instruments belong to this kind alone.
  `compute_statutory_deadline` in `apps/records/tasks.py` returns immediately for
  any other kind, whoever calls it.
- **Litigation.** No statutory clock. `next_response_due()` in
  [`apps/records/response_due.py`](../../apps/records/response_due.py) returns no
  due date for it. `_create_draft`, through `_require_kind_allows_correspondence`, in
  [`apps/correspondence/services.py`](../../apps/correspondence/services.py)
  refuses every letter for the matter, so it sends no requester correspondence.
  ADR 0004 describes production to counsel as a release (a records transfer)
  rather than correspondence; the code enforces only the correspondence refusal.
  The matter is excluded from the day-5 safety net, from the deadline watchdog
  query in `apps/records/tasks.py`, and from [JLARC reporting](jlarc-reporting.md).
- **FERPA parent.** `deadlines.ferpa_access_due()` computes 45 calendar days. It
  shares none of the business-day engine's holiday, rollover, or tolling logic.
  Intake stores the date in its own field, `ferpa_access_due`, inside the same
  transaction that creates the request, and `statutory_response_due` stays null.
  Identity verification is recorded by `record_ferpa_identity_verification()` in
  [`apps/records/services.py`](../../apps/records/services.py). It writes one
  append-only `FerpaIdentityVerification` row per case, with its own audit row,
  and it is a Records Officer action. A note shorter than the minimum is refused,
  and the method must be one of `in_person_photo_id`, `notarized_statement`,
  `district_records_match`, or `court_order`. The staff API exposes it as
  `POST /api/staff/requests/{number}/ferpa-identity-verification/`. The view calls
  `human_only_handoff()` for the `requests.verify_ferpa_identity` capability, which
  is registered in `apps/api/capabilities.py` as `human_confirmation` execution,
  `high` risk, with `records_officer_authority` and `append_only_audit` constraints,
  so an agent cannot record a verification. A scheduled task may not reach the
  service either: the `matter-kind-ast-guard` assertion in `test_compliance` checks
  that no task calls `record_ferpa_identity_verification`. Only the Records Officer
  role reads the note text; other roles see whether verification exists and its
  method.

## Immutability and intake boundary

**Invariant:** once a `PublicRecordsRequest` row exists, its `matter_kind` never
changes. The kind is set at intake and stays fixed for the life of the case. The
rule is enforced the same way as `description`, in the ORM and in the database.
The ORM rejects a change in `PublicRecordsRequest.save()` (including
`update_fields` that name it), in `PublicRecordsRequestQuerySet.update()`, and in
`bulk_update()`, each raising `MATTER_KIND_IMMUTABLE_MESSAGE` from `models.py`.
Below the ORM, migration
[`0046_matter_kinds.py`](../../apps/records/migrations/0046_matter_kinds.py)
creates the trigger `records_prevent_request_matter_kind_rewrite`: a PostgreSQL
`BEFORE UPDATE OF matter_kind` trigger function, or a SQLite trigger that aborts
when `matter_kind` changes. The same migration re-arms the description trigger,
because the SQLite table rebuild that adds the column drops triggers. The
`test_matter_kinds.MatterKindFieldTests` cases cover the ORM paths and the
database rewrite. A miscategorized case is closed with a reason and the correct
kind is opened as a new case, so both records stay on the timeline.

Intake in `apps/records/intake.py` (`submit_intake`) refuses any channel in
`REQUESTER_ORIGINATED_CHANNELS` (portal and email) that asks for a
non-public-records kind. The anonymous public form in
`apps/records/public_views.py` and the email path in `apps/records/email_intake.py`
both call it without a kind, so both open `public_records` only. Staff intake
(`StaffIntakeSerializer` in `apps/api/resources/requests.py`) accepts a kind on
mail, in-person, and phone channels; it defaults to `public_records` when omitted.
`merge_requests()` refuses to merge two matters of different kinds.

## Letters by kind

`_create_draft` calls `_require_kind_allows_correspondence` before any other
check, so the rule is one place:

- A `litigation_discovery` matter may send no correspondence at all.
- A `ferpa_parent` matter may not send a letter in
  `PRA_STATUTORY_CORRESPONDENCE_KINDS`.
- Any other kind combination is allowed, subject to the letter's own rules.

`PRA_STATUTORY_CORRESPONDENCE_KINDS` lists the letters whose adopted text asserts
RCW 42.56: acknowledgment, clarification request, scope clarification, estimate
revision, interpretation and estimate, fee estimate, no-records closure,
nonpayment closure, third-party notice, and denial. A new letter kind is PRA-only
the moment it is added to that set. ADR 0004 names the letters a FERPA matter may
still send, which carry no RCW assertion: the submission receipt, the
responsive-records notice, the installment notice, the completion closure, and
general correspondence.

The interpretation-and-estimate letter is drafted by the system and approved by a
Records Officer, as described in [estimates](estimates.md). The informational
scope letter is drafted by the system for `public_records` cases only and is
likewise approved by a person ([correspondence](correspondence.md#scope-conversation-letter)).

## Enforcement status

Recording a FERPA verification is implemented and tested. No release,
installment, or disclosure code reads the `FerpaIdentityVerification` row. Its
readers are the model, the migration, the service, the API serializer and view,
and the tests. The `matter-kind-ast-guard` in `test_compliance` checks only that
no task records a verification; it does not check disclosure. So the release
gate that [ADR 0004](../../docs/decisions/0004-matter-kinds.md) requires before a
`ferpa_parent` matter is disclosed is an open verification item, and the
[Quickstart](../quickstart.md) also lists an open gap on the FERPA path.

## Where kinds show up

- The case list and the Next due column. `next_response_due()` returns a basis
  for each kind: `statutory`, `estimate`, `district_target`, `ferpa`, or none.
  `annotate_next_response_due()` mirrors that logic in SQL for sorting, and the
  tests prove the two agree. See [Case workspace](case-workspace.md).
- The day-5 safety net, `auto_acknowledge_safety_net()` in
  `apps/records/tasks.py`, reads `PublicRecordsRequest.objects.public_records()`
  only.
- The request serializers in `apps/api/resources/requests.py` expose
  `matter_kind` and `matter_kind_display` as read-only fields.
- JLARC reporting in [`apps/records/jlarc.py`](../../apps/records/jlarc.py):
  `build_jlarc_report()` builds its request set from `public_records()`, and
  `classify_request_for_jlarc()` refuses any other kind outright. See
  [JLARC annual reporting](jlarc-reporting.md) and [Compliance](compliance.md).

## Change guidance

- Any new statutory query, watchdog, report, or letter must say which kinds it
  applies to, and must check the kind where the statutory behavior lives. Use
  `PublicRecordsRequest.objects.public_records()` for PRA-only querysets.
- Do not reuse the business-day engine for FERPA dates. Use
  `ferpa_access_due()`, and do not read `statutory_response_due` for a FERPA date.
- Adding a matter kind means a migration that keeps the immutability triggers
  armed, a new number prefix in `MATTER_KIND_NUMBER_PREFIXES`, and a decision for
  every kind-gated surface listed above.
- Run `test_matter_kinds` for any change to intake, the clock, correspondence
  refusal, JLARC, or merges. Run `apps.records.tests.test_next_response_due` if
  you change the Next due basis table.

Related: [Request lifecycle](requests.md), [Compliance guarantees](compliance.md),
[Correspondence](correspondence.md).
