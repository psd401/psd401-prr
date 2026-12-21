---
type: Domain
title: Fees and Deposits
description: How PSD401 PRR adopts RCW 42.56.120 fee schedules by category, assesses and collects installment fees, prompts waiver decisions below an adopted floor, holds collection or production on a case until a deposit is paid or lifted, and surfaces unpaid fees through the daily watchdog. Start here before changing fee, deposit, or unpaid-fee attention code.
tags: [domain, fees, deposits, rcw-42-56-120, records-officer, watchdog]
openwiki:
  roles: [domain, workflow]
  change_kinds: [fees, deposit-gates, unpaid-fee-attention]
  source_paths: [apps/records/fees.py, apps/records/installments.py, apps/records/services.py, apps/records/models.py, apps/records/tasks.py, apps/records/production.py, apps/records/release_package.py, apps/records/stages.py, apps/records/vault_collections.py, apps/api/resources/collection_tasks.py, apps/api/resources/records_misc.py, apps/api/capabilities.py, config/celery.py]
  symbols: [activate_fee_schedule, current_fee_schedule, assess_installment_fee, record_fee_payment, activate_fee_waiver_floor, assessment_is_below_waiver_floor, apply_deposit_gate, record_deposit_payment, lift_deposit_gate, assert_deposit_gate_clear, open_deposit_gate, unpaid_fee_attention_requests, unpaid_fee_watchdog, prepare_installment, release_installment, build_release_package, FeeSchedule, FeeAssessment, FeePayment, FeeWaiverFloor, FeeDepositGate, FeeDepositGateViewSet]
  test_paths: [apps/records/tests/test_fees.py, apps/records/tests/test_installment_production.py, apps/records/tests/test_release_package.py, apps/records/tests/test_vault_collections.py, apps/records/tests/test_case_stages.py, apps/api/tests/test_records_misc.py, apps/api/tests/test_collection_tasks.py, apps/api/tests/test_agent_capabilities.py]
  invariants:
    - A fee schedule exists only after counsel and formal agency adoption references are recorded, and a statutory-default schedule cannot exceed the published caps.
    - A deposit may never exceed ten percent of the estimated charge, rounded down to the cent.
    - An open deposit gate blocks only the work it names (collection or production); a paid or lifted gate stops blocking.
    - The waiver floor only prompts an officer; it never waives a charge by itself.
    - The unpaid-fee watchdog surfaces work and closes, drafts, and sends nothing.
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_fees --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T08:16:58.523Z
sources:
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-eda836346dc43804561be7cb
    resource: repo://apps/api/resources/collection_tasks.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-23d4d12ebaeb85b5c3025b63
    resource: repo://apps/records/fees.py
  - id: openwiki-source-2a51071bfbce29fd7dc29758
    resource: repo://apps/records/migrations/0045_feedepositgate_feewaiverfloor.py
  - id: openwiki-source-9b93360d133b764caeadad6b
    resource: repo://apps/records/production.py
  - id: openwiki-source-6b8c3ba108225314f8e7be98
    resource: repo://apps/records/release_package.py
  - id: openwiki-source-abdcb9e909ccb61c9e33bfe2
    resource: repo://apps/records/stages.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-b972ceee075b8f2adb5fabf6
    resource: repo://apps/records/tests/test_fees.py
  - id: openwiki-source-2d648343e8c3d4b1037aed3b
    resource: repo://apps/records/vault_collections.py
  - id: openwiki-source-1e5bb9646676a5fc3cc3dcac
    resource: repo://apps/work_queue/source_reconciliation.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---

# Fee Schedules, Waiver Floors, and Deposit Gates

The District may charge for copies and electronic production under RCW 42.56.120, and it
may ask for a deposit before it spends staff time on a request. `apps/records/fees.py`
turns those decisions into append-only evidence and owns the arithmetic and the gates.
Each decision that matters is made by a named Records Officer, and each one writes an
audit row. The gates are the part that changes behavior: while a fee or deposit is
unsettled, the gated work refuses to proceed.

