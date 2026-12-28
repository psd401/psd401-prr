---
type: Domain
title: Compliance Rules and Statutory Guards
description: The RCW 42.56 and FERPA compliance model of the PSD401 PRR system - the thirteen enforced rules in docs/compliance-rules.md and AGENTS.md, the RCW 42.56.520 deadline engine, exemption citations, append-only audit history, the human-only statutory actions, and the AST and test guards that verify them.
tags: [domain, compliance, rcw-42-56, ferpa, deadline-engine, audit-trail, ast-guards]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-8ef220876f3ec8cf55cee065
    resource: repo://apps/api/identity.py
  - id: openwiki-source-6e69b31a01dafa7279e9417b
    resource: repo://apps/api/resources/audit.py
  - id: openwiki-source-e1f34db92a0010b460d7da3d
    resource: repo://apps/api/resources/decision_batches.py
  - id: openwiki-source-dc383aa72429cd7f97d9e046
    resource: repo://apps/api/resources/identity_config.py
  - id: openwiki-source-55c6548f910ab312caeacb43
    resource: repo://apps/api/tests/test_audit.py
  - id: openwiki-source-98f4512b0ae38e87cadb1e50
    resource: repo://apps/api/tests/test_exemptions.py
  - id: openwiki-source-6cbcfee02a6ba9d04c62e810
    resource: repo://apps/api/tests/test_hosted_mcp.py
  - id: openwiki-source-5ae518ca4e44b75e4ec2a30d
    resource: repo://apps/api/tests/test_staff_identity.py
  - id: openwiki-source-5548c90c5fde3e1724d5e3ea
    resource: repo://apps/append_only.py
  - id: openwiki-source-ed88df3860643694c1cd5dfe
    resource: repo://apps/audit/migrations/0002_auditlog_append_only_trigger.py
  - id: openwiki-source-291c91095c57c25514d2dacd
    resource: repo://apps/audit/models.py
  - id: openwiki-source-c088ae5f8a5c945721124905
    resource: repo://apps/records/deadlines.py
  - id: openwiki-source-763e3df6e5bc8102980d976a
    resource: repo://apps/records/decision_batches.py
  - id: openwiki-source-dafa38c288eaf26f5b6f3d9b
    resource: repo://apps/records/estimate_letters.py
  - id: openwiki-source-6f43a274fe7cc9d633a5e738
    resource: repo://apps/records/exemption_logs.py
  - id: openwiki-source-9cde8014bf351a86ed416256
    resource: repo://apps/records/migrations/0010_prevent_used_exemption_citation_rewrites.py
  - id: openwiki-source-1bb0c066521eb2fdc84b9e6d
    resource: repo://apps/records/migrations/0013_redaction_records_redaction_page_number_positive.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-3393990aa94241495aba679b
    resource: repo://apps/records/tests/test_deadlines_properties.py
  - id: openwiki-source-2cb628d61373aa38469b8386
    resource: repo://apps/records/tests/test_decision_batches.py
  - id: openwiki-source-d76fd15b8159182bd661cb19
    resource: repo://apps/records/tests/test_feature_audit_regressions.py
  - id: openwiki-source-0e01b138a9407a30a5648a20
    resource: repo://apps/records/tests/test_public_intake.py
  - id: openwiki-source-2ec205c58941db7b43afb1f9
    resource: repo://apps/records/triage.py
  - id: openwiki-source-dcaf88e74f4edde4b525f0b9
    resource: repo://docs/compliance-rules.md
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Compliance Rules and Statutory Guards

Compliance is the product. Deadline math, exemption handling, and the audit
trail are legal artifacts, enforced at the database level and by tests. The
thirteen non-negotiable rules are written in full in
[`docs/compliance-rules.md`](../../docs/compliance-rules.md), and
[`AGENTS.md`](../../AGENTS.md) carries a condensed but still operative statement of
every rule, including its guard names and prohibitions, so an agent working from
AGENTS.md alone meets the same limits. (The opening paragraph of
`docs/compliance-rules.md` still calls AGENTS.md a one-line index; the current
AGENTS.md text is the condensed form described here.) Rule numbers are stable and cited from code, tests, and ADRs; they are never renumbered. This page
explains which rule the code enforces, how, and which guard verifies it. The rules
apply to `public_records` matters unless a rule says otherwise, and every statutory
query, watchdog, or letter kind must state which matter kinds it applies to, as
[matter-kinds.md](matter-kinds.md) requires.

