---
type: Domain
title: Public Records Requests
description: Core domain model and lifecycle of a PSD401 Public Records Act request - matter-kind numbering, status values and their gates, the single transition gate, immutable descriptions, clarifications, reopen, merges, intake and triage routing, and the staff API.
tags: [domain, requests, lifecycle, data-model, merges]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-763e3df6e5bc8102980d976a
    resource: repo://apps/records/decision_batches.py
  - id: openwiki-source-be3aaba2b7c353a5d67e3660
    resource: repo://apps/records/intake.py
  - id: openwiki-source-4ded9ed8531d074befdd39ca
    resource: repo://apps/records/migrations/0011_recorditem_withholding_exemption_and_more.py
  - id: openwiki-source-1bb0c066521eb2fdc84b9e6d
    resource: repo://apps/records/migrations/0013_redaction_records_redaction_page_number_positive.py
  - id: openwiki-source-6fee38d65456e57a251bbf56
    resource: repo://apps/records/migrations/0046_matter_kinds.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-1d7dc8aea2105047a2b3f09c
    resource: repo://apps/records/public_views.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-abdcb9e909ccb61c9e33bfe2
    resource: repo://apps/records/stages.py
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Public Records Requests

A request (`PublicRecordsRequest`) is the central case record. Every status
change goes through `apps/records/services.transition()`, which writes the
append-only `StatusEvent`, applies clarification tolling (which recomputes the
statutory deadline when a `public_records` request leaves `clarification`), and
writes the audit row. Inside `services.py`, `reopen_request()` is
the one other function that assigns `status`, because `transition()` refuses to
leave a closed status and reopening is a separate, officer-only act. Code outside
`services.py` never assigns `status` directly. These invariants, and the append-only status history
they protect, are AGENTS.md rules 2, 4, and 9 (see
[compliance rules](../../docs/compliance-rules.md)). The matter kind that governs a
case is described in [matter-kinds.md](matter-kinds.md).

The staff stage rail in `apps/records/stages.py` (Intake, Scope, Collect, Review,
Redact, Release, Close) is a read-only navigation view derived from open work. It
is not a legal state and does not replace `RequestStatus`. Closure readiness
remains the authority on what blocks closing.

## Invariants

These rules are the load-bearing guarantees for request state. Each one is
enforced in code, not only by convention.

1. **Status changes go through `transition()` (AGENTS.md rule 2).** Nothing
   outside `apps/records/services.py` assigns `PublicRecordsRequest.status`. Inside
   that module, `transition()` and `reopen_request()` are the only writers. Both run
   under `select_for_update()`, and `reopen_request()` is the only route out of a
   closed status.
2. **Status history is append-only (AGENTS.md rule 4).** `StatusEvent` inherits
   `AppendOnlyModelMixin`, and migration `0013` installs database triggers that
   reject `UPDATE` and `DELETE` on `records_statusevent` on PostgreSQL and SQLite.
   Clarifications, reopens, and merges add events. None of them rewrites an earlier
   event, so a closure stays on the timeline after a reopen.
