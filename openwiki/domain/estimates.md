---
type: Domain
title: Estimates and the Interpretation Letter
description: How the estimate engine computes a responsive range, fee, and completion date for public records requests, how the system drafts the interpretation-and-estimate letter and the informational scope letter, and why a Records Officer or person alone approves and sends either.
tags: [domain, estimates, rcw-42-56, correspondence, scope-letter]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-682f11d617421566e93c2aa0
    resource: repo://apps/correspondence/services.py
  - id: openwiki-source-f4421edce1209ca2a7cbbcb6
    resource: repo://apps/records/agreement.py
  - id: openwiki-source-dafa38c288eaf26f5b6f3d9b
    resource: repo://apps/records/estimate_letters.py
  - id: openwiki-source-917d2210c37d8e6e1f01e5e0
    resource: repo://apps/records/estimates.py
  - id: openwiki-source-936da5810daa78a83fc535e7
    resource: repo://apps/records/letters.py
  - id: openwiki-source-c88b83943a49ebde094131e5
    resource: repo://apps/records/scope_letters.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
  - id: openwiki-source-2950a45fa8ad6b69b9b6e19a
    resource: repo://frontend/src/case/EstimateLetterCard.tsx
  - id: openwiki-source-5c0b260c2e7b4c3903a6aa9f
    resource: repo://templates/correspondence/interpretation_estimate/v1.txt
  - id: openwiki-source-037f6728a47aab9110e6ee94
    resource: repo://templates/correspondence/scope_clarification/v1.txt
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Estimates and the Interpretation Letter

A count is not an estimate. The estimate engine answers three questions for a
`public_records` request: how many responsive records there are likely to be,
what the copying charge would be, and when review could finish. It stores the
answer and every input behind it. A separate drafter turns the stored estimate
into an interpretation-and-estimate letter. The system may also draft an
informational scope letter after a Vault count. Both letters are system-prepared
drafts only. The system never approves, queues, or sends them. Under
[compliance rule 6](../../docs/compliance-rules.md) (indexed in [AGENTS.md](../../AGENTS.md)),
estimate revisions are human-only: no background task may create one, and only a
person may change `estimated_completion`. Every send is also a human action.
Neither letter reaches a requester unless a Records Officer approves and sends it.

## Components

| Concept | Public API | Implementation | Tests |
|---|---|---|---|
| Estimate computation and evidence | `estimate_request()` | `apps/records/estimates.py`, model `RecordsEstimate` in `apps/records/models.py` | `apps/records/tests/test_estimates.py` |
| Automatic interpretation-letter selection and drafting | `prepare_estimate_letters()` | `apps/records/estimate_letters.py`, task `apps.records.tasks.prepare_estimate_letters` | `apps/correspondence/tests/test_interpretation_estimate_letter.py`, `apps/records/tests/test_compliance.py` |
| Interpretation-letter draft and delivery effect | `create_interpretation_estimate_draft()` | `apps/correspondence/services.py`, kind `INTERPRETATION_ESTIMATE` | `apps/correspondence/tests/test_interpretation_estimate_letter.py` |
| Automatic informational scope-letter drafting | `prepare_scope_letters()` | `apps/records/scope_letters.py`, task `apps.records.tasks.prepare_scope_letters` | `apps/correspondence/tests/test_scope_letter_draft.py`, `apps/records/tests/test_compliance.py` |
| Informational scope-letter draft | `create_system_scope_letter_draft()` | `apps/correspondence/services.py`, kind `SCOPE_CLARIFICATION`, informational form only | `apps/correspondence/tests/test_scope_clarification.py`, `apps/records/tests/test_compliance.py` |
| Staff read of the waiting interpretation letter | `GET /api/staff/requests/{number}/estimate-letter/` | `RequestsViewSet.estimate_letter` in `apps/api/resources/requests.py`, capability `requests.estimate_letter.read` in `apps/api/capabilities.py` | `apps/correspondence/tests/test_interpretation_estimate_letter.py` |
| Case-header approval card | `EstimateLetterCard` | `frontend/src/case/EstimateLetterCard.tsx` | `frontend/src/case/EstimateLetterCard.test.tsx` |

## The estimate

`estimate_request(request, *, actor=None, as_of=None, deposit_percent=10)` refuses
any matter that is not `public_records` (rule 13), and refuses a deposit above ten
percent. It answers three questions:

