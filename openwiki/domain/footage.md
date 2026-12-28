---
type: Domain
title: Footage Preservation
description: Camera footage preservation for PSD401 public records requests. Covers footage detection at intake, automatic per-camera Aware bookmark holds, scope notices, Records Officer widening, camera exclusion and hand-made bookmark recording, automatic release after closing, and the failure path that degrades to urgent manual facilities instructions. Auto-hold always, never auto-deny.
tags: [domain, footage, cameras, avigilon, preservation, legal-hold]
openwiki:
  roles: [domain, integration]
  change_kinds: [footage-hold, camera-exclusion, camera-widening, footage-release, retention-window]
  source_paths: [apps/records/triage.py, apps/records/tasks.py, apps/records/footage_sites.py, apps/records/intake.py, apps/records/services.py, apps/records/models.py, apps/integrations/avigilon/client.py, apps/api/resources/preservations.py, apps/records/notifications.py, config/celery.py, docs/custodian-gap-analysis.md]
  symbols: [FOOTAGE_KEYWORDS, triage_footage, execute_footage_hold, sweep_stalled_footage_holds, widen_preservation, exclude_camera, record_bookmark, release_preservation, release_due_footage_preservations, PRA_SUIT_WINDOW, FootagePreservation, CameraHold, PreservationViewSet, create_bookmark_hold, delete_bookmark]
  test_paths: [apps/records/tests/test_footage.py, apps/records/tests/test_footage_sites.py, apps/records/tests/test_feature_audit_regressions.py, apps/records/tests/test_compliance.py, apps/api/tests/test_preservations.py, apps/api/tests/test_human_only_handoffs.py, apps/integrations/avigilon/tests/test_bookmarks.py]
  invariants:
    - "Footage that may still exist is held automatically; no code path denies footage automatically. Outcomes with no footage route to human adequate-search review, never to a denial."
    - "A camera counts as held only when Aware confirms stored footage covering at least 95 percent of the requested window on every head; anything less is a gap that a human reviews."
    - "Only a current Records Officer may exclude a camera, record a hand-made bookmark, or widen a hold, each with a substantive reason. No background task calls exclude_camera."
    - "Release is automatic and runs only through tasks.release_due_footage_preservations, the sole automated caller of triage.release_preservation."
    - "One FootagePreservation exists per request, so intake retries never enqueue a second broad hold."
    - "A hold run never leaves its preservation PENDING: a finally clause and a 15-minute heartbeat sweeper move a stalled run to MANUAL with an urgent notice."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_footage apps.api.tests.test_preservations --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-efe41220e18b7e58dcafae7f
    resource: repo://apps/api/resources/preservations.py
  - id: openwiki-source-1c7f4058dc06b793fdd2a251
    resource: repo://apps/integrations/avigilon/client.py
  - id: openwiki-source-e7330dec6f8ae693a0e02064
    resource: repo://apps/integrations/avigilon/tests/test_client_security.py
  - id: openwiki-source-621206b723c1d261dcc15e43
    resource: repo://apps/integrations/avigilon/tests/test_session.py
  - id: openwiki-source-a3379a8116d84427ffc8c024
    resource: repo://apps/records/footage_sites.py
  - id: openwiki-source-be3aaba2b7c353a5d67e3660
    resource: repo://apps/records/intake.py
  - id: openwiki-source-50847984d74a9dff215bb959
    resource: repo://apps/records/management/commands/verify_alta.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-991c3302a730642b75f8f610
    resource: repo://apps/records/notifications.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-2ec205c58941db7b43afb1f9
    resource: repo://apps/records/triage.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
  - id: openwiki-source-a1a0bba855f0eb10f58fa4ed
    resource: repo://docs/custodian-gap-analysis.md
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Footage Preservation

Camera footage requests get preservation-first handling. The guard is
**auto-hold always, auto-deny never**, as stated in rule 7 of
[`AGENTS.md`](../../AGENTS.md). A footage request is held automatically. There is no
auto-denial path: no code path denies footage automatically, and none may be added. When a hold cannot be placed,
or is narrower than the request, a person is told at once.

