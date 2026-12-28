---
type: workflow
title: Request Lifecycle End to End
description: Traces a public records request from anonymous intake through triage, collection, review, estimate, release, and closure, marking each step as automatic or human-only and showing the status model and the points where a Records Officer must act.
tags: [workflow, lifecycle, intake, records-request, compliance, rcw-42-56, status-model]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-682f11d617421566e93c2aa0
    resource: repo://apps/correspondence/services.py
  - id: openwiki-source-f112a0d535762cbac358ba14
    resource: repo://apps/records/collection_suggestions.py
  - id: openwiki-source-c088ae5f8a5c945721124905
    resource: repo://apps/records/deadlines.py
  - id: openwiki-source-3a3d10ce8b2d2034059d53a6
    resource: repo://apps/records/email_intake.py
  - id: openwiki-source-dafa38c288eaf26f5b6f3d9b
    resource: repo://apps/records/estimate_letters.py
  - id: openwiki-source-917d2210c37d8e6e1f01e5e0
    resource: repo://apps/records/estimates.py
  - id: openwiki-source-23d4d12ebaeb85b5c3025b63
    resource: repo://apps/records/fees.py
  - id: openwiki-source-3e39676975e3cadac586b48c
    resource: repo://apps/records/installments.py
  - id: openwiki-source-980a5b2bd9e31a9ef9cb2584
    resource: repo://apps/records/intake_trust.py
  - id: openwiki-source-be3aaba2b7c353a5d67e3660
    resource: repo://apps/records/intake.py
  - id: openwiki-source-936da5810daa78a83fc535e7
    resource: repo://apps/records/letters.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-9b93360d133b764caeadad6b
    resource: repo://apps/records/production.py
  - id: openwiki-source-1d7dc8aea2105047a2b3f09c
    resource: repo://apps/records/public_views.py
  - id: openwiki-source-89566623646e0bb8da9d09d6
    resource: repo://apps/records/release_approvals.py
  - id: openwiki-source-6b8c3ba108225314f8e7be98
    resource: repo://apps/records/release_package.py
  - id: openwiki-source-98b0e8f9032016477ac08945
    resource: repo://apps/records/review.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-91f2e3389206a3ad6c4cacc3
    resource: repo://apps/records/throttles.py
  - id: openwiki-source-2ec205c58941db7b43afb1f9
    resource: repo://apps/records/triage.py
  - id: openwiki-source-2d648343e8c3d4b1037aed3b
    resource: repo://apps/records/vault_collections.py
  - id: openwiki-source-4801112b78d2b1b84bbc5e38
    resource: repo://apps/records/vault_counts.py
  - id: openwiki-source-dcaf88e74f4edde4b525f0b9
    resource: repo://docs/compliance-rules.md
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Request Lifecycle End to End

This page follows one public records request (a `public_records` matter under RCW 42.56) from the moment a requester submits it to the moment its case closes. It names the code that owns each stage, marks each step as **automatic** or **human-only**, and shows where automation stops and a named person must act.

The governing rules are [AGENTS.md](../../AGENTS.md) rules 6 and 7 and their full text in [docs/compliance-rules.md](../../docs/compliance-rules.md). Rule 6 limits automated requester-facing messages to two paths: the day-5 safety-net acknowledgment and the non-statutory submission receipt. Rule 7 allows footage to be held automatically but never denied automatically, and releases holds automatically only after closure. Every "human-only" step below is one that no background task may perform.

For the domain models behind these steps, see [Requests](../domain/requests.md), [Record Review and Handling](../domain/record-review-and-handling.md), [Collection and Vault](../domain/collection-and-vault.md), [Footage](../domain/footage.md), [Correspondence](../domain/correspondence.md), and [Installments and Release](../domain/installments-and-release.md). For the job schedule, see [Background Jobs](../architecture/background-jobs.md).

## Stage summary