## The thirteen rules

| Rule | What it enforces | Verification anchor |
|---|---|---|
| 1 | Django owns compliance and its own transport edges: deadline math, request state, exemptions, redactions, intake, Gmail send and poll, and the audit trail live in this codebase; no external automation platform sits in a requester path. | Unit tests across `apps/`; [`docs/compliance-rules.md`](../../docs/compliance-rules.md) |
| 2 | Every status change goes through `services.transition()`, which writes the status event, handles clarification tolling, recomputes the deadline, and audit-logs. | `apps/records/services.py` `transition()` |
| 3 | Every redaction or withholding requires an `ExemptionCitation` foreign key; the RCW 42.56.210(3) exemption log is generated from those rows. | `Redaction.exemption` (non-null, `PROTECT`); `apps/records/exemption_logs.py` |
| 4 | `AuditLog` and `StatusEvent` are append-only, with no update or delete path. | `AppendOnlyModelMixin`, database triggers |
| 5 | Requester PII is minimized; intake requires only an email and a description. | `test_serializer_requires_only_email_and_description` |
| 6 | Only two automated requester-facing paths exist: the day-5 safety-net acknowledgment (`tasks.auto_acknowledge_safety_net`, switched by the in-app `AUTO_ACK_SAFETY_NET` setting) and the explicitly non-statutory submission receipt, which cannot set `initial_response_delivered`, change status, or satisfy the day-5 response. Estimate revisions and external-response attestations are human-only. The system may draft the interpretation-and-estimate letter and the informational scope letter (`SYSTEM_PREPARED_DRAFT_KINDS`), but a person approves and sends either one, and the clarification form of the scope letter remains a person's choice. | `test_compliance.test_no_automated_path_exists`, `receipt-ast-guard`, `scope-ast-guard`, `scope-letter-ast-guard`, `estimate-letter-ast-guard` |
| 7 | Footage is auto-held always and never auto-denied. Triage holds every camera at each named site, or district-wide when no site is named; a narrower-than-requested hold sends an URGENT scope notice, and a Records Officer may widen it through `triage.widen_preservation()`. Zero cameras at a named site goes to human adequate-search review, never "held". Camera exclusion is human-only with a reason. Release is automatic and runs only through `tasks.release_due_footage_preservations`. If Aware is unavailable or a hold stalls, the hold degrades to URGENT manual instructions, never to silence or expiry. | `apps/records/triage.py`, `test_only_the_release_task_lets_go_of_footage`, `test_no_automated_exclusion_path`, `test_no_automated_path_exists` |
| 8 | The system registry routes collection: each matching system opens a manual collection task, and urgent-hold systems also fire a preservation notice. | `RecordSystem`, `triage.route_to_systems` |
| 9 | `request.description` is never edited after intake; clarifications are new status events; two numbers for one request merge only through `services.merge_requests()`, which closes the duplicate as `CLOSED_DUPLICATE` and keeps the target's own deadline. | `test_request_description_cannot_change_after_intake`, `test_database_rejects_request_description_rewrite` |
| 10 | GUI and agent parity: every staff-UI outcome has an agent-accessible atomic REST primitive registered in `apps/api/capabilities.py` in the same change. Parity never weakens rules 6 or 7: estimate revisions, denials, and camera exclusions stay accountable-human handoffs. | `apps/api/capabilities.py`; AGENTS.md names `test_agent_capabilities` as the drift check, but no test of that name was found in the repository's test tree at this revision |
| 11 | Every integration fails closed and uses least privilege. `POST /api/public/requests/` is the sole anonymous operation (write-only, rate-limited, no PII echo). Shared stdio MCP holds only `records.read_staff_api`; hosted MCP exposes exactly five gated draft or proposal tools to attributed personal tokens. Unattended Vault actions are exactly two: automatic intent counts, which never hold, collect, or reach the requester, and, under `PRR_TRUST_SCOPE_MODE=auto`, the export of a finished automatic scoping session's final count. Web-form files are scan-gated `IntakeAttachment`s, never downloadable while pending. | `apps/api/tests/test_hosted_mcp.py` (`test_source_docs_do_not_describe_the_whole_mcp_surface_as_readonly`), `count-export-ast-guard`, `automatic-collection-ast-guard` |
| 12 | Google group authorization stays keyless and read-only: a group-reader service account with named-user membership lookups, no private key, no domain-wide delegation, no Vault-identity reuse, and no Groups Editor or Administrator role. A `DirectStaffRoleGrant` only adds roles, is audited, and never bypasses the last-admin guard. | [`docs/compliance-rules.md`](../../docs/compliance-rules.md) rule 12; `DirectStaffRoleGrantTests` in `apps/api/tests/test_staff_identity.py` |
| 13 | A case's `matter_kind` (`public_records`, `litigation_discovery`, or `ferpa_parent`) decides which law it answers to. It is fixed at intake, immutable in the ORM and the database, and cases governed by different law never merge. The RCW 42.56.520 clock and PRA letters are `public_records`-only. Any new statutory query, watchdog, report, or letter kind must name the kinds it applies to. | `test_matter_kinds.py`, [ADR 0004](../../docs/decisions/0004-matter-kinds.md) |