Three decisions stay with people. Widening is a direct action by a Records Officer
through `triage.widen_preservation()`. Camera exclusion and recording a hand-made
bookmark are human-only, with a reason, through `triage.exclude_camera()` and
`triage.record_bookmark()`. Release is automatic and runs only through
`tasks.release_due_footage_preservations`.

The policy and decision table live in the module docstring of
[`apps/records/triage.py`](../../apps/records/triage.py). Execution lives in
[`apps/records/tasks.py`](../../apps/records/tasks.py), and the Aware adapter is in
[`apps/integrations/avigilon/client.py`](../../apps/integrations/avigilon/client.py).
Denial and adequate-search rules are described in [compliance](compliance.md). The
background job layer is described in [background jobs](../architecture/background-jobs.md).

## Core principle

A late hold destroys evidence, and an automatic denial performs no search. So the
system holds first and leaves every decision about the response to a person. The
design rationale in the `triage.py` docstring ties this to RCW 42.56.100, which
requires records responsive to a pending request to be preserved, and to the
Neighborhood Alliance adequacy standard, which an automatic denial would fail.

The custodian gap analysis in
[`docs/custodian-gap-analysis.md`](../../docs/custodian-gap-analysis.md) is a
coverage design record. It places Avigilon Alta, like Google Vault, among the
automated connectors, and every other vendor system among registry-routed manual
tasks. It does not set hold or denial rules.

## Detection and intake

`intake.py` calls `triage_footage(prr)` before it calls `route_to_systems(prr)` and
before attachments are persisted. The comment there says the footage hold happens
before anything else.

- `is_footage_request()` matches `FOOTAGE_KEYWORDS` in the request description as
  whole words, case-insensitively. The keywords are footage, video, camera, cctv,
  surveillance, recording, and recorded. A non-footage request returns `None`.
- `triage_footage()` is idempotent. The one-to-one `FootagePreservation` row for a
  request is the durable boundary. A retry returns the existing row and never
  enqueues a second broad hold.
- `extract_dates()` reads ISO dates, `M/D/YYYY`, and `Month D, YYYY` from the
  description. The requested window runs from the first date through the last,
  covering whole calendar days in the district timezone. The stored window is that
  requested window and is not clamped to the retention setting. Only the span cap
  below shortens it, and the clipped window is what the hold stores.
- If no date parses, the window is the full retention period through now. The
  detected-dates note says a human must refine it.

`route_to_systems()` in the same module is separate from footage holds. A registry
system flagged `urgent_hold` gets a manual `CollectionTask` at once, with an
immediate preservation notice. Every other matching system becomes a
`CollectionSuggestion` that a Records Officer approves or dismisses. Neither path
creates an Aware bookmark. The routing scope is described in
[collection and Vault](collection-and-vault.md).

## Scope: sites and cameras

Aware has no site field on a camera. Each camera belongs to a device group, and
`footage_sites.py` maps the building names and short forms people write in a request
to those group codes. The table is the single source for this mapping, and each code
carries a citable source. Abbreviations match only when written in capitals, and
common acronyms are left out on purpose. A region or city name never resolves to a
site. A false match would hold the wrong building, so the table errs toward the
missed match. When a request names no site at all, a missed match therefore falls
back to a district-wide hold. When it names another site, only the recognized site
is held, and a human must widen the hold.

- **Named sites.** When the description names one or more sites, the hold covers the
  cameras in those Aware groups only. `site_codes` records them. The request
  description is never edited after intake, so the resolution can be reproduced from
  it. A site whose camera sits in the same building as a second group resolves to
  both groups.
- **No site named.** The hold covers every camera district-wide.
- **Narrowed scope is announced.** A named-site hold, or one whose span was clipped,
  is narrower than the request. `record_scope_narrowed()` writes a `HOLD SCOPE`
  timeline entry and sends an URGENT `footage.hold_scope_narrowed` notice. Only a
  human can widen it.
- **Span cap.** A date span longer than `CAMERA_HOLD_MAX_SPAN_DAYS` is clipped. If
  the retained part alone reaches the cap, the oldest retained days are held.
  Otherwise the most recent days are held. The clip is announced as a narrowed scope.