- **Responsive count.** Reviewed responsive records and withheld records are
  certain. Each unreviewed record is grouped by its standing AI suggestion from
  `annotate_latest_suggestion()`. Each group is scaled by the district-wide
  agreement rate from `latest_decisions()` in `apps/records/agreement.py`. The
  low and high values are the 95% Wilson interval for that rate (`wilson_interval`).
  A group with no measured decisions spans zero to all of its records. Records with
  no suggestion also span zero to all of their records, and take the overall measured
  rate, or 0.5 with no history, as their expected value. Superseded and duplicate
  records are excluded.
- **Fee.** The fee schedule adopted on `as_of` (`current_fee_schedule` in
  `apps/records/fees.py`) is applied to the records that would be released:
  responsive and not withheld. Files are billed in bundles of four, plus a per-GB
  line, and the scanned-page line is zero because the records are already
  electronic. The deposit is `deposit_percent` of the expected fee, capped at ten
  percent under RCW 42.56.120. With no adopted schedule the fee is `None` and the
  result says so. It does not guess one.
- **Completion date.** Throughput is the number of `record.reviewed` audit rows in
  the last 20 business days (`THROUGHPUT_WINDOW_BUSINESS_DAYS`), divided by 20. The
  backlog is every unreviewed record in open cases received earlier, plus this
  case's own unreviewed records. The date is `add_business_days()` of the backlog
  divided by throughput. Without any review in the window there is no date.

The result is stored as an append-only `RecordsEstimate` (`inputs` and `result`
JSON) and audited as `records.estimate_computed`. The completion note always says
the date covers review only, not redaction or release.

## The interpretation letter

`prepare_estimate_letters()` runs hourly at minute 15 with a limit of 10. Celery
beat schedules it as `prepare-estimate-letters` in `config/celery.py`, and the
[background jobs](../architecture/background-jobs.md) page owns the schedule. It returns
zero unless both `PRR_AI_ADVISORY_ENABLED` and
`PRR_AI_AUTOMATIC_ESTIMATE_LETTER_ENABLED` are on. The second switch is off by
default ([compliance rules](../../docs/compliance-rules.md)).

`ready_requests()` selects open `public_records` cases, excluding any case in
clarification, that have a completed request-intent run, at least one
non-superseded record, and no unreviewed record lacking an AI suggestion. A case
is skipped while it has an interpretation letter that is not cancelled, and once
an estimate has already been computed today.

For each ready case, the drafter computes an estimate and creates a draft only when
the estimate has a completion date. Without one, the estimate is kept, and the case
waits for a later run. The draft is created with no actor, which makes it
*system-prepared*. The only legal way for it to reach a requester is an officer's
approval. A `ValidationError` for one case is logged and does not stop the batch.

