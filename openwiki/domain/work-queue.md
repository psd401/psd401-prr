---
type: Domain
title: Work Queue and Ownership
description: The apps.work_queue projection that tells staff who owns the next action on a case, message, collection, review, or fee - separate from legal status, correspondence transport, and personal read state. Covers WorkItem, WorkItemEvent, WorkItemReceipt, dispositions, source reconciliation, and the Inbox API.
tags: [domain, work-queue, inbox, assignment, ownership, adr-0003]
openwiki:
  roles: [domain, workflow]
  change_kinds: [work-assignment, disposition, reconciliation, inbox-queue]
  source_paths: [apps/work_queue/models.py, apps/work_queue/services.py, apps/work_queue/authorization.py, apps/work_queue/integration.py, apps/work_queue/source_reconciliation.py, apps/work_queue/reconciliation.py, apps/work_queue/tasks.py, apps/work_queue/triage_alerts.py, apps/api/resources/work_items.py]
  symbols: [WorkItem, WorkItemEvent, WorkItemReceipt, materialize_work_item, assign_work_item, set_work_item_disposition, set_no_action_required, reopen_work_item, handle_case_inbox_items, reconcile_source_work_items, lock_authorized_staff, schedule_source_work_item_reconciliation, WorkItemViewSet]
  test_paths: [apps/work_queue/tests/test_architecture.py, apps/work_queue/tests/test_domain.py, apps/work_queue/tests/test_concurrency.py, apps/work_queue/tests/test_reconciliation.py, apps/work_queue/tests/test_source_projections.py, apps/api/tests/test_work_items.py, apps/api/tests/test_case_inbox.py]
  invariants:
    - "A work item never changes request status, deadlines, clarification cycles, correspondence, or raw receipt evidence."
    - "Shared mutations require the current version and an actor-scoped idempotency key; an exact retry returns the original event before version checks."
    - "Personal read/unread state changes only the caller's receipt and does not increment the shared version."
    - "Reconciliation never overwrites an existing assignee and never fabricates an attributed Handled decision."
    - "At most one projection exists per (source_type, source_id, work_kind)."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.work_queue --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-eda836346dc43804561be7cb
    resource: repo://apps/api/resources/collection_tasks.py
  - id: openwiki-source-8554732335f499e3ee69cf05
    resource: repo://apps/api/resources/work_items.py
  - id: openwiki-source-452e9ae28c96b1aadce36119
    resource: repo://apps/api/tests/test_work_items.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-abdcb9e909ccb61c9e33bfe2
    resource: repo://apps/records/stages.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-c282c057e49b69e6eb0913a4
    resource: repo://apps/work_queue/authorization.py
  - id: openwiki-source-37d0897845ade8db6e946a3e
    resource: repo://apps/work_queue/integration.py
  - id: openwiki-source-8f2e935fbf5e0db3a4f1dec7
    resource: repo://apps/work_queue/migrations/0002_work_item_event_append_only.py
  - id: openwiki-source-3766cf143dbf24c541119a5c
    resource: repo://apps/work_queue/models.py
  - id: openwiki-source-e037d60b7f02dab505daf9f1
    resource: repo://apps/work_queue/reconciliation.py
  - id: openwiki-source-0ccdc588ce5513c8041de2be
    resource: repo://apps/work_queue/services.py
  - id: openwiki-source-1e5bb9646676a5fc3cc3dcac
    resource: repo://apps/work_queue/source_reconciliation.py
  - id: openwiki-source-af07a1e3926b3db549b64b68
    resource: repo://apps/work_queue/tasks.py
  - id: openwiki-source-8cf245eb6569a656bac46108
    resource: repo://apps/work_queue/tests/test_admin_and_migrations.py
  - id: openwiki-source-7f60460c586cc332e6da0902
    resource: repo://apps/work_queue/tests/test_case_inbox_handling.py
  - id: openwiki-source-6602aa4831051d4d7e674f4b
    resource: repo://apps/work_queue/tests/test_domain.py
  - id: openwiki-source-8368317188b542fb27bd6750
    resource: repo://apps/work_queue/tests/test_source_projections.py
  - id: openwiki-source-19b6737fb3f66d69df1214da
    resource: repo://apps/work_queue/triage_alerts.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
  - id: openwiki-source-4118108a3dc3b6a1f7b979ce
    resource: repo://config/test_settings.py
  - id: openwiki-source-454c9bcdde0b77b35e0fc994
    resource: repo://frontend/src/App.tsx
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Work Queue and Ownership