The rule text in `docs/compliance-rules.md` is authoritative. `AGENTS.md` must keep
each rule's operative prohibition. The hosted-MCP test
(`apps/api/tests/test_hosted_mcp.py`,
`test_source_docs_do_not_describe_the_whole_mcp_surface_as_readonly`) pins the
wording of rule 11 in the source documents. The human-only rule is guarded by
`test_no_automated_path_exists` in
[`apps/records/tests/test_compliance.py`](../../apps/records/tests/test_compliance.py).
After editing `AGENTS.md` or the rules document, run
`PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_hosted_mcp apps.records.tests.test_compliance --settings=config.test_settings`.

## Guarantee table

| Guarantee | Mechanism | Source |
|---|---|---|
| 5-business-day response clock (RCW 42.56.520) | WA holidays, district closures, after-hours rollover, counting from the day after receipt | [`deadlines.py`](../../apps/records/deadlines.py) |
| Single lifecycle path | All transitions via `services.transition()` | [`services.py`](../../apps/records/services.py) |
| Every redaction cites an exemption | `Redaction.exemption` is a non-nullable `PROTECT` foreign key | [`models.py`](../../apps/records/models.py) |
| Append-only audit and status history | No update or delete paths for `AuditLog`, `StatusEvent`, and other append-only models; database triggers | [`apps/audit/`](../../apps/audit/), [`apps/append_only.py`](../../apps/append_only.py) |
| Human-only statutory actions | AST-guarded tests over the letter and task modules | [`test_compliance.py`](../../apps/records/tests/test_compliance.py) |
| Footage: auto-hold always, auto-deny never | Triage holds cameras; denial drafts require a human | [`triage.py`](../../apps/records/triage.py) |
| Matter kind fixed at intake | ORM and database immutability | [`models.py`](../../apps/records/models.py), [matter-kinds.md](matter-kinds.md) |
| Requester PII minimized | Email and description required; name, phone, and address optional | [`intake.py`](../../apps/records/intake.py), [`public_views.py`](../../apps/records/public_views.py) |
| Intake attachments secured | Quarantine, content hash, ClamAV scan; clean downloads limited to Records Officers with short-lived URLs | [`attachments.py`](../../apps/records/attachments.py), [`intake_attachments.py`](../../apps/api/resources/intake_attachments.py) |
| Request text immutable | `description` is never edited after intake | [`services.py`](../../apps/records/services.py) |

## Status changes: `services.transition()`