`CAMERA_RETENTION_DAYS` is app-managed configuration read through `runtime.get()`,
as described in [configuration](../architecture/configuration.md). It sets the
retention floor used for the no-date window and for the note on pre-retention
windows. It does not decide whether a request gets a hold. While Aware cannot be
read, a window that predates this floor only adds a note to the manual hold. It never
becomes EXPIRED.

## Hold execution

`triage_footage()` creates the preservation as `PENDING`, writes the audit row, and
enqueues `execute_footage_hold` with `transaction.on_commit`, so a worker never reads
an uncommitted row. `execute_footage_hold` always ends with `_never_leave_pending`.

`_run_footage_hold` does the work in this order:

1. Read the Aware camera list and, when sites are named, the device groups. A read
   failure degrades the hold (see the failure path below).
2. Resolve scope. A named site with no Aware device group is reported as missing. A
   named site with a group but no cameras is reported as empty.
3. For each in-scope camera, serially, `get_or_create` the `CameraHold` row. A camera
   that already has a bookmark id, or is excluded, is skipped. Otherwise the camera is
   claimed with a conditional update before any Aware call, so two runs never
   bookmark one camera.
4. `_hold_one_camera()` handles the camera. A device that Aware reports as recording
   no video is recorded `NO_VIDEO` with no bookmark (see below). Otherwise the
   bookmark starts at the later of the window start and that camera's oldest retained
   footage (`pruned_to`). Retention is per camera, not one setting. If the oldest
   retained footage is at or after the window end, the camera is `NOT_RETAINED` and no
   bookmark is created.
5. `create_bookmark_hold()` makes one Aware bookmark for the camera with no expiry.
   The bookmark has one entry per active head and is view-only. The bookmark id is
   saved before anything else can fail, so a later rerun never creates a second one,
   and a release can still delete it.
6. Coverage is read back from Aware's store timeline for each head. The camera is
   `HELD` only when every head is verified and at least 95 percent of the window is
   stored. Otherwise it is `GAP`. A head that reports no stream is an uncovered head,
   so the camera is a gap. A failed create is `FAILED`. A create that may have landed
   is also marked, and staff are told to check Aware for it.
7. The roll-up sets the preservation state, and the run writes the timeline note and
   the notices described below.

Each run heartbeats at every camera, and `hold_run_started_at` marks it as in
progress. A run writes its result only if the preservation is still in the state it
started from (`_finish_hold_run`). If the sweeper has already set MANUAL, the run
loses the race and records `footage.hold_result_superseded`.

If the preservation is released while a run is still bookmarking, which can only
happen after the sweeper has cleared that run's marker, the run stops after the
current camera. It marks that camera's bookmark `RELEASE_FAILED` so the next release
deletes it (`_released_during_run`).

### Roll-up

The preservation is `HELD` only when every non-excluded camera other than
`NO_VIDEO` is `HELD`, and no named site is missing or empty. A `NO_VIDEO` camera does
not make a hold partial by itself. If at least one camera is bookmarked (`HELD` or
`GAP`) but the hold is not complete, the state is `PARTIAL`. Gaps, failures, pending
cameras, `NOT_RETAINED` cameras, and missing or empty named sites all count as not
complete. If nothing is bookmarked, the outcome is `EXPIRED` or `MANUAL` as described
in the next section.

```mermaid
flowchart TD
    A["Intake: description matches footage keywords"] --> B["triage_footage creates one FootagePreservation as PENDING"]
    B --> C["On commit, execute_footage_hold is queued"]
    C --> D{"Aware camera list readable and not empty?"}
    D -- "no" --> E["MANUAL and URGENT facilities notice"]
    D -- "yes" --> F{"Any camera in scope?"}
    F -- "no, a named site has no device group" --> E
    F -- "no, named sites have no cameras" --> G["NO_CAMERAS and adequate-search review"]
    F -- "yes" --> H["Per camera: claim, bookmark, read back coverage"]
    H --> I{"Roll-up across in-scope cameras"}
    I -- "every camera held and no site missing" --> J["HELD"]
    I -- "something bookmarked and anything short or failed" --> K["PARTIAL and URGENT notice naming each short camera"]
    I -- "nothing bookmarked and no failure" --> L["EXPIRED and adequate-search review, no response drafted"]
    I -- "nothing bookmarked and some camera failed" --> E
```

