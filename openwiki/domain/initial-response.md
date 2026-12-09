---
type: Domain
title: Five-Day Initial Response Plan
description: The RCW 42.56.520 initial-response plan for each public records request - the Washington business-day deadline and its Pacific-time rules, clarification tolling, the four-step ladder, the plan states derived on read, the terminal and merged cases, and the day-5 safety net gated by AUTO_ACK_SAFETY_NET.
tags: [domain, initial-response, rcw-42-56, safety-net, deadlines]
openwiki:
  roles: [domain, architecture]
  change_kinds: [statutory-clock, initial-response-state]
  source_paths: [apps/api/resources/requests.py, apps/records/models.py, apps/records/tasks.py, apps/records/deadlines.py, apps/records/response_due.py, apps/correspondence/services.py, frontend/src/statutory.ts, config/celery.py]
  symbols: [compute_initial_response_plan, initial_response_plan, initial_response_guidance, INITIAL_RESPONSE_STEPS, _INITIAL_RESPONSE_GUIDANCE, initial_response_delivered, awaiting_initial_response, auto_acknowledge_safety_net, queue_automated_acknowledgment, outstandingStatutoryStep, statutory_response_due, add_business_days, effective_receipt_date]
  test_paths: [apps/api/tests/test_requests.py, apps/records/tests/test_migrated_case_status_audit.py, apps/records/tests/test_compliance.py, apps/api/tests/test_officer_receipt_and_templates.py, apps/records/tests/test_external_initial_response.py, apps/records/tests/test_deadlines.py, apps/records/tests/test_deadlines_properties.py, frontend/src/pages/CorrespondencePanel.test.tsx, frontend/src/pages/RequestDetail.test.tsx]
  invariants:
    - "A draft, an approval, and a queued message never satisfy the five-day response; only the delivered state does."
    - "Delivered is true when an acknowledgment was sent, a legacy or externally recorded first response exists, or an acknowledged or clarification status event exists."
    - "A closed request with no first response on record reports terminal_unverified and never renders as a finished ladder."
    - "Non-RCW 42.56 matters report not_applicable and owe no initial-response step."
    - "The plan is computed on read and writes nothing; queueing a safety-net acknowledgment is not delivery."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_requests apps.records.tests.test_migrated_case_status_audit --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-07T08:18:29.136Z
sources:
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-682f11d617421566e93c2aa0
    resource: repo://apps/correspondence/services.py
  - id: openwiki-source-c088ae5f8a5c945721124905
    resource: repo://apps/records/deadlines.py
  - id: openwiki-source-be3aaba2b7c353a5d67e3660
    resource: repo://apps/records/intake.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-5502667f4dfaccb754cd7d0a
    resource: repo://apps/records/response_due.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
  - id: openwiki-source-dcaf88e74f4edde4b525f0b9
    resource: repo://docs/compliance-rules.md
  - id: openwiki-source-1c5a2f93ad9b31f193713ee7
    resource: repo://frontend/src/statutory.ts
generated: { by: "openwiki/0.9.0", at: "2026-12-07T08:18:29.136Z" }
---

# Five-Day Initial Response Plan