| # | Stage | Mode | What happens | Human gate |
| --- | --- | --- | --- | --- |
| 1 | Anonymous intake | Automatic | Public form accepts one request and returns only a request number | None; the requester is the actor |
| 2 | Intake pipeline | Automatic | Creates the request, statutory clock, footage hold, routing, and a receipt | None for legal effects |
| 3 | Triage and collection routing | Automatic for urgent holds; suggestions only otherwise | Urgent systems get a task at once; other matches become suggestions | Records Officer approves each suggestion |
| 4 | Deadline watch and safety net | Automatic | Hourly escalation notices; day-5 acknowledgment is queued on the last day | Officers act on notices; delivery is confirmed by provider callback |
| 5 | Acknowledgment, clarification, denial | Human-only letters | Letters are drafted and approved by people; status changes only after confirmed delivery | Named person approves and sends |
| 6 | Collection | Count automatic; export and approval human-only | Vault counts and ingests; collection tasks and exports start with a person | Records Officer approves; exports queued by a person |
| 7 | Review and redaction | Advisory automatic; decisions human-only | AI suggests, never decides; reviewers classify records and redact with citations | Reviewer or Records Officer decides each record |
| 8 | Estimate | Computed automatic; revisions human-only | A stored estimate and a system-prepared draft letter | A person approves and sends any letter or revision |
| 9 | Deposit and fee gates | Human-only | Gates block production until recorded or lifted | Records Officer records or lifts |
| 10 | Release package | Preparation automatic; release human-only | Builds and verifies the package; does not release | Records Officer releases and approves the notice |
| 11 | Closure | Human-only, except footage release and trusted non-request labels | Closes through `transition()` with a role and reason | Records Officer or staff role per closure type |

## Request flow

```mermaid
sequenceDiagram
    participant Req as Requester
    participant Form as Public form
    participant Pipe as Intake pipeline
    participant Jobs as Scheduled jobs
    participant Hold as Footage hold
    participant Mail as Outbound letters
    participant Off as Records Officer
    participant Rev as Reviewer
    Req->>Form: Submit request
    Form->>Pipe: Validated payload and receipt
    Pipe->>Pipe: Create requester snapshot and request
    Pipe->>Jobs: Compute statutory deadline
    Pipe->>Hold: Auto-hold named cameras
    Pipe->>Pipe: Open urgent tasks and suggestions
    Pipe->>Mail: Queue submission receipt
    Form-->>Req: Request number only
    Jobs->>Off: Deadline notices
    Jobs->>Mail: Queue day-5 acknowledgment
    Off->>Mail: Approve and send letters
    Mail-->>Pipe: Confirmed delivery moves status
    Off->>Pipe: Move to gathering review or installment
    Rev->>Pipe: Record review outcomes with citations
    Off->>Mail: Approve and send estimate letter
    Off->>Pipe: Build release package
    Off->>Mail: Release package and send notice
    Off->>Pipe: Close case
    Jobs->>Hold: Release footage holds after closure
```

The diagram shows the main path. Each arrow to `Mail` is a durable queued delivery, and the request's status changes only when the provider confirms delivery, not when a message is queued.

## Stage 1: anonymous intake

The public form is the only anonymous write in the system. `PublicIntakeView` accepts `POST /api/public/requests/` with no read surface and returns only the request number on success (see [AGENTS.md](../../AGENTS.md) rule 11). The requester must first open the form, which issues a CSRF cookie and a signed form token. A submission is refused without a valid token, when a hidden honeypot field is filled, or when the requester exceeds the per-IP or per-network ceiling (`PublicIntakePerIpThrottle`, `PublicIntakePerNetworkThrottle`). The global ceiling (`PublicIntakeGlobalThrottle`) never refuses a requester: when the window's total crosses it, it only raises a surge alert to the records team. A refused requester is pointed to the intake mailbox rather than given a dead end.

Intake is idempotent. The form token digest keys a receipt row. A retry with identical content returns the original result. A retry with different content returns a conflict, and a retry while the original is still processing returns a conflict with a retry hint. If processing fails after the receipt is written, the receipt is marked failed and the response is a 503 that still carries the request number when one exists.

Attachments on the public form are validated before the request is created and stored as scan-gated intake attachments, not as record items.

## Stage 2: the intake pipeline

`submit_intake` in `apps/records/intake.py` is the one pipeline shared by the public form, the intake mailbox, and staff-opened intake. In one transaction it:

- writes a fresh requester snapshot and the `PublicRecordsRequest` (matter kind `public_records` for requester channels);
- links the idempotency receipt before any side effect;
- writes the `request.created` audit row.

After commit, and in this order, it runs the automatic side effects:

1. For `public_records` only, schedules `compute_statutory_deadline`, which sets the RCW 42.56.520 due date and writes a status event. A `ferpa_parent` request instead gets its 45-calendar-day date committed with the request, because it has no business-day clock.
2. Runs `triage_footage`, which places the footage hold before routing, attachments, and advisories run (see Stage 3).
3. Runs `route_to_systems` for collection routing.
4. Persists intake attachments.
5. Defers the AI case title, intake classification, and request-intent advisories. These only prepare proposals for staff and reach no requester.
6. For portal and email channels, queues the non-statutory submission receipt. A disabled outbound transport is tolerated here, so an accepted request is never turned into a failed intake by the transport switch.

