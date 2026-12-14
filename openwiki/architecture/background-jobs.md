---
type: Architecture
title: Background Jobs and Staff Alerts
description: Celery beat schedule for the PSD401 PRR system, the watchdogs, recovery loops, and footage hold sweeper it runs, the heartbeat staleness rule that degrades stalled holds to URGENT manual instructions, and the staff alert path. Read before adding a periodic task, changing a watchdog, or touching alert delivery.
tags: [architecture, operations, celery, watchdog, scheduling, heartbeat, staff-alerts, footage]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-07T08:18:29.136Z
sources:
  - id: openwiki-source-ed88df3860643694c1cd5dfe
    resource: repo://apps/audit/migrations/0002_auditlog_append_only_trigger.py
  - id: openwiki-source-5fb28963aaa2392d30c0277f
    resource: repo://apps/configuration/prerequisites.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-97b6c22afd63fb30dcf93eac
    resource: repo://apps/correspondence/tasks.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-991c3302a730642b75f8f610
    resource: repo://apps/records/notifications.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-c2b7bbb756830d1f366c34c2
    resource: repo://apps/records/tests/test_footage.py
  - id: openwiki-source-af07a1e3926b3db549b64b68
    resource: repo://apps/work_queue/tasks.py
  - id: openwiki-source-19b6737fb3f66d69df1214da
    resource: repo://apps/work_queue/triage_alerts.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
generated: { by: "openwiki/0.9.0", at: "2026-12-07T08:18:29.136Z" }
---

# Background Jobs and Staff Alerts

PSD401 PRR runs background work on Celery with Redis. Celery beat, configured in
[`config/celery.py`](../../config/celery.py), is the single schedule. Every periodic job
either checks a legal deadline, recovers a stuck durable state, or repairs a derived work
queue. None of them makes a legal decision on its own.

## Why this exists

Statutory clocks (RCW 42.56) and correspondence delivery cannot depend on someone
remembering to run a check. The design keeps three rules:

- **Watchdogs only notify or queue.** A watchdog raises a staff alert, queues a durable
  record, or surfaces work. It never denies, closes, or changes a status. The automated
  acknowledgment is queued, and it takes legal effect only after the provider confirms
  delivery ([correspondence](../domain/correspondence.md#outbound)).
- **Recovery reconciles, it does not resend.** Stuck deliveries and stale scans are
  reclaimed under a lease. A reconciliation checks what the provider already did first.
- **Derived queues are rebuilt from source evidence.** Work-item backfills repair the
  Inbox and case queues from committed evidence. They never edit that evidence
  ([work queue](../domain/work-queue.md)).

A fourth rule governs footage holds. A hold that stalls must be visible to a person. The
sweeper turns it into URGENT manual instructions. It never lets the hold go quiet, and it
never marks the hold EXPIRED ([footage](../domain/footage.md)).

## Beat schedule

The schedule is `app.conf.beat_schedule` in `config/celery.py`. Each entry below names the
task it dispatches, which was checked against the task definition in its `tasks.py`.

| Schedule entry | Task (module) | Cadence | Owning page |
|---|---|---|---|
| `deadline-watchdog-hourly` | `apps.records.tasks.deadline_watchdog` | Hourly | [compliance](../domain/compliance.md) |
| `auto-acknowledge-safety-net` | `apps.records.tasks.auto_acknowledge_safety_net` | Hourly at :30 | [compliance](../domain/compliance.md) |
| `release-due-footage-preservations` | `apps.records.tasks.release_due_footage_preservations` | Hourly at :20 | [footage](../domain/footage.md) |
| `footage-hold-stall-sweeper` | `apps.records.tasks.sweep_stalled_footage_holds` | Every 5 minutes | [footage](../domain/footage.md) |
| `estimate-watchdog-daily` | `apps.records.tasks.estimate_watchdog` | Daily 07:00 | [compliance](../domain/compliance.md) |
| `unpaid-fee-watchdog-daily` | `apps.records.tasks.unpaid_fee_watchdog` | Daily 07:15 | [fees and deposits](../domain/fees-and-deposits.md) |
| `stall-detector-weekly` | `apps.records.tasks.stall_detector` | Mondays 07:30 | [requests](../domain/requests.md) |
| `poll-vault-exports` | `apps.records.tasks.poll_vault_exports` | Every 10 minutes; advances running Vault exports, reconciles stale ingest claims, and finishes Drive and Chat counts | [collection and Vault](../domain/collection-and-vault.md) |
| `prepare-record-review-advisories` | `apps.records.tasks.prepare_record_review_advisories` | Every 5 minutes, limit 25 | [advisory AI](../domain/advisory-ai.md) |
| `prepare-scope-letters` | `apps.records.tasks.prepare_scope_letters` | Every 10 minutes, limit 10; drafts only | [correspondence](../domain/correspondence.md#scope-conversation-letter) |
| `prepare-estimate-letters` | `apps.records.tasks.prepare_estimate_letters` | Hourly at :15, limit 10; drafts only | [estimates](../domain/estimates.md) |
| `build-pending-record-derivatives` | `apps.records.tasks.build_pending_record_derivatives` | Every 10 minutes, limit 25 | [record review](../domain/record-review-and-handling.md) |
| `poll-inbound-gmail` | `apps.correspondence.tasks.poll_inbound_gmail` | Every minute | [correspondence](../domain/correspondence.md#gmail-transport) |
| `reconcile-inbound-gmail` | `apps.correspondence.tasks.reconcile_inbound_gmail` | Hourly at :45 | [correspondence](../domain/correspondence.md#gmail-transport) |
| `recover-stuck-correspondence-deliveries` | `apps.correspondence.tasks.watch_stuck_correspondence_deliveries` | Every minute, limit 100 | [correspondence](../domain/correspondence.md#gmail-transport) |
| `recover-stale-correspondence-attachment-scans` | `apps.correspondence.tasks.requeue_stale_correspondence_attachment_scans` | Every minute | [correspondence](../domain/correspondence.md) |
| `recover-pending-correspondence-attachment-cleanups` | `apps.correspondence.tasks.requeue_pending_correspondence_attachment_cleanups` | Every minute | [correspondence](../domain/correspondence.md) |
| `recover-stale-inbound-quarantine-writes` | `apps.correspondence.tasks.requeue_stale_inbound_quarantine_writes` | Every minute | [correspondence](../domain/correspondence.md) |
| `alert-waiting-inbound-triage` | `apps.work_queue.tasks.alert_waiting_inbound_triage_daily` | Weekdays 07:45 | [work queue](../domain/work-queue.md) |
| `reconcile-inbound-work-items` | `apps.work_queue.tasks.reconcile_inbound_work_item_backfill` | Every 5 minutes, limit 250 | [work queue](../domain/work-queue.md) |
| `reconcile-case-work-items` | `apps.work_queue.tasks.reconcile_case_work_item_backfill` | Every 5 minutes, source `requests`, limit 250 | [work queue](../domain/work-queue.md) |

Two families chain themselves rather than relying on the schedule alone. A backfill that
returns a `next_cursor` re-enqueues itself with that cursor. The case backfill also walks
the sources in the order `requests`, `collections`, `drafts`, `records`
(`apps/work_queue/tasks.py`).

The beat schedule is tested: `test_the_sweeper_runs_on_the_beat_schedule` in
`apps/records/tests/test_footage.py` asserts that the sweeper task is registered in
`app.conf.beat_schedule`.

## Watchdog rules

- **Deadline watchdog** (`deadline_watchdog`, `apps/records/tasks.py`). Escalates a
  request that has no first response. A request with at most two business days left
  sends a WARNING to the records officers. A request with at most one business day left
  sends an URGENT alert that also copies the supervisor. An overdue request sends an
  OVERDUE alert with the supervisor copied, once per run. Only `public_records` matters
  are clocked ([matter kinds](../domain/matter-kinds.md)).
- **Safety-net acknowledgment** (`auto_acknowledge_safety_net`). Hourly. On the last day
  of an RCW 42.56.520 window with no human response, or on any day after it, it queues an
  automated acknowledgment. It reads the automatic-acknowledgment switch with
  `raise_on_store_error=True`, so an unreadable settings store fails the run visibly
  instead of skipping a due letter. Officers are notified that the net queued work, or
  that it could not queue. The request stays `received` until the provider success
  callback applies the effect.
- **Estimate watchdog** (`estimate_watchdog`). An estimated completion date is a
  commitment. Within three business days it raises an "approaching" alert. After the date
  it raises an "overdue" alert. The officer must then produce the records or file a
  reasoned revision through correspondence ([compliance](../domain/compliance.md)).
- **Unpaid-fee watchdog** (`unpaid_fee_watchdog`). Surfaces a case whose fee or deposit
  is unanswered. It closes nothing ([fees and deposits](../domain/fees-and-deposits.md)).
- **Stall detector** (`stall_detector`). Flags open requests with no recorded activity.
  Recent collection-task activity counts as activity, so a case being worked is not
  flagged; see `apps/records/tests/test_feature_audit_regressions.py`.

## Footage hold heartbeat and sweeper

A footage hold runs as a Celery task. While it runs, it keeps a marker and a heartbeat on
its `FootagePreservation` row. The sweeper uses that heartbeat to find a run that has
stopped, and it degrades the hold to URGENT manual instructions. This is the alerting
safeguard for footage: a stalled hold is never silent, and it is never EXPIRED.

- **Run marker.** `_start_hold_run` sets `hold_run_started_at` and `hold_heartbeat_at`
  when a run begins. The marker names the run. The run clears it when it finishes.
- **Heartbeat.** `_run_footage_hold` refreshes `hold_heartbeat_at` each time it claims
  a camera, before it calls Aware. A long district-wide run keeps heartbeating, so
  age alone never makes a run stale.
- **Staleness rule.** `FOOTAGE_HOLD_STALL_MINUTES` is 15. `sweep_stalled_footage_holds`
  runs every 5 minutes. It selects each non-released hold that is either still PENDING or
  carries a run marker, and whose heartbeat is older than 15 minutes.
- **Degradation.** A stale PENDING hold moves to `MANUAL` with a conditional update, and
  an URGENT notice goes to facilities and the supervisor. A stalled widen keeps the
  hold's state, clears its marker, and sends a widen-stopped URGENT notice. The sweeper
  writes only `MANUAL`. `EXPIRED` is a state the hold run sets when no camera retains
  the window, and the sweeper never writes it.
- **Final write.** A run's result is written only if the hold is still in the state the
  run began from and the run still owns its marker. If the sweeper already set a result,
  the run's write is lost and the run records `footage.hold_result_superseded` in the
  audit log. `execute_footage_hold` also has a `finally` step that moves any PENDING
  hold to `MANUAL`.

```mermaid
flowchart TD
    A[Hold run starts: marker and heartbeat set] --> B[Heartbeat refreshed before each camera claim]
    B --> C{Run finishes?}
    C -->|yes| D[Conditional final write, marker cleared]
    C -->|crash or stop| E[Heartbeat stops]
    E --> F[Sweeper every 5 minutes]
    F --> G{Heartbeat older than 15 minutes?}
    G -->|no| H[Left alone]
    G -->|yes, PENDING| I[MANUAL, URGENT manual instructions to facilities]
    G -->|yes, widen| J[State kept, marker cleared, URGENT widen-stopped notice]
```

Caption: a stalled footage hold reaches a person as URGENT manual instructions. The
sweeper moves a stale PENDING hold to MANUAL, and it never writes EXPIRED.

Release is a separate hourly job. `release_due_footage_preservations` runs at :20 and is
the only automated caller of `triage.release_preservation`. It skips a hold while a run
still owns its marker. It releases holds whose request is closed and whose wait is over,
and it retries any bookmark delete that Aware has not confirmed (`RELEASE_FAILED`). Each
hold commits on its own, so one failure does not stop the others.

## Staff alerts

Internal operational mail goes through `apps/records/notifications.py`. It is separate
from requester correspondence and shares only the Gmail transport. Alerts carry no
statutory effect.

Three settings control delivery, and all are read through [configuration](configuration.md):

- `PRR_STAFF_NOTIFICATIONS_ENABLED` is the delivery gate for staff alerts. It defaults off
  and requires `PRR_GMAIL_ENABLED`. Turning it on is refused until
  `PRR_STAFF_NOTIFICATION_RECORDS_OFFICERS` lists at least one address
  (`staff_notification_recipients_configured` in `apps/configuration/prerequisites.py`).
- `PRR_STAFF_NOTIFICATION_RECORDS_OFFICERS` is the recipient list for records-officer alerts.
- `PRR_STAFF_NOTIFICATION_SUPPRESSION_SECONDS` sets the window of the cache-backed
  dedupe key. Production should use shared Redis so the dedupe key is shared across
  processes.

- `enqueue_staff_notification` builds the payload and schedules a Celery send with
  bounded retry for transport failures. Named helpers (`notify_deadline`,
  `notify_estimate`, `notify_stalled`, `notify_footage_manual_hold`,
  `notify_collection_task`, `notify_inbound_mailbox`, and others) map one signal each.
- The signal set is `SIGNAL_TYPES` in that module. It covers deadline, estimate, stall,
  footage, collection, intake auto-applied, correspondence-effect failure, and inbound-mail
  signals.
- A cache-backed dedupe key stops repeated watchdog runs from resending an unchanged
  alert. When the send task finds a runtime gate blocking the alert, it releases that key
  so a later run can retry.
- Each send, block, failure, and suppression writes an audit entry. Audit entries carry
  the signal type, recipients, and reason, but not the message body. The audit ledger is
  append-only: a database trigger rejects updates and deletes
  (`apps/audit/migrations/0002_auditlog_append_only_trigger.py`). Alerts never edit or
  remove an earlier audit row.
- Alert bodies are plain-text templates under `templates/notifications/`, such as
  `deadline.txt`, `footage_manual_hold.txt`, and `collection_task.txt`. The call sites pass
  them as `template_name`: `apps/records/notifications.py` for the case and footage signals,
  `apps/correspondence/gmail_sync.py` for inbound failure, quarantine, and recovery mail, and
  `apps/work_queue/triage_alerts.py` for the daily triage alert. These are internal staff
  messages, separate from the requester wording in `templates/correspondence/`
  ([correspondence](../domain/correspondence.md#template-registry)).

```mermaid
flowchart TD
    A[Watchdog or service calls notify_*] --> B[build_notification payload]
    B -->|build fails| X[Return false, log warning]
    B --> C{Runtime gate}
    C -->|staff notifications disabled| D[Audit blocked, return false]
    C -->|Gmail disabled| D
    C -->|non-production recipient outside allowlist| D
    C -->|passes| E{Dedupe key already set?}
    E -->|yes| F[Return none, no send]
    E -->|no| G[Schedule Celery send with bounded retry]
    G --> H[Gmail transport sends the internal message]
```

Caption: a staff alert passes runtime gates and a dedupe check before it reaches the
Gmail transport. Blocked alerts are audited without the message body.

## Gmail poll telemetry

The `poll_inbound_gmail` task (`apps/correspondence/tasks.py`) reports every poll
outcome through `publish_inbound_poll_metrics()` in
`apps/correspondence/gmail_observability.py`, under the CloudWatch namespace
`PSD401/PRR`. The task returns the poll result unchanged, and the metric call runs
either way.

- **Success.** Publishes a health value (1 only when the poll returned status `ok`),
  an inbound-enabled value, the poll duration, and counts of received, deduplicated,
  and label-failure messages.
- **Failure.** Publishes a failure count with a bounded category: a sanitized Gmail
  failure category when one applies, or `permission_denied`, `validation_error`,
  `database_error`, or `internal_error`. The original exception is re-raised.
- **Privacy.** Metrics carry no message or mailbox identifiers.
- **Gates.** Telemetry runs only while `PRR_CLOUDWATCH_METRICS_ENABLED` is on, so a
  disabled setting makes no AWS call. The module treats a running poller with inbound
  intake disabled as unhealthy, so an accidental kill-switch change does not look
  green. A telemetry failure is logged and never changes the poll outcome.

The production alarm built on these metrics is described in
[AWS production release](../operations/aws-deployment.md). Settings are read through
[configuration](configuration.md).

Focused tests: `apps/correspondence/tests/test_gmail_observability.py`
(`test_success_publishes_health_counts_and_duration_without_mailbox`,
`test_provider_failure_uses_bounded_category_and_unhealthy_value`,
`test_disabled_telemetry_makes_no_aws_call`,
`test_metric_failure_is_logged_without_masking_poll_result`,
`test_task_reports_failure_then_reraises_original_error`). Minimal validation:
`PYTHON_DOTENV_DISABLED=1 python manage.py test apps.correspondence.tests.test_gmail_observability --settings=config.test_settings`.

## Change guidance

- Add a periodic job in `config/celery.py`, and keep its task in the owning app's
  `tasks.py`. Make the task idempotent: repeated runs must not repeat an alert, a queued
  delivery, or a work item.
- Recovery tasks must claim work under a lease and check provider state before any
  resend. Do not add a path that re-sends a delivery without that check
  ([correspondence](../domain/correspondence.md#gmail-transport)).
- A long-running task that owns a durable state should heartbeat, and the sweeper should
  degrade it to URGENT manual instructions when the heartbeat goes stale. It must not
  silence the state or mark it EXPIRED.
- A new staff alert needs a `SIGNAL_TYPES` entry, a `notify_*` helper, and a template. It
  must not carry requester identity or case content beyond the request number.
- Focused tests: `apps/records/tests/test_compliance.py` (deadline, estimate, and
  safety-net watchdogs), `apps/records/tests/test_feature_audit_regressions.py` (stall
  detection), `apps/records/tests/test_footage.py` (footage hold sweeper and beat
  registration), `apps/records/tests/test_staff_notifications.py` (alert delivery and gates),
  `apps/correspondence/tests/test_internal_gmail_poller.py` (poller and beat registration),
  and `apps/work_queue/tests/` (work-item backfills).
- Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_compliance apps.records.tests.test_staff_notifications --settings=config.test_settings`.
  Run the full `apps` suite only when a change touches a shared runtime gate such as
  `runtime.get()` ([configuration](configuration.md)).

## Related concepts

- [Compliance](../domain/compliance.md): the statutory clock and watchdog rules the schedule enforces.
- [Footage](../domain/footage.md): the footage hold, release, and manual-hold lifecycle the sweeper protects.
- [Requester correspondence](../domain/correspondence.md): the delivery recovery and Gmail poll loops.
- [Work queue](../domain/work-queue.md): the inbound and case backfills that rebuild the Inbox.
- [Configuration](configuration.md): the runtime switches each job reads.
- [Deployment](../operations/deployment.md): how the worker and beat processes run.