Every public records request owes a first response within five business days of receipt
(RCW 42.56.520). The business-day count follows the Washington calendar and is evaluated in
America/Los_Angeles time (see [the deadline the plan reads](#the-deadline-the-plan-reads)).
The system does not store that obligation as a status. It derives an **initial-response
plan** on each read: a state, a due date, a next action for the officer, and an ordered
four-step ladder. The same plan drives the case header, the Messages tracker, the Inbox rows,
and the request detail. Deadline arithmetic in general lives in
[requests](requests.md#next-response-due) and [compliance](compliance.md#deadline-engine).
This page covers the initial-response plan and the statutory deadline it reads.

## The deadline the plan reads

`statutory_response_due()` in [`apps/records/deadlines.py`](../../apps/records/deadlines.py)
computes the RCW 42.56.520 due date. Its module docstring is the reference for the rules below.

- **Business day.** Monday through Friday, excluding Washington state holidays (RCW 1.16.050,
  supplied by the `holidays` package) and the district's closure days. The closure days come
  from the `DISTRICT_HOLIDAYS` setting and are read on every computation, so a closure an
  administrator adds changes the next deadline computed.
- **Receipt.** A request received at or after close of business (17:00 by default) or on a
  non-business day is treated as received the next business day. The docstring records this as
  agency practice to be confirmed with counsel and adopted in the PRA policy.
- **Counting.** Counting starts the day after the effective receipt date (RCW 1.12.040 as cited
  in the docstring). The due date is the fifth business day after that, plus any tolled business
  days.
- **Time zone.** Stored datetimes are UTC-aware. Close of business and the calendar day are
  wall-clock concepts in America/Los_Angeles (the project `TIME_ZONE`), so the engine converts
  with `timezone.localtime()` before it reads the hour or the date. The safety net and the
  watchdog compare the stored date with `timezone.localdate()`, which is also Pacific.
- **Creation.** The `compute_statutory_deadline` task sets the due date after intake creates a
  `public_records` request and writes a status event that records it. Other matter kinds never
  acquire this clock.
- **Clarification tolling.** When a request leaves `CLARIFICATION`, `services.transition()` in
  [`apps/records/services.py`](../../apps/records/services.py) adds the business days paused
  since the last clarification event to `tolled_business_days` and recomputes the due date.
  Only a `public_records` request is tolled. Tolling is the only way the due date moves after
  intake.
- **Other clocks.** A FERPA parent or eligible-student access request uses 45 calendar days
  (34 CFR 99.10(b)) and shares none of this machinery: no business-day, holiday, close-of-business,
  or tolling rules. A litigation matter has no such clock.

Changing any of these rules changes the statutory clock. Treat it as a compliance change.

## The four-step ladder

`INITIAL_RESPONSE_STEPS` in [`apps/api/resources/requests.py`](../../apps/api/resources/requests.py)
lists the steps: prepare the acknowledgment draft, the Records Officer approves the exact
wording, queue it for delivery, and the mail provider confirms delivery. The module comment
states the rule: nothing before the last step satisfies RCW 42.56.520.
`_INITIAL_RESPONSE_GUIDANCE` maps each plan state to the index of the current step and the
officer's next action. `initial_response_guidance()` turns that into `done`, `current`, and
`pending` per step. A state index equal to the step count means every step is complete.
A state index of `-1` means no step is done and none can be taken, which is how
`terminal_unverified`, `merged`, and `not_applicable` render. They never look finished.

## How the state is decided

`compute_initial_response_plan()` in the same module decides the state. Its branches run in
this order, and the first match wins:

```mermaid
flowchart TD
    A[Plan for a request] --> B{matter_kind is public_records?}
    B -->|no| NA[not_applicable]
    B -->|yes| C{initial_response_delivered?}
    C -->|yes| DEL[delivered]
    C -->|no| D{status CLOSED_DUPLICATE?}
    D -->|yes| MER[merged]
    D -->|no| E{status CLOSED_NON_REQUEST?}
    E -->|yes| TEX[terminal_excluded]
    E -->|no| F{status closed without a response?}
    F -->|yes| TUN[terminal_unverified]
    F -->|no| G{latest outbound acknowledgment?}
    G -->|automated, switches off, approved or queued or failed| AB[automatic_blocked]
    G -->|draft| HD[human_draft]
    G -->|approved| AN[approved_not_queued]
    G -->|queued, delivery in flight| Q[queued]
    G -->|failed or cancelled or delivery failed| AR[attention_required]
    G -->|none| H{statutory_response_due set?}
    H -->|no| DC[deadline_calculating]
    H -->|yes, automatic switch off| MR[manual_required]
    H -->|yes, due date after today| SC[scheduled]
    H -->|yes, due today or past| DS[due_for_safety_net]
```

Caption: the branch order matters. A closed case with no response on record is caught
before any acknowledgment branch, and a delivered response wins over every closed status.
"Automatic switches off" means the effective automatic check is off: the `AUTO_ACK_SAFETY_NET`
switch and the automated-outbound gate both have to be on (see below).

Delivery evidence comes from four places, and any one of them makes the response delivered:
the request's `acknowledgment_sent_at`, a legacy NextRequest import
(`legacy_initial_response_at`), an `InitialResponseAttestation` recorded through
`record_external_initial_response()` in [`apps/records/services.py`](../../apps/records/services.py),
or an `ACKNOWLEDGED` or `CLARIFICATION` status event. The property
`initial_response_delivered` in [`apps/records/models.py`](../../apps/records/models.py)
reads them. `acknowledgment_sent_at` is set by `record_acknowledgment()` only after a
correspondence delivery is confirmed by the provider, and the `ACKNOWLEDGED` transition must
match that persisted timestamp. Attestations for cases answered in a prior system can also be
recorded in bulk by the `attest_external_initial_responses` command, which calls the same
service once per case ([NextRequest migration](nextrequest-migration.md#companion-imports)).
The inverse query, `awaiting_initial_response()`, is the same predicate that the
safety-net worker selects on.

## The day-5 safety net

`auto_acknowledge_safety_net` in [`apps/records/tasks.py`](../../apps/records/tasks.py) is
scheduled hourly at :30 in `config/celery.py`, offset from the watchdog. On each run:

1. It reads `AUTO_ACK_SAFETY_NET` with `raise_on_store_error=True`. If the switch is off, the
   run returns without queuing anything. If the settings store cannot be read, the run fails
   visibly and the next hourly tick retries; it never reads an unreadable store as "off".
2. It selects `public_records` requests that are still awaiting a first response, whose
   `statutory_response_due` is today or earlier (Pacific date), and that are not in a terminal
   status. The oldest due date is handled first.
3. For each one it calls `queue_automated_acknowledgment()` in
   [`apps/correspondence/services.py`](../../apps/correspondence/services.py). That function
   drafts, approves, and queues an acknowledgment with no human actor and `automated=True`. It
   requires the automated-outbound gate `PRR_CORRESPONDENCE_AUTOMATED_OUTBOUND_ENABLED`. When
   the gate is off the call raises `AutomatedOutboundDisabled`, which is a `ValidationError`;
   the task then notifies the officers with `AUTO_ACK_BLOCKED` rather than skipping silently.
4. Officers are notified with `AUTO_ACK_QUEUED` when it creates new queued work.

Queueing is not delivery. The request keeps its unanswered state until the provider confirms,
and only that confirmation applies the legal effect.

**The switch.** `AUTO_ACK_SAFETY_NET` is an in-app setting, not an environment variable. An
Application Admin turns it on or off in Configuration > District settings with a written reason,
and the change takes effect without a redeploy. The environment default is `false`
([`config/settings.py`](../../config/settings.py)); the registry in
[`apps/configuration/registry.py`](../../apps/configuration/registry.py) states the consequence
to staff: off means no automatic day-5 acknowledgment, and a late acknowledgment is strict
liability under RCW 42.56.520.

**Only automated acknowledgment.** Rule 6 in [compliance rules](../../docs/compliance-rules.md)
makes the safety-net acknowledgment the only automated requester-facing acknowledgment. The
in-app `AUTO_ACK_SAFETY_NET` switch is the control over it. A separate submission receipt is
the only other automated requester message. It is non-statutory, cannot set
`initial_response_delivered`, cannot change request status, and cannot satisfy or defer the
day-5 response. The AST guard `test_compliance.test_no_automated_path_exists` keeps the
safety-net and estimate boundary fixed.

**Escalation without delivery.** `deadline_watchdog` in `apps/records/tasks.py` also runs
hourly. It uses `business_days_between()` to notify officers before the due date (a warning two
business days out, an urgent notice one day out or on the day, and an overdue notice after
it). It queues and sends nothing.

When a page of cases is rendered, the list path resolves `awaiting_initial_response()` once
and passes the answer in as `initial_response_delivered`. A row therefore cannot claim a
response was delivered for a case the safety net still considers unanswered. The asymmetry
that keeps acknowledgment automated while estimates stay human is explained in
[compliance](compliance.md#the-safety-net-asymmetry).

## After the first response

Once a response is delivered, `next_response_due()` in
[`apps/records/response_due.py`](../../apps/records/response_due.py) shows the next thing owed,
not the statutory date. That is the estimated completion date when one is recorded, otherwise a
60-calendar-day district working target counted from the delivery day. The target is labeled as
a target, not as law, and it does not change the statutory clock or the safety net.

## Where the plan is surfaced

- **Request detail:** `PublicRecordsRequestDetailSerializer` in `apps/api/resources/requests.py`
  returns `initial_response_plan` (`get_initial_response_plan`).
- **Case header and Messages tracker:** the case workspace reads `statutory_response` built
  from the same plan, including `next_action` and `steps`.
- **Inbox and message lists:** `apps/api/resources/correspondence.py` attaches
  `statutory_response_state` to each message, using the batch-resolved inputs.
- **Staff screens:** `frontend/src/statutory.ts` owns the wording. `STATUTORY_RESPONSE_LABELS`
  names a state for a header, `STATUTORY_ROW_LABELS` says what is outstanding for a row, and
  `statutoryRowTone()` colors it. Amber is the default for an owed response. Red marks a
  closed case with no response, an attention-required delivery, and a held automatic
  acknowledgment. Neutral marks a queued delivery, a merged duplicate, or a case excluded from
  the statute. `outstandingStatutoryStep()` returns `null` for `delivered`, `terminal_excluded`,
  and `terminal_unverified`, and when the current step is the mail provider's `deliver`
  step. The UI therefore never asks an officer to act on a step the provider owns. The
  frontend chooses which step to show but does not decide delivery; the server remains the
  source of truth ([staff frontend](../architecture/staff-frontend.md#helpers-that-mirror-server-contracts)).

## Invariants

- A draft, an approval, and a queued message never satisfy the response. Only `delivered`
  does. The guidance text for the draft, approval, and queued states says so explicitly.
- `terminal_unverified` is the exposure state. It is reported for a closed request with no
  first response on record, and it is never displayed as a settled case. Only
  `CLOSED_NON_REQUEST` (`terminal_excluded`) is settled, because staff decided in writing that
  no records request existed.
- A `merged` duplicate owes nothing itself. The obligation moves to the case of record, and
  the plan says so.
- Litigation and FERPA matters report `not_applicable`. They never enter the safety net
  ([matter kinds](matter-kinds.md#what-each-kind-does)).
- The plan is computed on read and writes nothing. Persisting or caching a plan would let it
  disagree with the delivery evidence.
- The statutory due date is computed by the business-day rules above, both at intake and when
  clarification tolling recomputes it.

## Change guidance

- **New plan state.** Add the branch in `compute_initial_response_plan()` at the right
  precedence, add its index and guidance to `_INITIAL_RESPONSE_GUIDANCE`, then add the label
  and tone to `frontend/src/statutory.ts`. A row state missing from `STATUTORY_ROW_LABELS`
  renders its raw key (`statutoryRowLabel`), so add the entry rather than rely on that.
- **New delivery evidence.** Extend `initial_response_delivered` and
  `awaiting_initial_response()` together. They must agree, and
  `test_batched_awaiting_set_agrees_with_the_per_request_property` in
  `apps/records/tests/test_compliance.py` checks that they do.
- **Deadline arithmetic, holidays, close of business, or tolling.** Change
  `apps/records/deadlines.py` and its callers together, and keep the Pacific conversion before
  any hour or date is read. Run `apps/records/tests/test_deadlines.py` and
  `apps/records/tests/test_deadlines_properties.py` as well as the compliance tests.
- **Do not** derive "delivered" in a serializer, a template, or the frontend.
- **Focused tests.** `apps/api/tests/test_requests.py` (`RequestsDetailTests`) covers the
  scheduled, due, manual-only, held-automatic, and terminal states.
  `apps/records/tests/test_migrated_case_status_audit.py` covers the terminal and
  `terminal_unverified` branches. `apps/api/tests/test_officer_receipt_and_templates.py`
  (`GuidedStatutoryResponseTests`, `AwaitingStatutoryResponseQueueTests`) covers the guided
  steps and the queue. `apps/records/tests/test_external_initial_response.py` covers recording
  an external first response in the service. `apps/api/tests/test_external_initial_response_api.py`
  covers the endpoint, its human-only refusal, and the attestation it returns. On the frontend,
  `CorrespondencePanel.test.tsx` and `RequestDetail.test.tsx` cover the ladder and the delivered
  state.
- **Escalation.** A change that alters when the safety net fires, the rule for
  `automatic_blocked`, or the `AUTO_ACK_SAFETY_NET` gate is a compliance change. Read
  [compliance](compliance.md) first and run the compliance tests as well.