Requester channels can open only a `public_records` matter. Litigation pulls and FERPA requests are opened by named staff on staff channels (see [AGENTS.md](../../AGENTS.md) rule 13 and `apps/records/models.py`).

## Stage 3: triage and collection routing

Triage is automatic, but it only preserves and suggests. It never assigns work or denies anything.

- **Footage (automatic, rule 7).** `triage_footage` detects camera-footage requests and holds each camera at the sites the request names, or district-wide when no site is identified. Holds are per camera and time-bounded by the request's dates and the camera hold span cap. A narrowed hold sends an URGENT scope notice, and a hold that cannot be placed falls back to URGENT manual instructions rather than silence. Denial of footage is never automatic (see Stage 11 for release).
- **Urgent systems (automatic).** `route_to_systems` opens a manual `CollectionTask` at once for each matching system flagged `urgent_hold`, such as bus video, and fires an immediate preservation notice.
- **Everything else (human-only approval).** Every other matching system becomes a `CollectionSuggestion`. `collection_suggestions.approve` opens the task only when a Records Officer approves it, choosing the assignee and due date, and `dismiss` requires a reason. No custodian is emailed before that approval (rule 8).

## Stage 4: deadline watch and the day-5 safety net

The RCW 42.56.520 clock is a business-day clock with close-of-business and holiday rules in `apps/records/deadlines.py`. Clarification tolls it.

- **Watchdog (automatic, notice only).** `deadline_watchdog` runs hourly and escalates notices to the assigned officer or supervisor as the due date approaches or passes. It sends notices and changes no status.
- **Safety-net acknowledgment (automatic, rule 6).** `auto_acknowledge_safety_net` runs hourly. On the last day of the window, with no delivered response, it queues a durable acknowledgment through `queue_automated_acknowledgment`. Queueing is not delivery. The request stays in its prior status until the provider's success callback applies the legal effect. The task is gated by the in-app `AUTO_ACK_SAFETY_NET` switch and reads it with a store-error that fails loudly instead of defaulting to off. Officers are notified of each queued or blocked acknowledgment.
- **Everything beyond that is human.** Estimate revisions, denials, and any other response are not produced by this task (rule 6).

## Stage 5: acknowledgment, clarification, and denial

These letters are human-approved, and their status effects are delivery-driven.

- A person drafts, approves, and sends each letter through `correspondence.approve_and_send`. A system-drafted scope letter or estimate letter is still sent only by a person (rule 6).
- A status change to `ACKNOWLEDGED`, `CLARIFICATION`, `DENIED`, or `CLOSED_NO_RECORDS` requires a confirmed delivery of the matching correspondence kind. `transition()` checks this and writes the correspondence effect onto the status event. Only a clarification request or a scope clarification in its tolling form may open `CLARIFICATION`.
- If a first response went out through a channel this system never delivered, `services.record_external_initial_response()` records a named officer's attestation with channel, date, and evidence. It sends nothing, and no task may call it.

## Stage 6: collection

- **Vault counting (automatic, count only).** Under [AGENTS.md](../../AGENTS.md) rule 11, the intent counts for Gmail, Drive, and Chat run unattended. They never hold, collect, change status, or reach the requester. Drive and Chat are counted with count-only exports, not downloaded.
- **Vault export (human-only queue).** `vault_collections.queue_vault_collection` creates one durable task only after a person reviews the count and supplies the expected input digest. `queue_automatic_vault_collection` exists only when the in-app trust scope mode is `auto` and the count belongs to a finished automatic scoping session. It is the only other unattended Vault action, and it is restricted to that case.
- **Ingest (automatic).** Completed exports are ingested by background tasks into record items, with custodian metadata, and the resulting records wait in review.
- Supersession of an over-broad collection is a named-actor action with a reason (`collection_supersession.supersede_collection`).

## Stage 7: review and redaction

- **AI advisories (automatic, no legal effect).** Record responsiveness and redaction advisories are queued by `prepare_record_review_advisories` in bounded batches. The advisory task states that no legal outcome is applied.
- **Decisions (human-only).** `review.review_record` and the bulk review paths require a reviewer or Records Officer role. Only a person can mark a record responsive, non-responsive, duplicate, or withheld.
- **Redactions and withholding (human-only, rule 3).** Every redaction or withholding requires an `ExemptionCitation` foreign key at the database level. The RCW 42.56.210(3) exemption log is generated from those rows. Redaction proposals from AI are accepted or rejected by a person.
- Changing a record's review outcome invalidates its rendered redacted artifact so that stale bytes cannot be released.