Installment-level fee assessment and release are described in
[installments and release](installments-and-release.md#fees-and-deposit-gates). Collection
gating is described in [collection and Vault](collection-and-vault.md). Deposits and
unpaid fees also appear as Records Officer work in the [work queue](work-queue.md). The
statutory and human-only rules that frame these decisions are in [compliance](compliance.md).

## Four separate concepts

| Concept | Model | What it records | Who decides |
|---|---|---|---|
| Fee schedule | `FeeSchedule` | Per-page, per-file, and electronic rates, with the counsel and adoption references | Records Officer, after counsel review |
| Waiver floor | `FeeWaiverFloor` | The amount below which an assessment prompts a waiver decision | Records Officer, after counsel review |
| Fee assessment and payment | `FeeAssessment`, `FeePayment` | The charge for one installment and the payments against it | Computed by the service; revisions are appended |
| Deposit gate | `FeeDepositGate` | A hold on collection or production until a deposit is paid or lifted | Records Officer |

These are independent. A floor never changes a schedule, and a gate never changes an
assessment. Keep them that way when adding behavior. Closed cases take no new gate and
are not surfaced for unpaid fees; case status rules are in [requests](requests.md).

## Where the rates live

The District configures its fee rates as adopted schedule values, not as runtime settings.
The operative rates are the columns of an adopted `FeeSchedule` row, and that row is the
district-configured source for every fee calculation. `activate_fee_schedule` is the only
path that writes one, and it takes the per-page, per-file, electronic, and flat-fee amounts
as arguments. The configuration registry in `apps/configuration` has no fee or deposit
entries, so no runtime setting can change a rate. Changing a rate means adopting a new
schedule through the Records Officer path. The rate arguments and the `STATUTORY_CAPS`
table in `fees.py` are code, used for validation. They are not a statement of what the
District currently charges. The adopted values are the ones recorded on the schedule row
together with its counsel and adoption references, so verify a rate there and in the
adopting record, not in the source. For how runtime settings work in general, see
[configuration](../architecture/configuration.md).

## District fee schedule by category

The fee basis is RCW 42.56.120, which lets the District charge for the actual cost of
copies and electronic production. `fees.py` implements the categories below. Each rate
category has a column on the adopted `FeeSchedule` row, and the statutory categories also
have a ceiling in `STATUTORY_CAPS`. Media and postage are not schedule rates. They are
actual amounts entered on each assessment.

| Category | Source on the assessment | Statutory ceiling | How it is charged |
|---|---|---|---|
| Photocopied pages | `photocopy_page_rate` on the schedule | `photocopy_page_rate` cap | Rate times the page count |
| Scanned pages | `scanned_page_rate` on the schedule | `scanned_page_rate` cap | Rate times the page count |
| Electronic files | `electronic_file_bundle_rate` on the schedule | `electronic_file_bundle_rate` cap | Rate per bundle of four files, rounding partial bundles up |
| Electronic transmission | `electronic_gb_rate` on the schedule | `electronic_gb_rate` cap | Rate times the gigabytes entered |
| Media | `media_cost` entered per assessment | none | Entered amount, added unchanged |
| Postage | `postage_cost` entered per assessment | none | Entered amount, added unchanged |
| Customized service | `customized_service_cost` entered per assessment | none | Entered amount, allowed only with four evidence references |
| Flat-fee alternative | `flat_fee_amount` on the schedule | `flat_fee_amount` ceiling | Replaces the itemized charge on the first installment only |

The 10 percent deposit limit under RCW 42.56.120(2) is a separate rule. It is covered in
[deposit gates](#deposit-gates) below. Verify the adopted values on the schedule row and
in its adopting record, not in this table.

## Fee schedules

`activate_fee_schedule` is the only path that creates a schedule. It requires a current
Records Officer, a name, a counsel approval reference, and a formal adoption reference.
Its `basis` is either the statutory default or an actual-cost statement, and the two
differ:

- A `statutory_default` schedule may not exceed the caps in `STATUTORY_CAPS`, one cap per
  rate, and its flat fee may not exceed the fixed ceiling in the same table.
- An `actual_cost` schedule requires a published actual-cost statement reference of at
  least eight characters.
- A replacement schedule cannot take effect before the schedule it supersedes.

`current_fee_schedule(on_date=...)` returns the latest schedule whose effective date has
arrived. The service only creates rows and never updates one, so a correction is a new
schedule, not an edit. Assessments accept only the currently effective schedule.

## Waiver floor

`activate_fee_waiver_floor` adopts an amount with a counsel reference. The model says
it is intentionally kept in the database rather than in a setting, so the counsel
reference stays with the number. Adopting a floor changes no existing assessment and
waives nothing. `assessment_is_below_waiver_floor` returns true only when an open
assessment is positive and strictly below the adopted amount. An assessment already
reduced to zero needs no prompt, and with no adopted floor nothing is prompted. The
prompt is advice. The waiver itself is a named human decision recorded on the assessment.

## Fee assessment and payment

`assess_installment_fee` writes a new immutable `FeeAssessment` revision for one
installment. It is refused once the installment is released, or once payment evidence
exists for it, so a paid fee cannot be quietly re-priced. The itemized charge sums page,
scan, electronic, media, postage, and customized-service amounts from the adopted
schedule, with electronic files billed in bundles of four. The assessment then applies
three optional adjustments:

- A flat-fee alternative may begin only on the first installment, and only when the
  schedule authorizes one and the itemized estimate equals or exceeds the flat fee. When
  it is active, later installments of the same request are covered at zero gross.
- A customized-service charge requires four substantive evidence references: the
  explanation, the specific expertise, the requester notice, and the requester approval.
  Such evidence may not be recorded without the charge.
- A waiver may not exceed the calculated charge, and a non-zero waiver requires a
  substantive reason.

Each revision updates the installment's `fee_amount` projection and clears `fee_paid_at`,
so a new revision is unpaid until payment is recorded against it. A revision also
requires a substantive reason.

`record_fee_payment` appends a `FeePayment` against the current assessment. It refuses a
non-positive payment, a receipt date in the future, and any payment that would take the
cumulative total above the assessed amount. `fee_paid_at` is set only when the cumulative
total equals the assessment exactly.

```mermaid
flowchart TD
    A["Schedule adopted with counsel and adoption references"] --> B["assess_installment_fee writes a revision"]
    B --> C["Installment fee_amount set and fee_paid_at cleared"]
    C --> D["record_fee_payment appends FeePayment"]
    D --> E{"Cumulative total equals assessment?"}
    E -- No --> D
    E -- Yes --> F["fee_paid_at set on installment"]
    B -- "Revised before any payment" --> B
    F --> G["release_installment requires paid fee"]
    G --> H["First release asserts production deposit gate"]
```

Caption: an installment fee moves from a new assessment revision to paid only when payments
sum to the assessed amount; a new revision before payment reopens the fee, and release
checks both the paid fee and the production gate.

## Deposit gates

A deposit gate is the officer's decision to hold one kind of work on one case until the
requester pays. The scope is `collection` or `production` (`FeeDepositGate.Scope`).

```mermaid
stateDiagram-v2
    [*] --> Open: apply_deposit_gate (officer, reason, cap check)
    Open --> Paid: record_deposit_payment (amount at least the deposit)
    Open --> Lifted: lift_deposit_gate (officer, written reason)
    Paid --> [*]
    Lifted --> [*]
```

Caption: an open gate is any row with neither `satisfied_at` nor `lifted_at` set.
`open_deposit_gate` reads that rule, and `assert_deposit_gate_clear` raises a
`ValidationError` while one is open for the scope being checked.

`apply_deposit_gate` checks, under a row lock on the case:

1. The case is not closed, the scope is valid, and an adopted schedule exists.
2. The deposit is greater than zero and no more than ten percent of the estimated charge.
   The cap is computed with `DEPOSIT_PERCENT_CAP` and rounded **down** to the cent, because
   rounding up would exceed the ten-percent limit that the code attributes to
   RCW 42.56.120(2).
3. The reason is substantive (at least ten characters).
4. The request date is not in the future and not before the public records request was received.
5. No open gate already holds that scope.

The database backs these rules with check constraints on the gate row: positive amounts,
an amount no greater than ten percent of the estimated total, payment and lift evidence
that is either wholly absent or wholly present, and at most one resolution. A partial
unique index allows only one open gate per request and scope.

`record_deposit_payment` requires a full payment. A partial deposit does not release the
work. `lift_deposit_gate` releases the work without payment, on a written reason, and it
refuses a gate that is already paid or already lifted. The code has no automatic lift path,
and the staff capability for lifting is `human_only` (see
[agent parity](../architecture/agent-parity.md)).

## Where gates are enforced

A gate only means something where the gated work checks it. Each scope is checked at these
points:

| Gated work | Scope | Check | Behavior |
|---|---|---|---|
| Installment preparation (`prepare_installment`, `apps/records/production.py`) | production | `assert_deposit_gate_clear` before the package is built | Refuses with the deposit message |
| Installment release (`release_installment`, `apps/records/production.py`) | production, first release only | Approved installment fee must be paid in full, then the production gate is asserted | A replayed or renewed release of an already released installment is not held |
| Release package build (`build_release_package`, `apps/records/release_package.py`) | production | `open_deposit_gate` | Blocks with `deposit_required` and points the officer at the Releases tab |
| Vault collection start (`apps/records/vault_collections.py`) | collection | `assert_deposit_gate_clear` on the count run's request | Refuses the start |
| Queued Vault collection (`apps/records/vault_collections.py`) | collection | `open_deposit_gate` when the task runs | Fails the task with `deposit_gate_open`; the preservation hold stays in place and the task is requeued once the deposit is settled |
| Vault export polling (`poll_vault_exports`, `apps/records/tasks.py`) | collection | `open_deposit_gate` when an export completes | Keeps the task `RUNNING` and does not start ingestion until the gate clears |
| Collection task state change (`apps/api/resources/collection_tasks.py`) | collection | `assert_deposit_gate_clear` when a task moves to `RUNNING` or `COMPLETE` | Refuses the change; a non-officer sees only that the collection is on hold |
| Case stage (`apps/records/stages.py`) | both | Open gates are counted into the release stage | The release stage is current and is labeled as waiting on the requester's deposit |

A production deposit does not hold collection work, and a collection deposit does not hold
production work. Scope isolation is part of the contract; `test_a_production_deposit_does_not_hold_collection_work`
pins it.

The installment fee is a separate gate on release. `release_installment` refuses to release
an installment whose approved fee is not paid in full, so a paid deposit and a paid fee are
independent conditions. The production deposit gate is asserted only on a first release. A
replayed release or a renewal of an already released installment is not held by it. The
only renewal allowed on a closed request is an expired download link on a request closed as
fulfilled. That re-offers the same package and releases nothing new.

## Unpaid-fee attention

`unpaid_fee_attention_requests` lists open cases with an unpaid deposit gate that was
requested at least 30 days ago, or with an unpaid, unreleased installment assessment
created at least 30 days ago (`UNPAID_FEE_ATTENTION_DAYS`). Closed cases are excluded. It
is a read: it closes nothing, sends nothing, and drafts nothing.

The daily Celery task `unpaid_fee_watchdog` runs from the beat schedule in `config/celery.py`
at 07:15. It reconciles one `fee_unpaid` work item per listed case through
`apps/work_queue/source_reconciliation.py`, and it retires work items on cases that no
longer owe anything. It creates no letter, sends nothing, and closes nothing. The
non-payment closure it leads to is a Records Officer decision, see [work queue](work-queue.md)
and [compliance](compliance.md). Its place in the schedule is listed in
[background jobs](../architecture/background-jobs.md).

## Staff API

Routes are registered in `apps/api/resources/records_misc.py` (`fee-schedules`,
`fee-deposit-gates`, `fee-waiver-floors`). The capability registry in
`apps/api/capabilities.py` records each operation and its policy. Do not add an
endpoint without a registered capability, because `test_agent_capabilities` fails on drift.

| Capability | Route | Execution policy |
|---|---|---|
| `fee_schedules.activate` | `POST /api/staff/fee-schedules/` | human confirmation |
| `fee_waiver_floors.list` | `GET /api/staff/fee-waiver-floors/` | read |
| `fee_waiver_floors.activate` | `POST /api/staff/fee-waiver-floors/` | human confirmation |
| `fee_deposit_gates.list` | `GET /api/staff/fee-deposit-gates/` | read |
| `fee_deposit_gates.apply` | `POST /api/staff/fee-deposit-gates/` | human confirmation |
| `fee_deposit_gates.record_payment` | `POST /api/staff/fee-deposit-gates/{id}/record-payment/` | human confirmation |
| `fee_deposit_gates.lift` | `POST /api/staff/fee-deposit-gates/{id}/lift/` | human only |

Compliance rule 6 (see [compliance](compliance.md)) keeps the system's estimate-letter
drafting path away from deposit functions: `estimate-letter-ast-guard` forbids it from
calling `apply_deposit_gate` or `lift_deposit_gate`.

## Change guidance

- Keep the statutory caps in `STATUTORY_CAPS` and the deposit cap in `DEPOSIT_PERCENT_CAP`
  in step with the statute. Changing either is a legal change that needs counsel review.
  The gate check, the database constraint, and the assessment's own deposit-percent check
  must agree with that cap. The assessment check in `assess_installment_fee` currently uses
  a literal `10` rather than `DEPOSIT_PERCENT_CAP`, so update both together.
- Any new gate or hold must name the work it blocks, as `assert_deposit_gate_clear` does,
  and must not block unrelated scopes.
- Do not add a path that waives, lifts, or closes automatically. The watchdog only surfaces
  work, and the tests check that it closes nothing.
- A new fee field on an installment belongs in the append-only evidence models, not in a
  mutable projection.
- Keep the deposit refusal message specific: tests such as the production-gate test in
  `test_fees.py` assert that the message names the deposit amount and request date, and the
  collection path reports the same condition as `deposit_gate_open`.

## Focused validation

```bash
PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_fees --settings=config.test_settings
```

Within `test_fees.py`, the classes map to the concepts above:

- `FeeFrameworkTests`: schedule activation, statutory caps, assessment arithmetic, flat-fee coverage, and payment evidence.
- `FeeWaiverFloorTests`: floor adoption and the waiver prompt.
- `FeeDepositGateTests`: gate creation, the ten-percent cap, scope isolation, payment, and lifting.
- `DepositGateHoldsRealWorkTests`: production and collection refusal while a deposit is open, and the production-does-not-hold-collection case.
- `UnpaidFeeAttentionTests`: the 30-day window, closed-case exclusion, and watchdog behavior.

Gate behavior at the work boundaries is covered by the other suites: production packaging
in `apps/records/tests/test_installment_production.py`, release-package builds in
`apps/records/tests/test_release_package.py`, the Vault collection refusals in
`apps/records/tests/test_vault_collections.py`, the release-stage label in
`apps/records/tests/test_case_stages.py`, and the collection-task API in
`apps/api/tests/test_collection_tasks.py`.

For the staff API surface and capability drift, add
`apps.api.tests.test_records_misc apps.api.tests.test_agent_capabilities`. These are
conditional: run them when a route or capability changes, not for a service-only edit.