Rule 2 makes `transition()` the only lifecycle path. It locks the request row,
refuses any move out of a closed status, and requires a timezone-aware timestamp.
For a transition out of `CLARIFICATION` on a `public_records` matter, it adds the
business days paused since the clarification to `tolled_business_days` and
recomputes the statutory due date (RCW 42.56.520(2)). It requires a confirmed
correspondence delivery for correspondence-driven statuses, and it requires a named
actor for closures other than denial. The one exception is the system closure
passed as `_system_closure_note`, which may only close a case as non-request (see
the [intake trust ladder](trust-ladder.md#automatic-intake-closure)). The function
then writes the `StatusEvent`, the audit row `request.status_changed`, and, on a
closing status, schedules footage release after commit.

## Deadline engine

Implements **RCW 42.56.520**: respond within five business days of receipt.
Applies to `public_records` matters only (`deadlines.py` and
`test_matter_kinds`).

### Business-day rules

Source: [`apps/records/deadlines.py`](../../apps/records/deadlines.py)

1. **WA state holidays** (RCW 1.16.050), computed through the `holidays` package for
   the year and the following year.
2. **District closures** read per computation from the app-managed `DISTRICT_HOLIDAYS`
   setting (see [configuration.md](../architecture/configuration.md)), so a closure an
   administrator adds changes the next deadline computed.
3. **After-hours rollover**: receipts at or after 17:00 Pacific, or on a non-business
   day, roll to the next business day. Wall-clock reads go through
   `timezone.localtime()`.
4. **Counting rule**: days are counted starting the day after receipt (RCW 1.12.040).

The FERPA access window is a separate computation. A `ferpa_parent` matter gets 45
calendar days (34 CFR 99.10(b)) with no weekend, holiday, rollover, or tolling
machinery, so that logic shares nothing with the RCW clock.

### Verification

Tests use real calendar dates. They cover holiday exclusions, leap years, and
close-of-business rollover. Deadline changes must keep those tests passing.
Do not change `TIME_ZONE`, since deadline math depends on it.

- `apps/records/tests/test_deadlines.py` holds the example-based cases with real
  WA dates.
- `apps/records/tests/test_deadlines_properties.py` states the same compliance as
  Hypothesis invariants. It patches `deadlines._district_closures`, runs on
  `SimpleTestCase` with no database, and is `derandomize=True` with 75 examples, so
  a failure reproduces on the same commit. Do not switch it to random seeding,
  because `FLAKY.md` quarantine decisions depend on a failure reproducing.
- Focused command:
  `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_deadlines apps.records.tests.test_deadlines_properties --settings=config.test_settings`.

### Next response due

The staff case list shows the next owed date, which may be an estimate,
a district target, a FERPA date, or nothing. The statutory clock is spent once
a first response is delivered. See
[requests.md](requests.md#next-response-due).

## Exemption taxonomy

Rule 3 makes the exemption citation a precondition of every withholding. Run
`manage.py seed_exemptions` to seed the RCW 42.56 and FERPA exemption categories.
Every `Redaction` requires a non-nullable `exemption` foreign key to an
`ExemptionCitation` with `on_delete=PROTECT`, so a citation in use cannot be deleted
out from under a redaction, and the RCW 42.56.210(3) withholding log is generated
from those rows. Exemption proposals from advisory AI must select an active citation
and still need a named human to accept them ([advisory-ai.md](advisory-ai.md)).

Staff maintain the taxonomy through `ExemptionViewSet` in
[`apps/api/resources/exemptions.py`](../../apps/api/resources/exemptions.py).
Records officers and administrators create and edit citations, and only
administrators delete one. A citation becomes legal evidence once any withheld item,
redaction, redaction proposal, or denial basis references it, and
`ExemptionCitation.is_in_use()` in `apps/records/models.py` reports that state. From
then on its meaning is frozen: the citation text, short name, description, and
second-review flag cannot change, and the row cannot be deleted. Deactivating a
citation (`active`) remains available and is audited, and changed wording requires a
replacement citation. The API serializer, the model `save()`, the queryset `update()`
path, each refuse the rewrite. A migration-created database trigger (`0010`) also refuses a
bare queryset rewrite when the citation is referenced by a withheld item, a redaction,
or a denial basis. Redaction proposals are covered by the model's `is_in_use()` check
but not by that trigger, so the layers overlap rather than each covering the whole rule. Focused tests in `apps/api/tests/test_exemptions.py`:
`test_used_citation_meaning_cannot_be_rewritten_through_api`,
`test_used_citation_meaning_cannot_be_rewritten_through_model_save`,
`test_database_rejects_bare_queryset_rewrite_of_used_citation`,
`test_used_withholding_citation_cannot_be_deleted_at_api_or_model_layer`, and
`test_active_state_change_remains_available_and_is_audited`.

## Human-only actions and AST guards

Rule 6 and the other human-only rules hold because certain statutory actions have no
automated caller. The test suite enforces this by parsing the source of the letter
and task modules for calls.

| Function or action | Guard | Reason |
|---|---|---|
| `letters.revise_estimate()` | AST check; requires a substantive reason; no background task may call it | Automated estimate revisions are a Yousoufian penalty aggravator |
| `triage.exclude_camera()` | AST check; human actor plus reason of at least 10 characters | A camera exclusion needs an accountable reason |
| `services.record_external_initial_response()` | AST-guarded in `test_compliance` | Records a first response sent outside this system; sends nothing |
| `scope_clarification` letter | `scope-ast-guard`; its clarification form tolls the clock | Choosing the form is a judgment with an accountable name on it |
| System-drafted scope letter | `test_a_system_scope_letter_is_drafted_never_sent_or_clock_stopping` (`scope-letter-ast-guard`); `create_system_scope_letter_draft` has no `form` argument | The system drafts only the informational form and never sends it. See [correspondence](correspondence.md#scope-conversation-letter) |
| Submission receipt | `receipt-ast-guard`; non-statutory; cannot set `initial_response_delivered` | Keeps the receipt from acting as a statutory response |
| Interpretation-and-estimate letter | `test_a_system_prepared_letter_is_drafted_never_sent` (`estimate-letter-ast-guard`); the system drafts it with no actor and never approves or queues it | A Records Officer approves and sends it. See [estimates](estimates.md) |
| Automatic Vault collection | `test_only_scoping_starts_an_automatic_collection` (`automatic-collection-ast-guard`); only `apps/records/scoping.py` may call `queue_automatic_vault_collection` | Rule 11: the unattended export has one door, a finished automatic scoping session under `PRR_TRUST_SCOPE_MODE=auto`. See [collection and Vault](collection-and-vault.md#iterative-scoping-from-intake-intent) |
| Vault count path | `test_a_vault_count_never_downloads_holds_collects_or_makes_records` (`count-export-ast-guard`); `apps/records/vault_counts.py` may not call download, hold, collection, or `RecordItem` paths, and `ensure_count_export` and `delete_export` have that module as their only caller | Rule 11: a Drive or Chat count-only export is read for its total and deleted, never downloaded or ingested. See [collection and Vault](collection-and-vault.md#count) |
| Decision batch approval and rejection | `decision_batches.approve` and `decision_batches.reject` answer token callers with a `human_approval_required` handoff before any object lookup; only a reviewer-role person in the staff application decides. Agents may only propose a batch | Rule 11 (#43): a proposal is append-only evidence, and a person decides it. See [agent parity](../architecture/agent-parity.md) |
| Automatic intake closure | `test_only_the_intake_trust_ladder_closes_a_case_without_a_person` (`intake-auto-close-ast-guard`); only `apps/records/intake_trust.py` calls `auto_close_non_request`, and only `services.transition()` receives `_system_closure_note`; the labels are `spam` and `non_request` | The one closure with no human actor, under trust-scope `auto`. See [trust ladder](trust-ladder.md#automatic-intake-closure) |

The main enforcement test is `test_no_automated_path_exists` in
[`apps/records/tests/test_compliance.py`](../../apps/records/tests/test_compliance.py).
It forbids background tasks from calling the estimate-revision, camera-exclusion,
closure, fee, FERPA-verification, and duplicate-folding entry points by name, and
it pins the receipt and scope-letter drafting paths to calls that cannot approve,
send, or change state. The same file holds the companion guards (`fee-ast-guard`,
`matter-kind-ast-guard`, and `case-title-ast-guard`) and the guards above for
unattended Vault actions and intake closure.

Staff and token actors reach `exclude-camera` through
`apps/api/handoffs.py`, which returns `human_approval_required` to token callers
before any object lookup. See [agent-parity.md](../architecture/agent-parity.md).

### The safety-net asymmetry

**The only automated statutory requester-facing letter is the day-5
acknowledgment safety net** (`tasks.auto_acknowledge_safety_net`). Its switch,
`AUTO_ACK_SAFETY_NET`, is an app-managed setting. An Application Admin changes
it with a written reason, and the change takes effect without a redeploy.
Turning it off means no automatic day-5 acknowledgment, and a late
acknowledgment is strict liability under RCW 42.56.520.

The task reads the switch with `raise_on_store_error=True`, so an unreadable settings
store fails the run instead of reading as "off": a silent skip on the due date would
be a late acknowledgment. It queues only for `public_records` requests that still
await a first response and whose due date has arrived, and it skips terminal statuses.
Queueing is not delivery. The request stays `RECEIVED`, `acknowledgment_sent_at` stays
empty, and no estimate is written until the provider's success callback applies the
legal effect.

Late acknowledgment is strict liability, so it may be automated. Automated
estimate-kicking is a penalty aggravator, so it may not be. Never invert this.
Estimate revisions always require a human. The system drafts two kinds of letter, the
interpretation-and-estimate letter and the informational scope letter, but it never approves or
sends either one. See [estimates](estimates.md#the-interpretation-letter) and
[correspondence](correspondence.md#scope-conversation-letter).

The safety net is the backstop. The officer-facing plan that sets out the
four-step acknowledgment ladder, and the states that decide when the net is
expected to act, are in [five-day initial response plan](initial-response.md).

## No-records closure evidence

A request may close as `closed_no_records` only after a human attests to a documented search.
The attestation is an `AdequateSearchAttestation` row, a legal artifact that the requester's
closure letter must match. `apps/correspondence/services.py` owns it:
`create_no_records_closure_draft` writes the evidence and its draft, and
`require_adequate_search_snapshot` revalidates the evidence whenever it is approved or
delivered. The attestation model is append-only like the other evidentiary models
(rule 4).

| Determination | What it asserts | Extra requirement |
|---|---|---|
| `no_responsive_records` | The search found no responsive record | Search evidence only |
| `outside_retention` | The records existed but are past their retention window | Retention reference and all four obvious-lead checks: incident hold, prior exports, email and drive copies, other copies |
| `not_maintained` | The request asks for information rather than an existing record, and the District does not maintain a record answering it | None beyond the search. The code cites WAC 44-14-04003(6) and calls this a no-record determination, not an exemption |

Creation refuses unless these hold, and the database repeats the key checks as constraints:

- The request is open and is not waiting on a clarification.
- Every collection task is complete, and no record is responsive or withheld. A record that is
  not yet reviewed also blocks it.
- The search completion timestamp is offset-aware and falls between receipt and now.
- The adequacy reason is 20 to 2000 characters, and the counsel approval reference is at least
  10 characters.

The evidence pins a digest of the collection-task state at attestation. If the search changes
afterward, the closure fails revalidation, and the officer must create a replacement attestation.
The old row is kept. The API limits the draft action to the Records Officer role and to session
users (`apps/api/resources/correspondence.py`).

```mermaid
flowchart TD
    A["Officer attests search evidence"] --> B["create_no_records_closure_draft: evidence row plus draft"]
    B --> C{"Approval revalidates snapshot"}
    C -->|"search unchanged"| D["Delivery confirmed"]
    C -->|"search changed"| E["Replacement attestation required"]
    D --> F["_require_confirmed_correspondence_delivery rechecks the snapshot"]
    F --> G["transition to closed_no_records, audit request.closed_no_records"]
```

Caption: the closure reaches `closed_no_records` only through confirmed delivery. A generic
status transition cannot bypass it (`test_generic_status_transition_cannot_bypass_delivered_search_closure`).

Focused tests are in `apps/correspondence/tests/test_no_records_closure.py`. Its
`test_creation_requires_officer_completed_tasks_counsel_and_detailed_steps`,
`test_out_of_retention_requires_expired_preservation_and_all_obvious_leads`, and
`test_confirmed_delivery_closes_as_no_records_not_denied_and_is_idempotent` cover the gates.
`test_changed_search_can_be_re_attested_without_rewriting_old_evidence` covers replacement, and
`test_not_maintained_determination_carries_the_wac_creation_language` covers that determination.
The no-records closure wording is versioned in `correspondence` templates
(see [requester correspondence](correspondence.md#template-registry)).

## Footage release windows

Rule 7 makes release automatic but limited to one task. `tasks.release_due_footage_preservations`
runs hourly and after every transition into a closed status, and it is the only caller of
`triage.release_preservation()`. The release time depends on the closure:

| Closure | Released |
| --- | --- |
| Fulfilled, withdrawn, duplicate, non-request | At closing (`closed_at`) |
| Denied, no records, abandoned | One year after closing (`PRA_SUIT_WINDOW`, RCW 42.56.550(6)) |

A request with no closing time is never released on a guess, and a reopened request
keeps its hold until it closes again. A request reopened after its release gets a
timeline entry telling staff to re-preserve by hand any footage it covers. Each release
runs in its own transaction, so one failure does not stop the rest. Release and
exclusion mark each bookmark `RELEASE_FAILED` until Aware confirms the delete, so a
refused delete or a crash stays retryable. The footage details are in
[footage.md](footage.md).

## Audit trail

Rule 4 has three layers: an application mixin, queryset guards, and database triggers.

- **`StatusEvent`**: immutable timeline entries, one per status change. Its model is
  `AppendOnlyModelMixin`, and migration `0013` adds database triggers that reject
  `UPDATE` and `DELETE` on `records_statusevent`.
- **`AuditLog`**: general audit log with no update or delete paths. The model uses
  `AppendOnlyModelMixin` and `AppendOnlyManager` from `apps/append_only.py`, which
  reject instance rewrites, deletion, queryset `update`, `bulk_update`, `update_conflicts`
  bulk creation, and queryset `delete`. Migration
  `apps/audit/migrations/0002_auditlog_append_only_trigger.py` adds a PostgreSQL trigger on
  `audit_auditlog` that rejects `UPDATE` and `DELETE`. The SQLite test schema gets only an
  update trigger, because its flush uses `DELETE`. `manage.py export_audit_log` streams the
  whole ledger as canonical JSON Lines, and the [application backup](../operations/backups.md)
  writes that export as its independent audit copy.
- **Staff read path.** `AuditLogViewSet` in `apps/api/resources/audit.py` is a
  `ReadOnlyModelViewSet` with `allowed_roles` of Records Officer and Admin. The Oversight
  screen (`frontend/src/pages/Audit.tsx`, route `/oversight/audit`) reads this endpoint and
  never writes to it. Results are newest first, with counted keyset pagination, and the
  `action` and `target` filters are case-insensitive contains matches while `since` filters
  by date. Write verbs are refused with 405, as `test_write_methods_rejected` checks in
  `apps/api/tests/test_audit.py`. Other focused tests there are `test_list_orders_newest_first`,
  `test_pagination_is_stable_when_new_rows_arrive_and_timestamps_tie`, and
  `test_filter_by_action_icontains`.
- **Actor and target tracking**: actions are logged with the actor, the target, and the
  client IP where one is known.
- **Corrections** are new append-only rows, not edits. This also applies to
  `CaseNote`, `InitialResponseAttestation`, and `FerpaIdentityVerification`.

## Penalty exposure

RCW 42.56.550 provides for attorney fees, a discretionary penalty of up to
$100 per day, and an agency burden of proving an estimate reasonable.
*Yousoufian v. Sims* (168 Wn.2d 444, 2010) treats unjustified fixed promises
and automated estimate-kicking as aggravators, and good-faith delays as
mitigators. The human-only guards and deadline watchdogs exist to limit this
exposure.

## Related concepts

- [requests.md](requests.md): request lifecycle and status transitions
- [matter-kinds.md](matter-kinds.md): which law a matter answers to
- [footage.md](footage.md): camera footage preservation-first policy
- [correspondence.md](correspondence.md): letter kinds and send gates
- [initial-response.md](initial-response.md): the five-day response plan
- [../operations/testing.md](../operations/testing.md): how the guards run in the suite
- [../architecture/overview.md](../architecture/overview.md): architecture