## Stage 8: estimate

`estimates.estimate_request` computes a `RecordsEstimate` and stores every input behind it. It counts responsive records from reviewed records and from AI suggestions with measured agreement, applies the adopted fee schedule, and derives a completion date from recent review throughput. It applies only to `public_records` (rule 13). It changes neither the request nor the statutory estimate, and nothing reaches a requester from it.

- The interpretation-and-estimate letter can be drafted by the system (`prepare_estimate_letters`, off by default), but it is never approved, queued, or sent by the system (rule 6). A Records Officer approves and sends it, and delivery records the stated date as an `EstimateRevision`.
- `letters.revise_estimate` is the only way to revise an estimate. It requires a current human staff identity and a substantive reason, and no background task may call it. The `estimate_watchdog` task notifies officers as dates approach or pass, so a person must produce or file a reasoned revision.

## Stage 9: deposit and fee gates

A production deposit gate blocks package building and release until the deposit is recorded or lifted by a person. Any approved installment fee must be paid in full before release, and the release check enforces this. These gates are human-only: lifting a deposit gate (`fees.lift_deposit_gate`) takes a named actor and a reason, and a recorded deposit is entered by a person.

## Stage 10: release package and release

Release is split into two human-accountable steps so that preparation can be automatic without releasing anything.

1. **Build (Records Officer action; the work is automatic once started).** `release_package.build_release_package` opens an installment from every release-ready, unclaimed record, generates the exemption log when the installment has exemptions, and prepares the immutable, hash-verified package. It blocks with a named tab when a case is closed, a deposit is open, or no record is ready. It sends nothing.
2. **Release (human-only).** `production.release_installment` requires a current Records Officer, an open case (or a renewal of an expired link on a fulfilled case), a verified prepared snapshot that is rebuilt and compared before release, and a paid fee where one applies. A first release also needs the production deposit gate clear. If an officer asked for release approval, `release_approvals` blocks the release until a named approver (a Records Officer other than the one who asked) approves the exact package shown; approving releases and sends nothing. The release sets a scoped download token and an expiry.
3. **Notice (human-only).** `installments.release_installment_and_send_notice` releases and drafts the notice in one transaction, then a named person approves and sends it. If sending fails, the release stands and an `installment.release_notice_unsent` audit entry records that the notice did not go out.

Requesters download through a tokenized, sequence-scoped page. The page is available only while the installment is released and unexpired.

## Stage 11: closure

Every status change goes through `apps/records/services.transition()`, which runs under a row lock and writes an append-only `StatusEvent` and an audit row (rules 2 and 4). `transition()` also refuses to leave a closed status, and it applies clarification tolling when a clarification is left.

- **Fulfilled.** Reached when a completion-closure letter is delivered. The closure requires a Records Officer and a reason.
- **Denied, no responsive records, and not-a-records-request.** Each requires Records Officer authority and has its own workflow. Denial and no-records closures are tied to confirmed delivery of the matching letter.
- **Withdrawn and abandoned.** Any workflow staff role may record these through `services.close_case`, with a substantive reason. An open clarification is cancelled atomically with the closure.
- **Not a records request.** Closed through the email non-request closure, which verifies retained intake evidence. A label of `spam` or `non_request` closes a case automatically only when its in-app trust mode is `auto` (`intake_trust.auto_apply_intake_label`). Officers are emailed and can undo the closure with `reopen_request`.
- **Duplicate.** Closed only through `services.merge_requests`, which moves matched correspondence to the case of record first. A duplicate cannot be reopened.
- **Reopen.** `reopen_request` is the only way out of a closed status. It requires a named Records Officer and a written reason, and it may land only on `RECEIVED`, `GATHERING`, `REVIEW`, or `INSTALLMENT`, never on a correspondence-driven status, because reopening sends nothing.
- **Footage release (automatic, rule 7).** Closing a case triggers `tasks.release_due_footage_preservations`. A hold is released at closing for fulfilled, withdrawn, duplicate, and non-request closures, and one year after closing for denied, no-records, and abandoned closures. The release task is the only caller of `triage.release_preservation()`.

## Status model