Caption: the first-run decision path in `_run_footage_hold`. Widening and the sweeper
use the same roll-up and notices.

## Outcome states

| State | When | What the system sends or records |
|---|---|---|
| `HELD` | Every in-scope camera other than `NO_VIDEO` is held, and no named site is missing or empty | Completion timeline entry and notice |
| `PARTIAL` | At least one camera is bookmarked (held or gap), and the hold is not complete | URGENT notice naming each short camera |
| `NO_CAMERAS` | Every named site has no Aware cameras, nothing else is in scope, and no site lacks a device group | Adequate-search review and URGENT notice. Never described as held |
| `EXPIRED` | No camera is bookmarked, no camera failed, and no named site lacks a device group. Each camera reports no retained footage for the window, or no video | Adequate-search review checklist. No requester response is drafted or queued |
| `MANUAL` | Aware cannot be read, returns zero cameras, no camera is bookmarked and some camera failed, a named site has no Aware device group and nothing else is in scope, a run stalls, or a run stops before finishing | URGENT facilities instructions, with the reason and error |

Two notes keep the outcomes honest. An EXPIRED outcome is decided after Aware reports
each camera's retention, never before. A window that predates the retention setting
does not become EXPIRED on a failed camera read. The notice says that some cameras
may keep footage longer and must be checked in Aware.

A named site with no Aware cameras, when other cameras are also in scope, gets the
same adequate-search review and URGENT notice. The preservation then cannot be `HELD`.

If some cameras are not retained, `record_not_retained_review()` queues the
adequate-search checklist for those cameras, and the preservation keeps its state.
The checklist tells staff to check other users' bookmarks on those devices, since
they may still hold older footage.

The `preservation_confirmation_text()` helper writes one sentence describing what
Aware confirmed. It is built only for `HELD` and `PARTIAL` preservations, counts only
cameras with a confirmed bookmark, and is read-only. A person chooses whether to copy
it into correspondence, and it is never sent automatically.

### Cameras without video

A device that Aware reports as recording no video (`supportsVideo` false) and as not
placed (live status `UNPLACED`) keeps a `NO_VIDEO` row. It has no bookmark and gets no
URGENT notice. The row stays on the Preservations page and in the status note until a
person checks Aware and excludes it with a reason. A device flagged as recording no video
but reported as placed is still held as usual. Both signals must agree before a camera
is treated as having nothing to bookmark. Exclusion is never automatic for these rows. This rule was set by a Records Officer decision recorded in
[`AGENTS.md`](../../AGENTS.md), rule 7.

## Lifecycle states

The preservation states are summarized below. Widening and exclusion do not add
preservation states. A widen re-runs the roll-up and keeps the state it started from
until the run finishes. A hand-made bookmark recorded on a `MANUAL` hold moves it to
`PARTIAL`. A release moves the preservation to `RELEASED`.

```mermaid
stateDiagram-v2
    [*] --> PENDING: intake queues the hold
    PENDING --> HELD: every camera held
    PENDING --> PARTIAL: some camera short or failed
    PENDING --> NO_CAMERAS: named sites have no cameras
    PENDING --> EXPIRED: no camera retains the window
    PENDING --> MANUAL: Aware unavailable or run stalled
    HELD --> PARTIAL: widen adds a short camera
    MANUAL --> PARTIAL: hand-made bookmark recorded
    HELD --> RELEASED: request closed and wait is over
    PARTIAL --> RELEASED: request closed and wait is over
    RELEASED --> [*]
```

Caption: the preservation states in `FootagePreservation.State`. Only `HELD` and
`PARTIAL` are releasable automatically. `MANUAL`, `NO_CAMERAS`, and `EXPIRED` have no
automatic exit, and a human owns them.

Each camera has its own state, which exclusion, hand-made bookmark recording, and
release change:

```mermaid
stateDiagram-v2
    [*] --> PENDING: row created before the Aware call
    PENDING --> HELD: bookmark with full verified coverage
    PENDING --> GAP: bookmark with short or unverified coverage
    PENDING --> NOT_RETAINED: no footage for the window, no bookmark
    PENDING --> NO_VIDEO: device records no video, no bookmark
    PENDING --> FAILED: create refused or uncertain
    FAILED --> HELD: hand-made bookmark read back in full
    FAILED --> GAP: hand-made bookmark read back short
    HELD --> RELEASE_FAILED: exclusion or release starts delete
    GAP --> RELEASE_FAILED: exclusion or release starts delete
    FAILED --> RELEASE_FAILED: release deletes a crashed bookmark
    RELEASE_FAILED --> RELEASED: Aware confirms delete
    NOT_RETAINED --> RELEASED: excluded, no bookmark id
    NO_VIDEO --> RELEASED: excluded, no bookmark id
    PENDING --> RELEASED: excluded, no bookmark id
    RELEASED --> [*]
```

Caption: the camera states in `CameraHold.State`. A `RELEASE_FAILED` camera is still
treated as possibly bookmarked until Aware confirms the delete.

## Widening (direct action)

`widen_preservation(preservation, *, actor, reason)` in `triage.py` widens a
site-narrowed hold to every camera district-wide. Widening only preserves more, so it
is a direct action rather than a human-only handoff. It still requires current
Records Officer authority and a reason of 10 to 500 characters.

It is refused in three cases:

- while the first run is `PENDING`, because the widen must wait until the automatic run finishes,
- when the preservation is `RELEASED`,
- when it already covers every camera district-wide.

On success, `site_codes` is cleared, the `footage.hold_widened` audit row is written,
a timeline entry records the widening and its reason, and `execute_footage_hold` is
queued with `only_new=True`. The run bookmarks only cameras that have no hold row yet.
A camera already tried keeps its outcome, and a failed create that may have landed is
never repeated.

If a widen cannot run because Aware cannot be listed, the hold keeps its state and its
held cameras. It sends the URGENT district-wide notice and restores the scope to the
sites it actually held, so the confirmation does not claim district-wide cameras. A
widen whose run raises is reported at once with an URGENT widen-stopped notice. A
widen that stops without raising is reported by the sweeper, which sends the same
notice and keeps the state. A widen's completion report covers only the cameras it
added.

The staff endpoint is `POST /api/staff/preservations/<id>/widen/`. Its capability is
`preservations.widen`. It uses the default `direct` execution, not `human_only`, and
its constraints are `records_officer_authority`, `substantive_reason`, and
`append_only_audit`.

## Hand-made bookmarks (human-only)

When an automatic hold failed or stopped short, a person may make the bookmark in Aware
and record it as one camera's hold. `triage.record_bookmark()` does this. Its staff
endpoint is `POST /api/staff/preservations/<id>/record-bookmark/`, under capability
`preservations.record_bookmark`, which is registered as `human_only`.

The call needs current Records Officer authority and a reason of 10 to 300 characters.
It first reads the bookmark back from Aware and refuses one that cannot serve as this
camera's hold. The read-back is the only thing that makes a hand-made bookmark count.

- It is accepted only on a hold that finished `PARTIAL` or `MANUAL`.
- It is accepted only for a camera with no bookmark of its own, in state `FAILED` or
  `PENDING`, and not claimed by a live run.
- A bookmark id already recorded on any non-released camera hold is refused. Releasing
  or excluding one hold must never delete another hold's footage.
- The camera becomes `HELD` or `GAP` from the read-back coverage, and the coverage note
  names the person who recorded it.
- A `MANUAL` hold becomes `PARTIAL`, so the automatic release deletes the hand-made
  bookmark with the rest.

## Camera exclusion (human only)

`exclude_camera(camera_hold, reason, *, actor=None)` in `triage.py` is the only way to
release one camera from a hold. It is `@transaction.atomic`, and it:

1. requires current Records Officer authority (`_require_current_records_officer`);
2. strips the reason and requires at least 10 characters, and at most the
   `exclusion_reason` field length, which is 500;
3. refuses a preservation that is already `RELEASED`;
4. marks the `CameraHold` as `RELEASE_FAILED` when it has a bookmark id, or as
   `RELEASED` when it has none, and writes `excluded_at`, `excluded_by`, and the reason;