The work queue answers one operational question: **who owns the next action on
this item?** It is deliberately separate from the legal record. The governing
decision is [ADR 0003](../../docs/decisions/0003-work-queue-domain.md). A
request's `assigned_officer` stays the *case owner* (changed only through [accountability corrections](requests.md#accountability-corrections)); a `WorkItem` assignee owns
one next action and may be a different staff member whose current role allows
that kind of work. Case ownership, work assignment, personal read state, legal
status, and correspondence transport state are independent. A convenient UI
action never changes another one by implication.

A work item is a **derived projection**, not a source of truth. Each one points
at authoritative source evidence (a request, collection task, outbound draft,
record item, or inbound receipt) and records only who should act next and what
staff have decided about that next action. Projections can be rebuilt from their
sources at any time by reconciliation, and nothing in the work queue is allowed
to be the only copy of a legal fact.

## Models

| Model | Role |
|---|---|
| `WorkItem` | Current projection: `source_type`, `source_id`, `work_kind`, `assignee`, `disposition`, `version`, and no-action evidence. Unique on `(source_type, source_id, work_kind)`. |
| `WorkItemEvent` | Append-only, attributed history of created, assigned, reassigned, unassigned, dispositioned, reopened, read, unread, and reconciled changes. Each event also writes an audit row. |
| `WorkItemReceipt` | One user's mutable read state for one item. Its changes append their own event and audit evidence but do not bump `WorkItem.version`. |

Append-only history is enforced by the database, not only by the ORM. Migration
`0002_work_item_event_append_only` installs triggers that reject `UPDATE` and
`DELETE` on `WorkItemEvent` on PostgreSQL and SQLite. The same migration's reverse
step refuses to run once any work item, receipt, or event row exists, so
production correction is a forward fix.

Source records stay authoritative. `source_type` is a bounded vocabulary:
`request`, `correspondence`, `inbound_receipt`, `collection_task`, and
`record_item`. Work kinds are defined in `WorkItem.WorkKind`. Each kind has an
allowed role set in `_ROLES_BY_WORK_KIND` in
[`services.py`](../../apps/work_queue/services.py):

- Inbound mail kinds (`inbound_reply`, `email_intake`, `inbound_unmatched`,
  `inbound_candidate`, `inbound_ambiguous`, `inbound_quarantined`) and
  `request_action`, `fee_unpaid`, `correspondence_approval`: Records Officer only.