```mermaid
stateDiagram-v2
    [*] --> received
    received --> acknowledged : acknowledgment delivered
    received --> clarification : clarification delivered
    acknowledged --> clarification : clarification delivered
    received --> gathering : staff transition
    acknowledged --> gathering : staff transition
    clarification --> gathering : clarification resolved
    gathering --> review : staff transition
    review --> installment : staff transition
    installment --> fulfilled : completion delivered
    review --> denied : denial delivered
    clarification --> closed_withdrawn : withdrawn
    clarification --> closed_abandoned : abandoned
    gathering --> closed_withdrawn : withdrawn
    gathering --> closed_abandoned : abandoned
    received --> closed_non_request : non-request closure
    gathering --> closed_no_records : no-records delivered
    review --> closed_duplicate : merged into case of record
    fulfilled --> gathering : reopened
    denied --> received : reopened
    closed_withdrawn --> received : reopened
```

The diagram shows the main paths, not every legal transition, and its edge labels summarize the guard each path needs rather than quoting code. `received` is the state at intake, and the statutory clock runs from it. Arrows into `acknowledged`, `clarification`, `denied`, and `closed_no_records` depend on a confirmed delivery of the matching correspondence (`transition()` refuses them otherwise). `fulfilled`, `denied`, `closed_withdrawn`, `closed_abandoned`, `closed_non_request`, `closed_no_records`, and `closed_duplicate` are the closed statuses (`services.CLOSED_STATUSES`), and `transition()` refuses to leave them; only `reopen_request` does, and it may land only on `received`, `gathering`, `review`, or `installment`, never on a correspondence-driven status.

## Where automation stops

| Action | Automatic? | Why |
| --- | --- | --- |
| Accepting an anonymous request | Yes | Rule 11, the sole anonymous write |
| Holding named footage | Yes | Rule 7, auto-hold always |
| Denying footage | Never | Rule 7, auto-deny never |
| Releasing footage holds | Yes, at closing or one year after a denial, no-records, or abandoned closure | Rule 7 |
| Day-5 acknowledgment | Yes, queued and confirmed by callback | Rule 6, the one statutory automated message |
| Submission receipt | Yes, non-statutory | Rule 6, cannot change status or satisfy the deadline |
| Estimate letter | Drafted by the system only | Rule 6, a person approves and sends |
| Estimate revision | No | Rule 6, a named person with a reason |
| Assigning a collection task | No, except urgent holds | Rule 8 |
| Vault export | No, except the trust-mode path | Rule 11 |
| Responsiveness and redaction decisions | No | Rule 3 and staff decisions |
| Release of records | No | Release and notice are human actions |
| Denial, no-records, fulfilment, and non-request closures | No | Legal determinations of a Records Officer |
| Withdrawal and abandonment | No, recorded by staff | Documentary closures with a written reason |

## Invariants and failure behavior

- **One request per submission.** Idempotency receipts and the request row commit together, so a retry cannot create a second legal request.
- **Fail closed on external failure.** A scanner, storage, or transport outage holds the item or delivery in a retryable state. Intake that cannot finish returns a 503 and leaves a failed receipt.
- **Status changes are attributable.** `transition()` locks the request, appends a status event, audits the change, and refuses to leave a closed status without `reopen_request`.
- **Clock accuracy.** A queued acknowledgment is not a delivered one. The request is not marked as acknowledged until the provider confirms.
- **Stale or partial work is surfaced.** A stalled footage hold degrades to URGENT manual instructions to facilities, and a failed safety-net queue notifies officers rather than failing silently.

## Configuration and operations

- `AUTO_ACK_SAFETY_NET` controls the day-5 acknowledgment in the app's configuration, not in the environment file. The Settings page explains the consequence to the district.
- `PRR_AI_ADVISORY_ENABLED`, `PRR_AI_AUTOMATIC_RECORD_REVIEW_ENABLED`, `PRR_AI_AUTOMATIC_ESTIMATE_LETTER_ENABLED`, and `PRR_AI_AUTOMATIC_SCOPE_LETTER_ENABLED` are in-app switches that are off by default.
- `PRR_TRUST_SCOPE_MODE` and the intake trust modes gate the two automatic Vault and non-request paths.
- Footage limits (`CAMERA_RETENTION_DAYS`, `CAMERA_HOLD_MAX_SPAN_DAYS`) are read through the configuration runtime.
- Scheduled work runs in Celery beat: the deadline watchdog and safety net run hourly, the footage sweeper every five minutes, and footage release hourly. See [Background Jobs](../architecture/background-jobs.md).

## Tests that matter

- `apps/records/tests/test_public_intake.py` covers the anonymous endpoint: token gating, honeypot, throttling, idempotent retries, and the failure path.
- `apps/records/tests/test_compliance.py` includes `test_no_automated_path_exists`, which fails if a task calls a human-only entry point such as estimate revision, camera exclusion, or closure drafting.
- Footage, reopen, merge, deadline, and installment tests cover the closure, release, and tolling rules named above.