5. writes a `footage.camera_excluded` audit row;
6. on commit, deletes the Aware bookmark. A successful delete makes the camera
   `RELEASED`. A failed delete writes `footage.camera_release_failed` and does not
   undo the exclusion. The camera stays `RELEASE_FAILED` until a later release
   retries the delete.

The staff endpoint is `POST /api/staff/preservations/<id>/exclude-camera/`, with
`camera_hold_id` and `reason`. For token callers, `human_only_handoff` returns an
approval handoff before any row is read, under capability `preservations.exclude_camera`,
which is registered as `human_only`. See [agent parity](../architecture/agent-parity.md).

## Release (automatic only)

Release has one automated path. `release_due_footage_preservations` in `tasks.py` is
the only caller of `triage.release_preservation()`. It runs in two ways:

- by the hourly beat at minute 20 (`config/celery.py`), and
- on commit after any `services.transition()` into a closed status.

The task selects `HELD` or `PARTIAL` preservations whose request is closed. It also
selects `RELEASED` preservations that still have a `RELEASE_FAILED` camera, so
unconfirmed deletes are retried. Each preservation commits on its own, so one failure
does not stop the rest.

`release_eligible_at()` decides when a preservation is due. The rules are:

- **At closing** for fulfilled, withdrawn, duplicate, and non-request closures.
- **One year after closing** for denied, no-records, and abandoned closures. This is
  `PRA_SUIT_WINDOW`, which is `timedelta(days=365)` and cites RCW 42.56.550(6). Any
  closed status not in either set waits too, so a new status fails safe.
- **Never on a guess.** A closed request with no closing time is not released.
- **Never while the request is open or reopened.** A merged duplicate waits for its
  case of record when that closes later.
- **Never during a hold run.** Release is refused while a run holds its marker.

`release_preservation()` locks the preservation and its request, so a reopen cannot
commit between the status check and the deletes. It marks the bookmarks as
`RELEASE_FAILED` and deletes them only after the commit. A bookmark becomes `RELEASED`
only when Aware confirms the delete. A NOT_FOUND response counts as already deleted.
A delete that fails stays `RELEASE_FAILED` and is retried by every later release run.

A request reopened after its hold was released gets a timeline entry saying the hold
was released and the footage must be preserved again by hand. A request with no
closing time, or one that is open, keeps its hold.

## Failure and degrade path

Rule 7 says a failure degrades to urgent manual instructions to facilities. It never
degrades to silence, and never to EXPIRED. The implementation has these layers:

- **Aware unreachable, unconfigured, or erroring.** `AltaError` and any other exception
  on the camera list set the preservation to `MANUAL`. The URGENT facilities notice
  carries the reason and a redacted error. The error never contains a URL, hostname,
  or device id.
- **Zero cameras.** The run is `MANUAL`, and a human must confirm where footage lives.
- **No device group for a named site.** When nothing else is in scope, the run is
  `MANUAL`. When other cameras are in scope, the other cameras are held and the missing
  site gets its own URGENT notice.
- **Per-camera failure.** It is isolated. The remaining cameras still run.
- **Stalled or crashed run.** `sweep_stalled_footage_holds` runs every 5 minutes
  (`config/celery.py`). A `PENDING` preservation whose heartbeat is older than 15 minutes
  is moved to `MANUAL` with an URGENT notice, using a conditional update. A stalled
  widen keeps its state and sends the widen-stopped notice.
- **Results written late.** A run's final save uses a conditional update, so it never
  overwrites what the sweeper set.

Notices go through `apps/records/notifications.py`, which gates and deduplicates
them. A duplicate of an identical alert is recorded as suppressed on the timeline.

## Aware client boundary

[`apps/integrations/avigilon/client.py`](../../apps/integrations/avigilon/client.py)
is the only Aware adapter. Its module docstring states the model: one bookmark per
camera, read back for coverage, and deleted only by human-gated release or exclusion
code.

- **Bookmark semantics.** A bookmark has `expiry_time` null, `able_to_download` false,
  and one entry per active head. Footage inside a bookmark is exempt from Aware's
  pruning until the bookmark is deleted.
