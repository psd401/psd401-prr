import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
app = Celery("psd401_prr")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "clear-expired-sessions": {
        "task": "apps.records.tasks.clear_expired_sessions",
        "schedule": crontab(hour=3, minute=40),
    },
    "prepare-missing-request-intents": {
        "task": "apps.records.tasks.prepare_missing_request_intents",
        "schedule": crontab(minute="5,25,45"),  # a few readings at a time
    },
    "sync-district-directory": {
        "task": "apps.records.tasks.sync_district_directory",
        "schedule": crontab(hour=5, minute=10),
    },
    "send-daily-digest": {
        "task": "apps.records.tasks.send_daily_digest",
        "schedule": crontab(day_of_week="mon-fri", hour=7, minute=5),
    },
    "remind-upload-invites": {
        "task": "apps.records.tasks.remind_upload_invites",
        "schedule": crontab(day_of_week="mon-fri", hour=8, minute=0),
    },
    "deadline-watchdog-hourly": {
        "task": "apps.records.tasks.deadline_watchdog",
        "schedule": crontab(minute=0),  # hourly; cheap and the stakes are high
    },
    "poll-vault-exports": {
        "task": "apps.records.tasks.poll_vault_exports",
        "schedule": crontab(minute="*/10"),
    },
    "prepare-record-review-advisories": {
        "task": "apps.records.tasks.prepare_record_review_advisories",
        "schedule": crontab(minute="*/5"),
        "kwargs": {"limit": 25},
    },
    "prepare-scope-letters": {
        "task": "apps.records.tasks.prepare_scope_letters",
        "schedule": crontab(minute="*/10"),  # drafts only, never sends
        "kwargs": {"limit": 10},
    },
    "prepare-estimate-letters": {
        "task": "apps.records.tasks.prepare_estimate_letters",
        "schedule": crontab(minute=15),  # hourly; drafts only, never sends
        "kwargs": {"limit": 10},
    },
    "build-pending-record-derivatives": {
        "task": "apps.records.tasks.build_pending_record_derivatives",
        "schedule": crontab(minute="*/10"),
        "kwargs": {"limit": 25},
    },
    "check-burned-redactions": {
        "task": "apps.records.tasks.check_burned_redactions",
        "schedule": crontab(minute="5-55/10"),  # each file once; read-only
    },
    "release-due-footage-preservations": {
        "task": "apps.records.tasks.release_due_footage_preservations",
        # hourly at :20, offset from the :00/:15/:30/:45 jobs; Aware deletes
        # that failed are retried on every run
        "schedule": crontab(minute=20),
    },
    "auto-acknowledge-safety-net": {
        "task": "apps.records.tasks.auto_acknowledge_safety_net",
        "schedule": crontab(minute=30),  # hourly at :30, offset from watchdog
    },
    "recover-stuck-correspondence-deliveries": {
        "task": (
            "apps.correspondence.tasks."
            "watch_stuck_correspondence_deliveries"
        ),
        "schedule": crontab(minute="*"),
        "kwargs": {"limit": 100},
    },
    "recover-stale-correspondence-attachment-scans": {
        "task": (
            "apps.correspondence.tasks."
            "requeue_stale_correspondence_attachment_scans"
        ),
        "schedule": crontab(minute="*"),
    },
    "recover-pending-correspondence-attachment-cleanups": {
        "task": (
            "apps.correspondence.tasks."
            "requeue_pending_correspondence_attachment_cleanups"
        ),
        "schedule": crontab(minute="*"),
    },
    "recover-stale-inbound-quarantine-writes": {
        "task": (
            "apps.correspondence.tasks."
            "requeue_stale_inbound_quarantine_writes"
        ),
        "schedule": crontab(minute="*"),
    },
    "poll-inbound-gmail": {
        "task": "apps.correspondence.tasks.poll_inbound_gmail",
        "schedule": crontab(minute="*"),
    },
    "reconcile-inbound-gmail": {
        "task": "apps.correspondence.tasks.reconcile_inbound_gmail",
        "schedule": crontab(minute=45),  # hourly, offset from the :00/:30 jobs
    },
    "alert-waiting-inbound-triage": {
        "task": "apps.work_queue.tasks.alert_waiting_inbound_triage_daily",
        "schedule": crontab(day_of_week="mon-fri", hour=7, minute=45),
    },
    "reconcile-inbound-work-items": {
        "task": "apps.work_queue.tasks.reconcile_inbound_work_item_backfill",
        "schedule": crontab(minute="*/5"),
        "kwargs": {"limit": 250},
    },
    "reconcile-case-work-items": {
        "task": "apps.work_queue.tasks.reconcile_case_work_item_backfill",
        "schedule": crontab(minute="*/5"),
        "kwargs": {"source": "requests", "limit": 250},
    },
    "estimate-watchdog-daily": {
        "task": "apps.records.tasks.estimate_watchdog",
        "schedule": crontab(hour=7, minute=0),
    },
    "unpaid-fee-watchdog-daily": {
        "task": "apps.records.tasks.unpaid_fee_watchdog",
        "schedule": crontab(hour=7, minute=15),
    },
    "stall-detector-weekly": {
        "task": "apps.records.tasks.stall_detector",
        "schedule": crontab(day_of_week="mon", hour=7, minute=30),
    },
    "footage-hold-stall-sweeper": {
        # A PENDING hold past 15 minutes goes URGENT manual (rule 7).
        "task": "apps.records.tasks.sweep_stalled_footage_holds",
        "schedule": crontab(minute="*/5"),
    },
}