- `correspondence_draft` and `collection`: Records Officer or Department Liaison,
  limited to the assigned case scope (`_ASSIGNMENT_SCOPED_LIAISON_KINDS`). The same
  kinds define the liaison case scope in [google identity](../architecture/google-identity.md#liaison-case-scope).
- `record_review`: Records Officer or Reviewer. `second_review` keeps the same
  roles in the table, but the kind is retired (see below) and is never opened.
- `delivery_exception`: Records Officer or Application Admin. The admin receives
  only this operational kind, with no implied legal power.

## Dispositions

```mermaid
stateDiagram-v2
    [*] --> needs_attention
    needs_attention --> waiting : Waiting action
    needs_attention --> handled : Handled action
    waiting --> handled : Handled action
    needs_attention --> no_action_required : Records Officer decision
    waiting --> no_action_required : Records Officer decision
    needs_attention --> source_excluded : reconciliation
    waiting --> source_excluded : reconciliation
    handled --> needs_attention : reopen
    no_action_required --> needs_attention : reopen
    source_excluded --> needs_attention : reconciliation (source eligible again)
```

Caption: shared dispositions. Reconciliation can mark an item `source_excluded`
when authoritative evidence no longer makes it eligible; that state is
system-derived and is never recorded as a human `handled` decision.

- **Handled** and **Waiting** are the only two dispositions a person sets through
  `set_work_item_disposition`. Handled records `disposed_by`. The model's
  `is_terminal` property treats `handled`, `no_action_required`, and
  `source_excluded` as terminal. A terminal item must be reopened before it is
  redispositioned or assigned, so `assign_work_item` and `unassign_work_item`
  refuse terminal items unless the caller passes `allow_terminal`. The only such
  caller is the collection-task handoff, described below.
- **No action required** (`set_no_action_required`) is a reversible Records
  Officer decision. Its category is one of `courtesy_copy`,
  `duplicate_notification`, `informational_only`, `resolved_elsewhere`,
  `superseded`, or `not_a_records_request`. It is not a request closure and not a
  legal finding. The 10-2000 character reason stays in the role-gated work event;
  the global audit row keeps only the category, reason length, and SHA-256.
- **Reopen** (`reopen_work_item`) returns a disposed item to `needs_attention`.
  Only a terminal item can be reopened, and a `source_excluded` item cannot be
  reopened by a person; only reconciliation can bring it back.
- Model constraints (`work_queue_disposition_evidence_shape`,
  `work_queue_no_action_evidence_shape`) make the evidence shape a database rule.

## Mutations and idempotency

The shared mutations (assign, unassign, Handled or Waiting, no-action, reopen,
and read/unread) run in the service layer. Each takes a row lock on the work
item, authorizes the actor against the role set for the item's work kind, and
requires a positive `expected_version` and an actor-scoped idempotency key that
matches the service pattern. The role check is `lock_authorized_staff()`
([`authorization.py`](../../apps/work_queue/authorization.py)), which locks the
actor's user and group-membership rows before it compares roles. The pattern is
described with the other write-time checks in
[google identity](../architecture/google-identity.md#locked-authority-checks).

Retries are decided before version checks. A retry with the same actor, key, and
mutation fingerprint returns the stored event. A key reused for a different work
item or payload raises `IdempotencyConflict`. A stale version raises
`VersionConflict`, which the API returns as HTTP 409 with `version_conflict`,
`expected_version`, and `current_version`.

Read and unread are the exception to version bumping: they update only the
caller's `WorkItemReceipt`, and `expected_version` is optional for them. Team
state never changes as a side effect of reading.

`handle_case_inbox_items` is a separate, system-attributed path. It has no
`expected_version` or idempotency key. It marks a case's open requester-email rows
(`inbound_reply` and `email_intake`) Handled in one transaction, each with its own
event and audit entry, when the case closes or when a Records Officer chooses
"Mark caught up". Already disposed rows are left alone.

Bulk workflow metadata (`POST /api/staff/work-items/bulk-metadata/`) runs in one
transaction and is capped at **50 items**. Each work item may appear once. It
accepts only read, unread, assign, unassign, waiting, handled, and reopen;
No-action decisions, legal transitions, correspondence actions, and review
outcomes are excluded. If any listed id is outside the caller's role scope the
request returns 404 and nothing is applied.

## Projection, reconciliation, and failure behavior

Source processing creates or updates projections **after** source evidence
commits. [`integration.py`](../../apps/work_queue/integration.py) registers
`transaction.on_commit` callbacks that enqueue one single-source task each. A
projection lock or reconciliation therefore never runs inside the Gmail intake or
legal-write transaction, and a failure to enqueue cannot roll back committed
source evidence. `schedule_source_work_item_reconciliation()` returns early when
the `PRR_TEST_EAGER_SOURCE_WORK_RECONCILIATION` setting is false. The code default
is true; `config/test_settings.py` sets it to `False` so SQLite tests skip the
eager post-commit path. The dedicated source-projection tests
(`apps/work_queue/tests/test_source_projections.py`) turn it back on.

Because projections are derived, reconciliation is the repair mechanism. It
re-derives each projection's kind, eligibility, and exclusion from the current
source state, and it writes only work metadata.

- **Inbound receipts** (`reconcile_inbound_receipt`, in
  [`reconciliation.py`](../../apps/work_queue/reconciliation.py)) derive a route
  from the receipt's parsing, matching, quarantine, and delivery-status state:
  quarantined, failed or delayed delivery (`delivery_exception`), email intake,
  matched reply, candidate, ambiguous, or unmatched. Duplicate and non-exception
  delivery notifications have no route. A receipt with no route is excluded: a
  non-terminal existing projection becomes `source_excluded`, and a terminal one
  (Handled, No action required) is left unchanged. No projection is created for a
  routeless receipt. Unlike case work, an inbound projection's kind and request
  can change when its route changes, and an excluded inbound item becomes eligible
  again if its route comes back.
- **Case work** (`source_reconciliation.py`) has one function per source. A
  request yields `request_action` while it is received with no delivered initial
  response. A collection task yields `collection` while it is not complete. An
  outbound, non-automated correspondence still in Draft yields
  `correspondence_draft`. A record item yields `record_review` while it is
  unreviewed. When an eligible source stops being eligible, a non-terminal
  projection becomes `source_excluded`; a later eligible state reopens it. A
  case-source projection cannot move to a different public-records request.
- **Retired second review.** Second review of redactions was removed (decided by
  the CIO, 2026-12-15). `reconcile_record_item_work` never opens a
  `second_review` item. It retires any still-open legacy `second_review` projection
  for the record as `source_excluded`, so the scheduled backfill closes them. The
  enum value remains so historical rows and events still read.
- **Fee chips.** `unpaid_fee_watchdog` (daily at 07:15, in
  [`records/tasks.py`](../../apps/records/tasks.py)) creates `fee_unpaid` items for
  cases that owe a fee or deposit and excludes the open ones that no longer owe
  anything. It drafts, sends, and closes nothing.
- **Recurring backfill.** `reconcile-inbound-work-items` and
  `reconcile-case-work-items` run every five minutes from
  [`config/celery.py`](../../config/celery.py), with a limit of 250 per page. The
  case backfill starts at `requests` and, after each source finishes, chains to
  `collections`, `drafts`, and `records`.
- **Assignee rules.** Recurring reconciliation **never derives or overwrites an
  existing assignee**. Backfill passes `seed_assignee=False`, so a missing projection
  is created unassigned. Live post-commit hooks may seed an initial assignee from
  the source (the request's officer, a collection task's `assigned_to`, or a draft's
  creator), and only when they create the projection.
- **The explicit handoff.** The one source-to-work assignment write is in the
  collection-task API: when an Officer changes a task's `assigned_to`, the same
  locked, versioned assignment service runs in the source transaction, using an
  idempotency key derived from the task and the work item's version. This is the
  only caller that passes `allow_terminal=True`, so it can assign or unassign a
  collection item that is already terminal.
- **Case closure.** When a case closes, `records.services` calls
  `handle_case_inbox_items` if the closing actor holds the closure roles, with the
  reason `request_closed:<status>`. A closure without an accountable actor leaves the
  rows alone. The management command `retire_closed_case_inbox_rows` applies the same
  handling to existing rows.
- **Triage alerts.** `alert_waiting_inbound_triage_daily` runs on weekdays at 07:45.
  It counts inbound receipts still `needs_attention` as unmatched, candidate,
  ambiguous, or quarantined that have waited at least the configured number of
  business days (`PRR_INBOX_TRIAGE_ALERT_BUSINESS_DAYS`), and sends one
  `[INBOX TRIAGE]` alert for them
  ([`triage_alerts.py`](../../apps/work_queue/triage_alerts.py)).

For scheduling and the rest of the Celery beat table, see
[background jobs](../architecture/background-jobs.md).

## Where it surfaces

The REST projection is `WorkItemViewSet` at `/api/staff/work-items/`, defined in
[`apps/api/resources/work_items.py`](../../apps/api/resources/work_items.py). Its
role scope is applied in `role_scoped_work_items()`, which lets Records Officers see
everything and gives other roles only the kinds listed above.

- **Default list.** Without a `queue` or `disposition` parameter, the list returns
  only unresolved items (`needs_attention` or `waiting`). `disposition=all` or a
  single disposition value widens or narrows it; closed-out items are reached this
  way. A `queue` parameter cannot be combined with `disposition`.
- **Named queues.** `queue` accepts `personal`, `team`, `unassigned`, `waiting`,
  `critical`, `recently_changed`, `review`, and the `inbox_*` views. Work queues
  order by statutory urgency and next action; Inbox queues order by recent update.
  The Inbox message queues exclude messages on closed cases, and the counts endpoint
  uses the same definition.
- **Counts.** `GET /api/staff/work-items/counts/` returns the chip totals the staff
  frontend reads (`frontend/src/useQueueCounts.ts`).
- **Entry point.** The frontend route `/my-work` redirects to
  `/requests?focus=mine` ([`App.tsx`](../../frontend/src/App.tsx)), not to the Inbox.
  The staff-facing description of the Inbox is in
  [`docs/casework-staff-guide.md`](../../docs/casework-staff-guide.md).

The case stage rail in [`apps/records/stages.py`](../../apps/records/stages.py) is
a separate, read-only view. It counts open source work directly from collection
tasks, records, clarification cycles, deposit gates, and pending redaction
proposals, and it never reads `WorkItem` rows. It changes no status. The
[case workspace](case-workspace.md) is where a Records Officer acts on what the
Inbox shows.

## Change guidance

- Put a new work kind in `WorkItem.WorkKind`, `_ROLES_BY_WORK_KIND`, and a
  reconciliation function in `source_reconciliation.py` (or the inbound route in
  `reconciliation.py`). Add a migration, and update the named-queue and counts
  definitions if the kind should appear in one.
- Do not write a source-domain field from work code. Reconciliation and the
  projection services change only `WorkItem`, `WorkItemEvent`, `WorkItemReceipt`,
  and audit rows. If a change needs a legal effect, it belongs in the source service.
- Test concurrency changes with `test_concurrency.py` (PostgreSQL only), and
  stale-version and retry behavior with `apps/api/tests/test_work_items.py`. Changes to
  the append-only ledger or reversal guard belong with `test_admin_and_migrations.py`.
  Source-to-projection repair, including the retired second-review path, is covered
  by `apps/work_queue/tests/test_source_projections.py`.

Related: [Request lifecycle](requests.md) (legal status that work never changes),
[Correspondence](correspondence.md) (the inbound and draft sources),
[Case workspace](case-workspace.md) (where the Inbox leads a Records Officer),
[Background jobs](../architecture/background-jobs.md) (beat schedule for the
reconciliation and alert tasks), [Agent parity](../architecture/agent-parity.md).

Validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.work_queue --settings=config.test_settings`
and, for the API, `... test apps.api.tests.test_work_items`.