- **Ambiguous creates.** A timeout or 5xx on create raises `AltaWriteUncertain`. The
  camera is recorded as failed with a note that a bookmark may exist. The note tells
  staff to check Aware before any retry, and release names that bookmark on the
  timeline so a person can find and delete it.
- **Session.** One session cookie is shared through the Django cache under a lock,
  and it is stored sealed. A cache error fails closed rather than signing in per
  process. Redirects are refused, and neither the password nor the cookie appears in
  a log or exception message.
- **Configuration.** `ALTA_API_BASE` must be an HTTPS tenant origin with no path,
  credentials, query, or fragment. `ALTA_API_USERNAME` and the `ALTA_API_PASSWORD`
  secret are required. Without them, a footage hold degrades to MANUAL with an URGENT
  facilities notice.

The `verify_alta` management command runs `checks()`, which is read-only, and reports
device and group counts. With `--smoke-bookmark`, it creates one short bookmark,
reads it back, and deletes it. Run it after the district API token is configured, and
before relying on automatic holds.

## Staff API and parity

`PreservationViewSet` in `apps/api/resources/preservations.py` is read-only for list
and retrieve, which Records Officers and admins may use. Its three actions are
`exclude-camera` (human-only), `record-bookmark` (human-only), and `widen` (direct).
No create, update, destroy, or release route exists, because release is automatic.
The staff UI and agents reach these outcomes through the registered capabilities
(rule 10 in `AGENTS.md`).

## Guards and tests

The following guards keep the automation boundary intact:

- `test_compliance.test_only_the_release_task_lets_go_of_footage` parses the AST. It
  requires that `release_preservation` is called only from
  `release_due_footage_preservations`, and `delete_bookmark` only from
  `release_preservation` and `exclude_camera`.
- `test_compliance.test_no_management_command_lets_go_of_footage` prevents any
  management command from calling the release, exclusion, or delete entry points.
- `test_compliance.test_no_automated_path_exists` prevents any task from calling
  `exclude_camera` or `delete_bookmark` directly.
- `test_footage` covers detection, scope and span notices, the hold outcomes, widening,
  exclusion, release, and the stall sweeper. `test_footage_sites` covers site
  resolution and its look-alike rules.
- `test_feature_audit_regressions` covers the expired-window routing language.
- `apps/api/tests/test_preservations.py` and `test_human_only_handoffs.py` cover the
  staff endpoints and the handoff behavior.
- `apps/integrations/avigilon/tests/test_bookmarks.py` covers the bookmark body,
  coverage reads, and error handling.

## Change guidance

- Do not add any path that denies footage or excludes a camera automatically. The AST
  guards will fail, and that failure is intentional.
- Holds must stay automatic. A new outcome that has no footage should route to human
  review, not to a denial and not to silence.
- Retention and span logic belongs in `triage.py`. The scope mapping belongs in
  `footage_sites.py`, and each new code needs a citable source.
- Changes to Aware calls go in `apps/integrations/avigilon/client.py`. Keep the
  `AltaError` and `AltaWriteUncertain` handling that drives the manual fallback.
- Any path that records a bookmark must read it back from Aware first, and must refuse
  an id that another live hold already uses.
- Focused checks: `apps.records.tests.test_footage`, `apps.records.tests.test_footage_sites`,
  and `apps.api.tests.test_preservations`. Add `apps.records.tests.test_feature_audit_regressions`
  when you touch the expired-window language, and `apps.records.tests.test_compliance`
  when you touch any release or exclusion call site.
- Escalate to the full suite when a change alters the shared `runtime.get()` contract
  or the notification gates.

Related: [compliance](compliance.md) (human-only guards and the adequate-search rule),
[requests](requests.md) (the intake pipeline that calls triage),
[configuration](../architecture/configuration.md) (where `CAMERA_RETENTION_DAYS` and the span cap live),
[background jobs](../architecture/background-jobs.md) (beat schedule and staff alerts),
[Google identity](../architecture/google-identity.md) (Records Officer authority checks),
and [operator commands](../operations/operator-commands.md).