The system-prepared draft is the one case where the system creates a requester
letter at all. It is never sent automatically.
`SYSTEM_PREPARED_DRAFT_KINDS` in `apps/correspondence/services.py` lists the
interpretation letter and the informational scope letter, and a database
constraint enforces the same rule. The [compliance](compliance.md#the-safety-net-asymmetry) page covers the wider rule.

```mermaid
sequenceDiagram
    participant Beat as Celery beat
    participant Task as prepare_estimate_letters task
    participant Drafter as estimate_letters
    participant Engine as estimate_request
    participant Corr as correspondence services
    participant Officer as Records Officer
    Beat->>Task: hourly at minute 15, limit 10
    Task->>Drafter: prepare_estimate_letters
    Drafter->>Drafter: check the advisory and letter switches
    Drafter->>Engine: estimate each ready case
    Engine-->>Drafter: RecordsEstimate, append-only
    alt completion date present
        Drafter->>Corr: create_interpretation_estimate_draft without actor
        Corr-->>Drafter: system-prepared DRAFT
    else no date
        Drafter-->>Drafter: skip, case waits for a later run
    end
    Officer->>Corr: approve and send, through the ordinary primitive
    Corr-->>Officer: QUEUED delivery
```

Caption: the estimate is computed and drafted automatically, and approval is always
a human action.

## The informational scope letter

The scope letter is the "your request matched N items; you may narrow it" letter.
The CIO decided on 2026-11-08 that the system may draft it, in its informational
form only. The clarification form stays a person's choice. The drafting path is
`prepare_scope_letters()` in `apps/records/scope_letters.py`. It runs every
10 minutes as `prepare-scope-letters` in `config/celery.py`, with a limit of 10. It
is gated by `PRR_AI_AUTOMATIC_SCOPE_LETTER_ENABLED` (in-app, off by default, and
it requires advisory AI). With the switch off, it drafts nothing.

A case is ready when it is an open `public_records` request, not in clarification,
with a completed request-intent run, a finished Vault count whose
`scope_letter_prepared_at` is still empty, no scoping session still `RUNNING`, no
Vault collection task, and no scope-clarification letter that is draft, approved,
queued, or failed. For each ready case the drafter takes the latest finished count
and the latest intent proposal. It re-reads the request under a row lock, so two
overlapping runs cannot both draft. It then calls
`create_system_scope_letter_draft()` with:

- the count's total as the match count;
- the intent summary, truncated to 500 characters, as the query summary;
- only those narrowing options the letter can state (one to ten terms of at most
  200 characters each, and a rationale of 10 to 500 characters), capped at
  `MAX_NARROWING_OPTIONS`;
- a response date ten business days after today (`REPLY_BUSINESS_DAYS`).

The draft is system-prepared, with no author, and always the informational form.
`create_system_scope_letter_draft()` has no `form` argument. The informational form
leaves the RCW 42.56.520(3) clock running. Every finished count of the case is then
marked with `scope_letter_prepared_at`, including a count whose draft failed
validation. A draft a person deletes is therefore not redrafted for the same count.
A later finished count gets its own draft.

```mermaid
flowchart TD
    A["prepare-scope-letters beat, every 10 minutes"] --> B{"Advisory and scope-letter switches on"}
    B -->|no| Z["Draft nothing"]
    B -->|yes| C["ready_requests: public_records, intent run complete, unmarked finished count, no running scoping, no Vault collection, no unsent scope letter"]
    C --> D["Re-read the request under a row lock"]
    D --> E["create_system_scope_letter_draft: informational form, system-prepared, no author"]
    E --> F["Mark the finished counts with scope_letter_prepared_at"]
```

Caption: the automatic scope-letter path stops at a draft. Approval and sending stay with a person.

The clarification form, `create_scope_clarification_draft()`, is written by an
officer and is never called by a task. It tolls the response period on delivery.
Only an officer's clarification form moves a case into the tolled CLARIFICATION
status. An informational scope letter has no status effect on delivery.

## Approval and delivery

A draft is created with `create_interpretation_estimate_draft()`. The
interpretation comes from the latest complete request-intent summary. The count,
the charge, and the completion date come from the stored `RecordsEstimate`. The
draft is rejected when the request is closed or the clarification is open, when the
estimate belongs to a different request, when it has no completion date, when no
intent summary exists, or when another interpretation letter is still draft, approved,
or queued.

The Records Officer reads the waiting letter through the case-header card, which calls
`GET /api/staff/requests/{number}/estimate-letter/`. That read is restricted to the
Records Officer role, and it returns only a letter still in `DRAFT` status with its
stored estimate, so it changes nothing. The card sends the letter with the ordinary
`correspondence` approve-and-send primitive. Only a confirmed delivery applies the date:
it creates an `EstimateRevision`, not automated, whose reason names the
`RecordsEstimate` id. That revision moves `estimated_completion` and adds a
requester-visible status event. Computing the estimate does not change
`estimated_completion`. Before approval, a Records Officer may reword only the
interpretation.

The informational scope letter follows the same approval path. Approval and
sending are human actions, and `approve_and_send` requires a Records Officer.
A system-prepared draft of either kind is never approved or queued by the system.

## Templates and counsel review

The two templates these drafts render are `templates/correspondence/interpretation_estimate/v1.txt`
and `templates/correspondence/scope_clarification/v1.txt`. Both template headers state that
counsel review is required before production use. The headers are part of the
template source and are left unchanged here. Editing their wording or activating a
new version is outside this page, and it goes through the
[message templates](message-templates.md) process. Counsel review is a precondition
for production use of either letter. This page does not record that review as
complete.

## Invariants

- `estimate_request()` changes no status, no `estimated_completion`, and sends nothing.
  `estimated_completion` moves only through the `EstimateRevision` that a confirmed
  delivery creates.
- A system-prepared draft is never approved or queued by the system. Estimate revisions
  are human-only under [compliance rule 6](../../docs/compliance-rules.md), and so is the
  send that carries a letter to a requester.
  `estimate-letter-ast-guard` (`test_a_system_prepared_letter_is_drafted_never_sent`
  in `test_compliance`) checks the interpretation-letter drafting path for calls to
  approval, queueing, transition, estimate-revision, or fee functions.
  `scope-letter-ast-guard` (`test_a_system_scope_letter_is_drafted_never_sent_or_clock_stopping`)
  makes the same check for the scope-letter path, and it also asserts that only the
  informational form is possible.
- `scope-ast-guard` (in `test_no_automated_path_exists`) asserts that no task calls
  `create_scope_clarification_draft`, the officer-authored clarification form.
- `SYSTEM_PREPARED_DRAFT_KINDS` holds only the interpretation letter and the scope
  letter. `_create_draft` refuses a system-prepared draft of any other kind, or one
  that is automated or has an actor.
- Only `public_records` matters get an RCW 42.56 estimate or letter (rule 13).
- The fee and the deposit follow the adopted schedule and the ten-percent cap.
- `RecordsEstimate` rows cannot be updated or deleted (`AppendOnlyModelMixin`).
- Estimate revisions are human-only under [compliance rule 6](../../docs/compliance-rules.md).
  They go through `letters.revise_estimate()`, which requires a current human staff
  identity and a reason of at least ten characters. It creates a draft and changes
  nothing on the request. `test_no_automated_path_exists` asserts that no task calls it.

## Where estimates meet other concepts

- The statutory response period is set by RCW 42.56.520. The estimate engine neither
  sets nor stops that clock, and an informational scope letter does not stop it either.
- The case's displayed next-due date uses the human-set `estimated_completion`, not
  `RecordsEstimate`. See [requests](requests.md#next-response-due) and
  [correspondence](correspondence.md#template-registry).
- The agreement rates used for the responsive range come from the AI-human
  agreement records in [advisory AI](advisory-ai.md#ai-human-agreement).
- The scope letter's narrowing options and count come from the intent proposal and
  Vault count described in [collection and Vault](collection-and-vault.md) and
  [correspondence](correspondence.md#scope-conversation-letter).
- The letters' kinds are among the RCW 42.56 letters in
  [matter kinds](matter-kinds.md#letters-by-kind).
- Human estimate revisions follow the separate `letters.revise_estimate()` path
  described in [compliance](compliance.md#human-only-actions-and-ast-guards).

## Behavior test matrix

| Behavior | Narrowest test |
|---|---|
| No evidence gives the widest range; measured agreement narrows it | `test_estimates`: `test_no_evidence_is_the_whole_range`, `test_measured_agreement_narrows_the_range` |
| Reviewed records are certain; unreviewed records span their group | `test_estimates`: `test_reviewed_records_are_certain_and_unreviewed_span_their_group` |
| Superseded and duplicate records are not counted | `test_estimates`: `test_superseded_and_duplicate_records_are_not_counted` |
| Fee bills only released records; withheld records count but are not billed | `test_estimates`: `test_fee_lines_use_the_adopted_rates_for_released_records_only`, `test_withheld_records_count_as_responsive_but_are_not_billed` |
| No adopted schedule means no fee | `test_estimates`: `test_no_adopted_schedule_means_no_fee_rather_than_a_guess` |
| Deposit never exceeds ten percent | `test_estimates`: `test_the_deposit_never_exceeds_ten_percent` |
| No measured throughput means no date | `test_estimates`: `test_no_measured_throughput_gives_no_date` |
| Every input is stored and audited | `test_estimates`: `test_every_input_is_stored_and_audited` |
| Only a `public_records` request gets an estimate | `test_estimates`: `test_only_a_public_records_request_gets_an_rcw_estimate` |
| Interpretation drafter never approves, queues, or sends | `test_interpretation_estimate_letter`: `test_the_system_drafts_but_never_approves_or_queues`; `test_compliance`: `test_a_system_prepared_letter_is_drafted_never_sent` (`estimate-letter-ast-guard`) |
| Only the interpretation is rewordable by an officer | `test_interpretation_estimate_letter`: `test_an_officer_may_reword_only_the_interpretation` |
| Missing intent summary, date, or an outstanding letter blocks drafting | `test_interpretation_estimate_letter`: `test_it_needs_an_intent_summary_a_date_and_no_letter_outstanding`, `test_without_an_intent_summary_there_is_nothing_to_interpret` |
| Ready-case selection: one draft per case; unclassified or other-kind cases skipped; undated estimate waits | `test_interpretation_estimate_letter`: `test_a_ready_case_gets_one_draft_and_only_one`, `test_unclassified_records_or_another_matter_kind_are_not_ready`, `test_an_undated_estimate_is_kept_and_the_case_waits_for_tomorrow` |
| Switches off draft nothing (interpretation letter) | `test_interpretation_estimate_letter`: `test_off_drafts_nothing` |
| Delivery records the stated date as estimate evidence | `test_interpretation_estimate_letter`: `test_delivery_records_the_stated_date_as_estimate_evidence` |
| Staff read endpoint: officer reads, reviewer refused | `test_interpretation_estimate_letter`: `test_an_officer_reads_the_waiting_letter_and_a_reviewer_may_not` |
| A finished count gets one informational draft, and only one | `test_scope_letter_draft`: `test_a_finished_count_gets_one_informational_draft_and_only_one` |
| Nothing is drafted while scoping is still counting or records are being pulled | `test_scope_letter_draft`: `test_nothing_is_drafted_while_scoping_is_still_counting`, `test_nothing_is_drafted_once_records_are_being_pulled` |
| A deleted draft is not redrafted for the same count; an unsent letter holds back a second | `test_scope_letter_draft`: `test_a_deleted_draft_stays_deleted_until_a_new_count_finishes`, `test_an_unsent_letter_holds_back_a_second_one` |
| Unusable narrowing options are left out; a too-short reading does not block newer cases | `test_scope_letter_draft`: `test_unusable_narrowing_options_are_left_out_not_fatal`, `test_a_reading_too_short_to_state_does_not_block_newer_cases` |
| Switch off drafts no scope letter | `test_scope_letter_draft`: `test_off_drafts_nothing` |
| Informational form leaves the request as it was; clarification form tolls the clock; only an officer drafts the clarification | `test_scope_clarification`: `test_the_informational_form_leaves_the_request_exactly_as_it_was`, `test_the_clarification_form_tolls_the_statutory_clock`, `test_only_a_records_officer_may_draft_it` |
| The scope-letter drafter never approves, queues, sends, or stops the clock | `test_compliance`: `test_a_system_scope_letter_is_drafted_never_sent_or_clock_stopping` (`scope-letter-ast-guard`) |
| No task calls the officer clarification draft | `test_compliance`: `test_no_automated_path_exists` (`scope-ast-guard`) |

## Change navigation

- Start with `apps/records/estimates.py`, then `estimate_letters.py`, then
  `create_interpretation_estimate_draft()` in `apps/correspondence/services.py`.
- For the scope letter, start with `apps/records/scope_letters.py`, then
  `create_system_scope_letter_draft()` in `apps/correspondence/services.py`. Keep the
  function's lack of a `form` argument. Adding one would let the system choose the
  clock-stopping form, which is a person's decision.
- Changing the fee or deposit math touches `estimates._fee()` and the fee helpers in
  [fees and deposits](fees-and-deposits.md). Both need tests with a real adopted schedule.
- Changing a switch or cadence touches `config/celery.py`, `apps/configuration/registry.py`,
  and [background jobs](../architecture/background-jobs.md).
- Changing a guard test, or any system-prepared path, must keep the three guards
  (`scope-ast-guard`, `scope-letter-ast-guard`, `estimate-letter-ast-guard`) passing in
  `apps/records/tests/test_compliance.py`.
- Focused validation:
  `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_estimates apps.correspondence.tests.test_interpretation_estimate_letter apps.correspondence.tests.test_scope_letter_draft apps.correspondence.tests.test_scope_clarification --settings=config.test_settings`.
  Add `apps.records.tests.test_compliance` when the drafters or the AST guards change.
  For the UI card, run `cd frontend && bun run test -- src/case/EstimateLetterCard.test.tsx`.
- Broader checks are normally unnecessary for these files. Run the full Django suite only when
  `services.transition()` or the correspondence approval path changes.