3. **The legal wording is immutable (AGENTS.md rule 9).** `request.description` is
   never edited after intake, and `matter_kind` is fixed at intake too. Clarifications
   are new `StatusEvent` rows. Two numbers for one request merge only through
   `services.merge_requests()`. The ORM save path, the queryset `update()` and
   `bulk_update()` guards, and the database triggers all enforce this (see
   [Immutability and merges](#immutability-and-merges)).

## Numbering

Format: `<prefix>-YYYY-NNNN`. The prefix comes from the matter kind:
`PRR` for `public_records`, `LIT` for `litigation_discovery`, and `FER` for
`ferpa_parent`. Each prefix has an independent per-year sequence, so a number
never looks like a public records request outside the system. See
`PublicRecordsRequest._next_number()` in `apps/records/models.py`.

## Status values

`RequestStatus` in `apps/records/models.py` defines the values below.

| Status | Meaning | Gate |
|---|---|---|
| `received` | Request recorded, no first response yet | Running clock |
| `acknowledged` | First response delivered | Correspondence-driven: needs a confirmed delivery |
| `clarification` | Clarification requested; clock tolls | Correspondence-driven; exit needs evidence |
| `gathering` | Records being collected | |
| `review` | Review and redaction | |
| `installment` | Producing installments | |
| `fulfilled` | Complete response delivered | Closed |
| `denied` | Fully exempt denial | Closed; correspondence-driven |
| `closed_withdrawn`, `closed_abandoned` | Closed without fulfillment | Closed |
| `closed_non_request` | Not a records request (email intake only) | Closed; dedicated closure verifies retained intake evidence |
| `closed_no_records` | No responsive records | Closed; correspondence-driven |
| `closed_duplicate` | Merged into another case | Closed; reached only through `services.merge_requests()` |

`CLOSED_STATUSES` in `apps/records/services.py` is the closed set. A reopened
request may land only in `received`, `gathering`, `review`, or `installment`
(`REOPENABLE_TARGET_STATUSES`), never in a status that asserts a delivery that
did not happen.

```mermaid
stateDiagram-v2
    [*] --> received
    received --> acknowledged: delivered acknowledgment
    acknowledged --> clarification: delivered clarification
    clarification --> gathering: clarification resolved
    gathering --> review
    review --> installment
    installment --> fulfilled
    fulfilled --> [*]
```

Caption: the typical forward path of `RequestStatus`. The code enforces additional
gates in `transition()`, and this diagram does not draw every allowed edge. Any open
status may move to a closed status through its own gated workflow, and
`reopen_request()` returns a closed case only to `received`, `gathering`, `review`,
or `installment`.

## The transition gate

**Never write `status` directly.** `transition()` runs under
`select_for_update()` and:

1. Refuses to leave a closed status (`ClosedRequestTransition`) and validates the
   destination status.
2. Requires a confirmed delivery for correspondence-driven targets (`acknowledged`,
   `clarification`, `denied`, `closed_no_records`). The matching outbound
   correspondence must be `SENT` with a successful delivery attempt and must not
   already have a resulting `StatusEvent`. An `acknowledged` transition must also
   match the persisted `acknowledgment_sent_at` timestamp. Leaving `clarification`
   requires clarification-exit evidence from one of the dedicated workflows.
3. Requires an authorized actor and a substantive reason (at least ten characters)
   for a terminal closure. Withdrawal and abandonment accept any workflow staff
   member; the other closures require a Records Officer. A denial skips this
   actor check inside `transition()`; its authority comes from the approved denial
   correspondence and the API human-only handoff.
4. Refuses while an outbound delivery is unresolved: any unsent or unreconciled
   delivery blocks a closure, and any unresolved requester-lifecycle delivery
   blocks a non-closing change.
5. Writes `StatusEvent` (with any `correspondence_effect`), applies tolling
   (recomputing `statutory_response_due` only when leaving `clarification` on a
   `public_records` request), audits `request.status_changed`, and schedules work-queue
   reconciliation. Entering `clarification` also creates a `ClarificationCycle`.

`transition_manually()` is the administrative path for the Records Officer. It
requires a current Records Officer and refuses:

- `closed_non_request` (use the dedicated email closure),
- `closed_duplicate` (use the merge workflow), and
- acknowledgment, clarification, denial, and no-records closure targets, which exist only
  after a requester message has confirmed delivery (`CORRESPONDENCE_DRIVEN_STATUSES`).

While a request is in `clarification`, `transition_manually()` only allows the
cancelling closures (`closed_withdrawn`, `closed_abandoned`, `closed_non_request`,
`closed_duplicate`), which go through `close_open_clarification()`. Any other exit
raises `ClarificationResolutionRequired`.

## Next response due

`apps/records/response_due.py` answers "what is this case answerable by next",
which is not always a statutory obligation. The statutory clock is spent once a
first response is delivered, so a case list must not keep showing it afterward.

| Matter kind | Situation | Basis |
|---|---|---|
| `public_records` | No first response yet | `statutory` (RCW 42.56.520, five business days) |
| `public_records` | Responded, estimate recorded | `estimate` |
| `public_records` | Responded, no estimate | `district_target` (60 calendar days, a working target and not law) |
| `ferpa_parent` | Always | `ferpa` (45 calendar days, 34 CFR 99.10(b)) |
| `litigation_discovery` | Always | None |
| Any kind | Closed or terminal | None |

`next_response_due()` and `annotate_next_response_due()` produce this value. Only the
human-set `estimated_completion` feeds the `estimate` basis. The `RecordsEstimate` rows
from the [estimate engine](estimates.md) are evidence and do not set it.
The day-5 safety net, the watchdogs, and JLARC still use the statutory fields,
not this one. The step-by-step state of the first response (drafted, approved,
queued, delivered) is a separate read model, described in
[five-day initial response plan](initial-response.md).

## Deadline engine

`apps/records/deadlines.py` implements **RCW 42.56.520**: respond within five
business days of receipt.

- The WA holiday calendar includes Juneteenth. District closures are configurable.
- After-hours receipts roll over to the next business day.
- Counting starts the day after receipt (RCW 1.12.040).
- Clarification tolls the clock. When a `public_records` request leaves
  `clarification`, `transition()` counts the business days between the most recent
  `clarification` `StatusEvent` and the transition, adds them to
  `tolled_business_days`, and recomputes `statutory_response_due` from `received_at`
  plus the accumulated tolling.
- `ferpa_access_due()` is calendar-day arithmetic with no holiday or tolling
  logic. It is used only for `ferpa_parent` matters.
- Timezone is `America/Los_Angeles`. Deadline changes need tests with real
  calendar dates, such as `apps/records/tests/test_deadlines.py`.

## Data model

| Model | Role |
|---|---|
| `PublicRecordsRequest` | Central case record. Carries `matter_kind`, `description` (immutable after intake), `statutory_response_due`, `ferpa_access_due`, `assigned_officer`, `tolled_business_days`, and `merged_into` |
| `Requester` | Minimal PII: email required; name, phone, and address optional |
| `StatusEvent` | Append-only lifecycle timeline |
| `CollectionTask`, `VaultCountRun`, `VaultIngestRun` | Collection work and Vault provenance; see [collection-and-vault.md](collection-and-vault.md) |
| `RecordItem`, `Redaction`, `ExemptionCitation` | Review items and exemption-backed redactions |
| `FootagePreservation`, `CameraHold` | Camera footage holds; see [footage.md](footage.md) |
| `Installment`, `FeeAssessment`, `FeePayment` | Production and fee records |
| `InitialResponseAttestation` | Append-only record of a first response sent outside this system |
| `FerpaIdentityVerification` | Append-only FERPA identity record, one per case |
| `CaseNote` | Append-only internal staff note; see [case-workspace.md](case-workspace.md) |
| `IntakeAttachment` | Requester file in quarantine with ClamAV status |
| `EstimateRevision` | Estimate change audit |

Work-ownership state (who owns the next action) lives in `apps/work_queue`, not
on the request. See [work-queue.md](work-queue.md).

## Intake and triage

### Public intake

`POST /api/public/requests/` (`PublicIntakeView` in `apps/records/public_views.py`)
is the only anonymous write endpoint and exposes no read surface. It accepts JSON,
multipart, or form data. `PublicIntakeSerializer` in
[`apps/records/public_serializers.py`](../../apps/records/public_serializers.py) defines the
accepted fields: only an email address is required, name, phone, address, and company are
optional, the `website` honeypot and file attachments are write-only, and the description
is capped at 100,000 characters. Before a submission is accepted, the browser must hold the
CSRF cookie and a signed, HTTP-only form token issued by `GET /request`
(`apps/records/public_tokens.py`). The token's purpose is to show that the form was
loaded from the site and was not submitted too quickly. A missing, invalid, expired,
or too-fast token and a filled honeypot field all receive the same generic `400`
body, and only the server log records which check failed.

Two rate ceilings sit in front of intake, one per client address and one global,
implemented by `PublicIntakePerIpThrottle` and `PublicIntakeGlobalThrottle` in
`apps/records/throttles.py`. Their limits are runtime settings (see
[configuration](../architecture/configuration.md)).

Submissions are idempotent per form. The form token's digest is the key of a
`PublicIntakeSubmission` receipt, and the receipt stores a digest of the canonical
payload:

| Situation | Response |
|---|---|
| First accepted submission | `201` with the request number |
| Identical replay of a completed submission | `200` with the same number |
| Same form, different content | `409` |
| Original still processing | `409` with `Retry-After` |
| Original failed | `503`, with the number when a request was already linked |

Only public records requests may arrive through the public form or the intake
mailbox (`apps/records/intake.py`). Intake then runs through the canonical
`submit_intake` pipeline with `Channel.PORTAL`. Every intake creates a new
`Requester` row from the contact details submitted with that request; an existing
requester row is never mutated. When the intake-classification switch is on,
`submit_intake` also defers a suggested label for the new case until after the
write commits. The label is advisory and changes nothing about the case, except that a
`spam` or `non_request` label in its `auto` trust mode can close an email-created case
automatically; see [advisory AI](advisory-ai.md) and
[automatic intake closure](trust-ladder.md#automatic-intake-closure).

```mermaid
sequenceDiagram
    participant B as Browser
    participant V as PublicIntakeView
    participant T as public_tokens and throttles
    participant R as PublicIntakeSubmission
    participant S as submit_intake
    B->>V: GET /request (CSRF and signed form cookies)
    B->>V: POST submission
    V->>T: honeypot, token age, rate ceilings
    V->>R: find or create receipt by token digest
    V->>S: canonical intake (idempotency key = token digest)
    S-->>V: request number
    V-->>B: 201 (or 200 on exact replay)
```

Caption: a public submission passes the abuse checks, then becomes one idempotent
canonical intake. The anonymous caller never receives a read capability.

Focused tests for this surface are in `apps/records/tests/test_public_intake.py`:
`test_request_page_issues_csrf_and_http_only_signed_form_cookies`,
`test_honeypot_fast_and_expired_rejections_are_indistinguishable_but_logged`,
`test_per_ip_throttle_enforces_its_configured_limit`, and
`test_replaying_the_same_form_creates_exactly_one_legal_request`. Run
`PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_public_intake --settings=config.test_settings`.

A receipt stuck in processing after an intake crash is closed by an operator with
`manage.py recover_stale_intake <receipt_id>`. The command requires `--operator`, a
`--reason`, and `--confirm` (that the intake process is no longer running). An
unlinked receipt also needs `--confirm-unlinked`. It only marks the receipt failed; it
never creates or retries a legal request.

### Triage routing

`apps/records/triage.py` routes each request:

1. `route_to_systems()` matches the description against `RecordSystem.triage_keywords`.
2. One manual `CollectionTask` is created per matching system.
3. `urgent_hold` systems trigger an immediate preservation email.
4. Camera-footage requests trigger `triage_footage()`, which holds cameras under
   [footage.md](footage.md).

## Staff API

Routes are registered in `apps/api/resources/requests.py` (`RequestsViewSet`,
basename `staff-request`) and are scoped by case role.

| Endpoint | Purpose |
|---|---|
| `GET /api/staff/requests/` | List requests with filters and sorting |
| `POST /api/staff/requests/intake/` | Log a phone, mail, or in-person request through `submit_intake()`; idempotent per acting user and key (see below); `intake_clerk` or Records Officer |
| `GET /api/staff/requests/<number>/` | Detail and timeline |
| `GET /api/staff/requests/<number>/workspace-summary/` | Case workspace read model |
| `GET /api/staff/requests/<number>/closure-readiness/` | Closure checks |
| `POST /api/staff/requests/<number>/transition/` | Administrative status transition (`transition_manually()`); Records Officer, refuses the closures and correspondence-driven statuses listed above |
| `POST /api/staff/requests/<number>/close/` | Close as withdrawn or abandoned with a reason (`close_case()`); any workflow staff member |
| `POST /api/staff/requests/<number>/close-non-request/` | Close an email-created case as not a records request (`close_email_non_request()`); Records Officer, a human-only handoff for token callers |
| `POST /api/staff/requests/<number>/merge/` | Merge this duplicate into a `target_number` case of record with a reason (`merge_requests()`); Records Officer, a human-only handoff for token callers, see [merges](#immutability-and-merges) |
| `POST /api/staff/requests/<number>/reopen/` | Reopen a closed case to an active working status with a named Records Officer and a reason (`reopen_request()`), see [reopen](#reopen) |
| `POST /api/staff/requests/<number>/external-initial-response/` | Record a first response sent outside this system (`record_external_initial_response()`); Records Officer, human-only |
| `POST /api/staff/requests/<number>/ferpa-identity-verification/` | Record that a named Records Officer verified a FERPA requester's identity (34 CFR 99.10); human-only, discloses nothing |
| `POST /api/staff/requests/<number>/inbox-handled/` | Mark every open requester-email Inbox row on the case handled by the acting Records Officer |
| `GET` and `POST /api/staff/requests/<number>/notes/` | Read or append internal case notes (`add_case_note()`); every workflow role, never sent to the requester |
| `PATCH /api/staff/requests/<number>/` | Assign or clear the case owner (`assigned_officer`); see [accountability corrections](#accountability-corrections) |
| `POST /api/staff/requests/<number>/correct-requester/` | Correct the requester identity of a forwarded submission; see [accountability corrections](#accountability-corrections) |

`POST /api/staff/requests/intake/` (`RequestsViewSet.intake`) is the staff channel for
phone, mail, and in-person requests. It runs the same `submit_intake()` pipeline with the
officer's chosen `matter_kind`, so this staff route is where a `litigation_discovery` or
`ferpa_parent` matter is opened (`submit_intake()` refuses those kinds from the portal and
email channels). Its `StaffIntakeSubmission` receipt is keyed by acting user and
idempotency key and stores a digest of the canonical payload, so a replay returns the same
`200` number, a changed payload returns `409`, and a crashed or failed intake returns `503`
without retrying the legal write.

Estimate revisions are drafted through
`POST /api/staff/correspondence/drafts/estimate-revision/`. Only a confirmed
delivery applies the estimate to the request. See
[correspondence.md](correspondence.md). Action-level behavior and the human
handoffs are in [agent-parity.md](../architecture/agent-parity.md).

## Immutability and merges

### Description and status events

`request.description` is never edited after intake. It is the legal record of
what was asked, and no code path rewrites it. The rule is enforced in several
layers:

- `PublicRecordsRequest.save()` refuses a changed `description` (or `matter_kind`)
  on an existing row, and the queryset's `update()` and `bulk_update()` refuse
  those fields in bulk.
- Migration `0011_recorditem_withholding_exemption_and_more` installs the database
  trigger `records_prevent_request_description_rewrite` on PostgreSQL and SQLite,
  so the rule holds even when the ORM is bypassed.
- `matter_kind` is likewise fixed at intake. Migration `0046_matter_kinds` adds the
  `records_prevent_request_matter_kind_rewrite` database trigger next to the description
  trigger, which it re-arms because the SQLite table rebuild drops triggers. A
  miscategorised case is closed with a
  reason and a new case of the correct kind is opened.

Clarifications are recorded as new `StatusEvent` rows. `StatusEvent` is append-only
through `AppendOnlyModelMixin` and a database trigger (migration `0013`). A
clarification opens a `clarification` event with a `ClarificationCycle`. A response
is recorded on the cycle. The cycle is resolved only by a Records Officer through
`resolve_clarification_cycle()`, which writes a `gathering` event whose note reads
`Clarification resolved: <notes>`. Receiving a response never resolves the cycle.

### Clarification exits

Leaving `clarification` is allowed only through two dedicated workflows that
create unexported `_ClarificationExitEvidence`:

- **Resolution**: a Records Officer resolves a cycle that has a received response
  and substantive notes, and the request moves to `gathering`.
- **Cancellation**: `close_open_clarification()` closes the request as withdrawn,
  abandoned, non-request, or duplicate, cancels the open cycle, and fabricates no
  response.

Any other exit raises `ClarificationResolutionRequired`.

### Merges

Two numbers for one matter are resolved only by `services.merge_requests()`. It has
two entry points:

- `POST /api/staff/requests/<number>/merge/`, which is a human-only handoff for token
  callers and requires a Records Officer in the staff session.
- An approved `duplicate_of` [decision batch](decision-batches.md). An agent proposes
  the `intake_label` batch, and a person approves it; `decision_batches.py` then calls
  `merge_requests(batch.request, target, ...)`.

`merge_requests()` requires a substantive reason and then:

- refuses a self-merge, a merge across different matter kinds, a closed source or
  target, and a target that was itself merged;
- rematches each matched inbound receipt on the source to the target through
  `rematch_inbound_receipt()`. Receipts whose delivery-status evidence or resolved
  clarification responses are bound to the source's own outbound messages stay on the
  source and are reported as unmoved;
- closes the source as `closed_duplicate` with `merged_into` set, through
  `close_open_clarification()` if the source was in `clarification` and through
  `transition()` otherwise;
- writes a `StatusEvent` on the target (`Merged <source> into this case: <reason>`)
  and a `request.merged` audit entry.

The target keeps its own `received_at` and deadline. Merging never invents or erases
a statutory clock. `reopen_request()` refuses a merged duplicate and points to the
case of record.

Focused tests: `apps/records/tests/test_merge_requests.py` covers the requester-email move,
the refusal of a closed or self-merge, and that a merged duplicate cannot be reopened
(`test_a_merged_duplicate_cannot_be_reopened`). `apps/records/tests/test_reopen_request.py`
covers reopening with a substantive reason, officer-only reopen, the rule that reopening
cannot fabricate a delivered state, that reopening does not restart the statutory clock, and
that no background task may reopen a request (`test_no_background_task_may_reopen_a_request`).
Run `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_merge_requests apps.records.tests.test_reopen_request --settings=config.test_settings`.

### Reopen

`reopen_request()` requires a current Records Officer and a substantive reason. It
lands only in `REOPENABLE_TARGET_STATUSES`, clears `closed_at` on the live row, and
leaves the closing `StatusEvent` in place. It starts no new five-day clock, sends no
requester correspondence, and writes a `StatusEvent` plus a `request.reopened` audit
entry. If a footage hold was released at closing, it also writes a timeline note that
the hold is not restored.

## Accountability corrections

Two officer-only writes keep who-is-accountable correct without rewriting history.
Both are human decisions. In the capability registry, case-owner assignment is
`requests.assign_owner` (moderate risk) and identity correction is
`requests.correct_requester` (`human_confirmation`, high risk); see
[agent parity](../architecture/agent-parity.md).

### Case owner

The case owner (`assigned_officer`) is the Records Officer accountable for a case. It is
separate from legal status and from work-item assignment, which lives in
[work queue](work-queue.md).

`services.assign_request_owner()` in `apps/records/services.py` is the only write path,
reached through `PATCH /api/staff/requests/<number>/`. Under lock it:

- re-checks that the actor is a current, active Records Officer, and that a new owner is
  one too (or clears the owner);
- returns unchanged when the owner is already the target, so a retry is a no-op;
- writes `request.owner_changed` with the previous and new owner in the same transaction.

It creates no `StatusEvent`, moves no clock, and sends nothing.

The assignee picker reads `GET /api/staff/staff-users/`, served by `StaffUserChoiceViewSet` in
`apps/api/resources/staff_users.py`. It is restricted to Records Officers, lists only active
staff, takes an optional `role` filter, and returns only the user id, username, and display
name, so the picker never exposes contact details. Focused tests:
`apps/api/tests/test_workflow_choices.py` and `apps/api/tests/test_case_workspace.py`
(the `role=records_officer` case).

### Requester identity

A forwarded submission, such as a district intake mailbox relaying an email or a staff
member entering a phone call, can record the forwarder as the requester. Every statutory
notice then addresses the wrong person, and the five-day response is strict liability
(RCW 42.56.520). A plain email that reaches the intake mailbox as a forward is the
exception: its case opens under the original sender and sent date, as described in
[correspondence](correspondence.md#inbound). `services.correct_requester_identity()`
corrects the identity when intake records the wrong one:

- It requires a current Records Officer, a written reason of at least ten characters, a
  non-blank name, and a valid email. It refuses an identity identical to the current one.
- It never edits the submitted `Requester` row. It creates a new row, carries the contact
  record forward (phone, mailing address, city, state, postal code, company), and repoints
  the request. `request.description` stays as intake received it.
- It resets no statutory state. A delivered acknowledgment keeps its delivery date.
- It calls `refresh_drafts_for_requester_correction()` in
  [correspondence](correspondence.md) for unsent outbound messages addressed to the
  superseded requester. Sent messages are never touched. Versioned legal templates are
  re-rendered; hand-authored bodies are repointed but flagged for a human read; an
  approved-but-unsent message is cancelled; and a message a worker has already claimed is
  reported rather than recalled.
- It writes `request.requester_corrected` with the before and after identities, and each
  affected message gets its own correspondence audit entry.

The endpoint is `POST /api/staff/requests/<number>/correct-requester/`. A refused identity
or reason returns `invalid_requester_correction` (400), and a non-officer returns
`records_officer_required` (403).

### Invariants and tests

- Only a current Records Officer may change the owner or correct the requester. Agents
  may not. Tests: `apps/records/tests/test_case_owner.py` (for example
  `test_reassign_and_clear_append_exact_evidence_without_legal_side_effects`,
  `test_current_actor_and_target_authority_are_rechecked_under_lock`), and
  `test_patch_rejects_a_case_owner_without_current_officer_authority` in
  `apps/api/tests/test_requests.py`.
- Submitted intake rows and the legal description are immutable.
  `apps/records/tests/test_requester_correction.py` covers this with
  `test_the_submitted_requester_row_is_left_untouched` and
  `test_the_legal_description_is_untouched`.
- Sent correspondence is never rewritten. The same file covers the draft, cancel, and
  recall branches with `test_the_open_draft_is_addressed_to_the_corrected_email`,
  `test_an_approved_but_unsent_message_is_cancelled`, and
  `test_a_message_already_in_delivery_is_reported_not_recalled`. The HTTP contract is in
  `apps/api/tests/test_requester_correction_api.py`.

Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_case_owner apps.records.tests.test_requester_correction apps.api.tests.test_requester_correction_api --settings=config.test_settings`.

## Related concepts

- [matter-kinds.md](matter-kinds.md): which law a case answers to
- [compliance.md](compliance.md): deadline engine details, exemption taxonomy, human-only guards
- [case-workspace.md](case-workspace.md): staff workspace surfaces built on these records
- [work-queue.md](work-queue.md): next-action ownership, separate from legal status
- [../architecture/overview.md](../architecture/overview.md): system architecture
