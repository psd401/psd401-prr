---
type: Domain
title: Case Workspace
description: The per-request staff workspace at /requests/<number>/<tab> - the case header and next step, the seven-stage rail (Intake, Scope, Collect, Review, Redact, Release, Close), the Messages and Activity views, the stage-by-stage actions and the role that may open each, and the case surfaces built on it (internal notes, record uploads, next due, staff intake, closure readiness, time entries, the running log).
tags: [domain, casework, case-workspace, stage-rail, case-tabs, activity-feed, case-notes, record-uploads, next-due, staff-intake, time-entries]
openwiki:
  roles: [domain, workflow]
  change_kinds: [case-notes, record-upload, next-due, staff-intake, time-entries]
  source_paths: [apps/api/case_scope.py, apps/records/stages.py, apps/records/response_due.py, apps/records/record_uploads.py, apps/records/scanned_records.py, apps/records/services.py, apps/records/models.py, apps/records/legacy_timeline.py, apps/api/resources/requests.py, apps/api/resources/records_misc.py, frontend/src/case/CaseWorkspace.tsx, frontend/src/pages/TimeEntries.tsx]
  symbols: [scope_case_queryset, case_stages, STAGE_IDS, next_response_due, annotate_next_response_due, CaseNote, add_case_note, upload_records, create_scanned_record_item, StaffIntakeSubmission, RequestsViewSet, CaseActivitySerializer, compliance_flagged_note, TimeEntry, TimeEntryViewSet]
  test_paths: [apps/records/tests/test_case_stages.py, apps/records/tests/test_case_notes.py, apps/records/tests/test_next_response_due.py, apps/api/tests/test_case_notes_api.py, apps/api/tests/test_record_uploads.py, apps/api/tests/test_staff_intake.py, apps/api/tests/test_case_workspace.py, apps/api/tests/test_case_activity.py, apps/api/tests/test_records_misc.py, frontend/src/case/CaseWorkspace.test.tsx]
  invariants:
    - "The stage rail is a read model: the current stage is the earliest stage with open work, and a closed case reads done throughout. Status still changes only through services.transition()."
    - "Case notes are append-only and internal; no letter, production manifest, or export reads them."
    - "Record uploads are Records Officer only, open cases only, and every file is scanned before a RecordItem exists."
    - "Next due is never a statutory claim after a first response is delivered; district targets are labelled as targets."
    - "The case activity feed never labels a note-only event as a status transition, and only Records Officers see actors and note details."
    - "Flagged migration compliance notes stay in the activity feed even when the feed is capped at 100 entries."
    - "A time entry is owned by the staff member who logged it; only Records Officers edit or delete entries, and a liaison logs time only on a request assigned to them."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_case_notes apps.records.tests.test_next_response_due apps.api.tests.test_case_activity --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-d5814ad4a444eed6cd1a97d1
    resource: repo://apps/api/case_scope.py
  - id: openwiki-source-7efdb9e2f96e6e99985ca1d1
    resource: repo://apps/api/resources/records_misc.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-98da614756cb2d54679c495f
    resource: repo://apps/api/tests/test_agent_capabilities.py
  - id: openwiki-source-73218e8ebf90c55efd520ab7
    resource: repo://apps/api/tests/test_case_workspace.py
  - id: openwiki-source-2d469a6994845f26fea9b7f3
    resource: repo://apps/records/jlarc.py
  - id: openwiki-source-7c2bffbb4d4a6449f68c3b53
    resource: repo://apps/records/record_uploads.py
  - id: openwiki-source-89566623646e0bb8da9d09d6
    resource: repo://apps/records/release_approvals.py
  - id: openwiki-source-5502667f4dfaccb754cd7d0a
    resource: repo://apps/records/response_due.py
  - id: openwiki-source-6e5cc5c998d16614ca557fc4
    resource: repo://apps/records/scanned_records.py
  - id: openwiki-source-68353ffeab71f6d15faf0577
    resource: repo://apps/records/scoping.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-abdcb9e909ccb61c9e33bfe2
    resource: repo://apps/records/stages.py
  - id: openwiki-source-67e70ca1572c94c6c75bdaf5
    resource: repo://apps/records/tests/test_case_notes.py
  - id: openwiki-source-a5c8d075426262ae659b3f2f
    resource: repo://apps/records/tests/test_case_stages.py
  - id: openwiki-source-9da49e85d5fdd940328f9677
    resource: repo://frontend/src/case/CaseActivityFeed.tsx
  - id: openwiki-source-d894a339defba7171d9cf2f4
    resource: repo://frontend/src/case/CaseWorkspace.test.tsx
  - id: openwiki-source-1612a5a12c539fd5aa06ef6e
    resource: repo://frontend/src/case/CaseWorkspace.tsx
  - id: openwiki-source-76d5e1dcdc47b8ea31906933
    resource: repo://frontend/src/case/ReleaseApproval.tsx
  - id: openwiki-source-591c89c134408dd04faa0d8e
    resource: repo://frontend/src/case/ReviewFlight.tsx
  - id: openwiki-source-07bbd86ea5bb5a1bc5f59fde
    resource: repo://frontend/src/nav.ts
  - id: openwiki-source-baa78f487919eaae389b7149
    resource: repo://frontend/src/pages/Installments.tsx
  - id: openwiki-source-743174513cf9736107ff1c99
    resource: repo://frontend/src/pages/RequestDetail.tsx
  - id: openwiki-source-6572acf876ddbfb26dcf27a6
    resource: repo://frontend/src/pages/Today.tsx
  - id: openwiki-source-eb9e1e5675ed46649d213ddb
    resource: repo://frontend/src/today.ts
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Case Workspace

The case workspace is the staff screen for one PRR request. It opens at
`/requests/<number>/<tab>`, where `<tab>` is one of the seven stage ids or one of
two views beside the rail, `messages` and `activity`. The workspace reads the same
case model and the same role scope as everything else, so each surface follows the
rules in [Request lifecycle](requests.md) and [Matter kinds](matter-kinds.md). The
staff-level how-to is in [`docs/casework-staff-guide.md`](../../docs/casework-staff-guide.md),
and the frontend contract is in [staff frontend](../architecture/staff-frontend.md#case-stages-and-views).

The workspace is a navigation and presentation layer. It does not hold legal state.
Each stage calls the same REST actions and services that the rest of the application
uses, and every stage reads its own counts from the server.

## Opening a case: header and next step

`CaseWorkspace` in [`frontend/src/case/CaseWorkspace.tsx`](../../frontend/src/case/CaseWorkspace.tsx)
loads one summary per case from `GET /api/staff/requests/<number>/workspace-summary/`
(`RequestsViewSet.workspace_summary` in
[`apps/api/resources/requests.py`](../../apps/api/resources/requests.py)). The summary is
the only query the header and the rail need. The page keeps it in the query cache across tab
changes, so moving between stages does not refetch it, and it refetches the summary every 15
seconds while the case is on screen, so work that finishes in the background (an AI reading,
a count, an export) appears without a reload.

The header, labelled "Case summary", shows, in this order:

- **When it is due.** `dueLabel()` turns `next_due` into a phrase such as "3 days late"
  or "Due tomorrow". A closed case shows no due label.
- **Its status**, as a badge.
- **Its title and identity.** The title is the advisory short title for a Records
  Officer, or the opening of the request text for everyone else. The requester is shown
  only to Records Officers; everyone else reads "Restricted". The owner (the assigned
  officer) appears when one is set.
- **About two lines on what was asked.** Records Officers see the latest completed
  request-intent summary when one exists; everyone else sees a preview of the request text,
  and so does an officer when no such summary exists.
- **One next-step button.** It comes from `nextStep()` in
  [`frontend/src/today.ts`](../../frontend/src/today.ts), the same function that
  [Today](work-queue.md) uses, so the button label matches what Today showed. If the user
  is already on the page where the step is done, the button jumps to `#stage-evidence`
  instead of navigating.

The button's words follow the current stage. Intake sends a public-records request to
Messages as "Send acknowledgment"; other matter kinds go to Intake as "Triage". Scope
reads "Set the scope", or "Waiting on requester" when blocked. Collect reads "Finish
collection". Review reads "Review N records" and Redact reads "Decide N redactions", both
with the stage's own open count. Release reads "Release records", or "Waiting on deposit"
when blocked. Close reads "Close the case". A closed case, or one with no current stage,
reads "View case" and goes to Intake.

## The stage rail

The rail names seven stages, in this order and with these labels:

| Stage id | Label shown | Plain-words purpose |
| --- | --- | --- |
| `intake` | Intake | Triage the request and see its deadlines, lifecycle, and running log |
| `scope` | Scope | Decide what to search for and start collection |
| `collect` | Collect | Finish the collections and the holds, and add uploaded records |
| `review` | Review | Decide which records are responsive |
| `redact` | Redact | Decide redaction proposals and draw the redactions |
| `release` | Release | Build installments, fees, packages, and downloads |
| `close` | Close | Check closure blockers and close or reopen the case |

The labels come from `STAGES` in [`apps/records/stages.py`](../../apps/records/stages.py),
and the frontend renders the same words.

`case_stages()` in `apps/records/stages.py` builds the rail on the server. Each entry has
`id`, `label`, `state`, `open_count`, `summary`, and `reason`. `state` is one of `done`,
`current`, `blocked`, or `upcoming`. The work counts come from `_work_counts`, which
reads a fixed set of grouped queries for one case or for many cases at once.

```mermaid
flowchart TD
    A["Case with status"] --> T{"Terminal status?"}
    T -->|yes| D["All seven stages done"]
    T -->|no| W["_open_work: count open work per stage"]
    W --> C["Current = earliest stage with open work, else Close"]
    C --> S{"Stage index"}
    S -->|before current| DN["done"]
    S -->|after current| UP["upcoming, still reports its open work"]
    S -->|current| B{"Blocked reason?"}
    B -->|yes| BL["blocked, with reason"]
    B -->|no| CU["current"]
```

Caption: the stage state is derived from open-work counts in a fixed order. Only the
current stage can be blocked.

- **Current stage.** The earliest stage with open work. If none has open work, the case
  is at Close. Later stages still report what is already waiting there, so a record that
  arrives during collection shows as open review work while Collect stays current.
- **Blocked.** The current stage reads blocked when it waits on the requester. Scope is
  blocked while a clarification is open, and Release is blocked by an open fee deposit
  gate ([fees and deposits](fees-and-deposits.md)). The reason is the case's own state.
  It asserts no statute.
- **Closed cases.** A terminal status makes every stage `done` with zero open work.
- **Matter kinds.** The rail serves every matter kind, because collection, review,
  redaction, production, and closure are shared. The only acknowledgment reading, that a
  received case still owes its acknowledgment, is made for `public_records` alone. Other
  kinds read "Received and not yet triaged" ([matter kinds](matter-kinds.md)).
- **Legacy tab names in the payload.** `next_action.tab` and closure blockers still send
  pre-rail tab names such as `overview`, `collection`, and `records`. The frontend maps
  them to stage URLs with `caseTabPath()` (see [Tabs, roles, and routing](#tabs-roles-and-routing)).

The rail is rendered by `StageRail`. Every stage is shown to every role, so progress reads
the same for everyone. A stage the viewer's roles cannot open is shown as a plain element
rather than a link. The stage button's accessible label carries the state and the summary
or reason, and the selected stage carries `aria-current="page"`.

### Counts on the rail and on the buttons

A stage's count is the number of rows its own screen opens with by default, so the number
on the button and in the stage summary is the number the officer will see when they get
there. Two examples in the code:

- The Review count is the number of **unreviewed** records. `ReviewFlight` loads
  `/api/staff/record-items/?request=<number>&review_state=unreviewed` by default, and its
  "Unreviewed" filter is the default view.
- The Collect count is the number of collection tasks that are not complete, and the
  Collect stage shows those tasks in its cards and its Tasks panel.

This is the intent of the rule that a count on a link or tab matches the rows that page
shows (staff UI rule 4 in [`AGENTS.md`](../../AGENTS.md#staff-ui-rules)). A change to a
stage's count query must change the screen's default filter in the same commit.

Invariants and where each is pinned in `apps/records/tests/test_case_stages.py`:

- A received case is at Intake, and Scope and Close are upcoming
  (`test_a_received_case_is_at_intake`).
- An acknowledged case with no collection is at Scope (`test_an_acknowledged_case_with_no_collection_is_at_scope`).
- An open clarification blocks Scope with a reason (`test_awaiting_clarification_blocks_scope_with_the_reason`).
- An open collection makes Collect current; a completed one is done (`test_an_open_collection_makes_collect_current`).
- Unreviewed records make Review current (`test_unreviewed_records_make_review_current`),
  and superseded records are not review work (`test_superseded_records_are_not_review_work`).
- Pending redaction proposals make Redact current (`test_pending_redaction_proposals_make_redact_current`).
- Unreleased responsive records make Release current, and an open deposit blocks it
  (`test_an_open_deposit_blocks_release`).
- A closed case is done throughout (`test_a_closed_case_is_done_throughout`).
- Stage order is fixed (`test_stages_run_in_order`). The API's stage list is pinned in
  `apps/api/tests/test_case_workspace.py`.

## Tabs, roles, and routing

`CASE_TAB_ROLES` in [`frontend/src/nav.ts`](../../frontend/src/nav.ts) is the single list of
who may open each case URL segment. `routeIsAuthorized()` applies the same list to direct
URLs, and `roleCanOpen()` in `CaseWorkspace.tsx` applies it to the rendered page. The
server enforces the same boundaries through its own role policies, so a hidden link is not
the protection.

Which cases a user can reach at all is a separate rule from the tab list. For a user who
holds the Liaison role and not the Records Officer role, `scope_case_queryset()` in
[`apps/api/case_scope.py`](../../apps/api/case_scope.py) limits the case queryset to cases
that carry a collection task assigned to that user or a correspondence-draft work item
assigned to that user. `RequestsViewSet` applies this filter to its case queryset, so a case
outside that set is not reachable through the case screen. Records Officers and users without
the Liaison role are not filtered by it.

| Tab (URL segment) | Label | Who may open it | Main content |
| --- | --- | --- | --- |
| `intake` | Intake | Records Officer, Liaison, Reviewer, Admin | Request description and overview (`RequestDetail` in `overview` mode), owner assignment, deadlines, lifecycle, the Running log, internal notes, intake attachments, time entries |
| `scope` | Scope | Records Officer | Scoping trail with Re-scope, then the request-intent advisory and the Vault count |
| `collect` | Collect | Records Officer, Liaison, Admin | One card per collection (view records, Supersede, Re-scope), collection assignments, preservations, Vault handoffs, Upload records |
| `review` | Review | Records Officer, Reviewer, Admin | "Review one by one" (the keyboard flight) or the "Record list" with filters; Admin reads the list only |
| `redact` | Redact | Records Officer, Reviewer | AI redaction proposal groups, then the redaction workspace |
| `release` | Release | Records Officer, Reviewer, Admin | Installments, fees, packages, release approval, exemption-log readiness, downloads |
| `close` | Close | Records Officer, Liaison, Reviewer, Admin | Closure-readiness blocker report (Records Officer, Reviewer, Admin only), request closing actions |
| `messages` | Messages | Records Officer, Liaison | Correspondence panel for the case: drafting, approval, queueing, delivery |
| `activity` | Activity | Records Officer, Liaison, Reviewer, Admin | The full running log |

Opening a stage does not change anything by itself. The Release tab says so: opening it
does not release records, and the Close tab says opening it does not close the case.

Routing rules:

- An unknown segment shows "This case tab does not exist."
- A known segment the roles cannot open shows "Not authorized". The message says the
  case tab is not permitted for the current roles.
- The pre-rail names `overview`, `collection`, `records`, and `releases` are legacy
  segments in `LEGACY_CASE_TABS`. `CaseWorkspace` redirects them, with `replace`, to
  `intake`, `collect`, `review`, and `release`, and keeps the query string. A `records`
  link also gets `view=records`.
- `caseTabPath()` maps a tab name the server sends (a next action, a closure blocker) to
  its stage URL, so links land without a redirect.
- Focus moves to the section heading on each real tab change, so keyboard users land on
  the stage they navigated to.

### Stage decisions and undo lines

Each stage opens with a decision card, `StageDecision`, under the rail. The card shows the
stage name and state, a title that says what the stage asks, and one line on why:

| Stage | Decision title | Undo line shown |
| --- | --- | --- |
| Intake | Triage this request | A closed request can be reopened; the closure stays on the timeline. |
| Scope | Set the scope and start collection | A count creates no export, hold, collection task, status change, or requester message. |
| Collect | Finish the open collections | Supersede takes unreviewed records out of review; nothing is deleted. |
| Review | Decide which records are responsive | none |
| Redact | Decide the redaction proposals | none |
| Release | Release the responsive records | none |
| Close | Close the case | A closed request can be reopened; the closure stays on the timeline. |

The undo lines state only what the services guarantee. The "why" line is the stage's
blocked reason, its open-work summary, or a state sentence such as "Nothing is open at
this stage."

The Intake and Close undo lines describe reopening in general. Reopening is a Records Officer
action, and a merged duplicate cannot be reopened at all; see
[Merged requests and matter kind](#merged-requests-and-matter-kind).

### Stage behavior in detail

- **Intake.** Mounts `RequestDetail` in overview mode, then `TimeEntries` for the case. The
  Running log and internal notes are inside the overview. The owner control sends a
  guarded `PATCH` (`services.assign_request_owner`) and is the only owner change path.
- **Scope.** Records Officers only. The scoping inputs sit in a "Scope" disclosure that is
  open while no collection exists and folds once one does; the scoping trail, which holds
  Re-scope, stays open either way. The trail is driven by `apps/records/scoping.py`, which is
  count-only: `start_scoping` counts the request-intent proposal, and each refinement is a
  further count. Nothing in that loop holds, collects, writes a status, or reaches a requester.
- **Collect.** Collection cards come first. Below them, the request's collection detail,
  the Tasks list, Preservations (Records Officer and Admin), and `RecordUploadPanel`, which
  only Records Officers see. An Admin sees the stage without the upload button.
- **Review.** Records Officers and Reviewers default to the one-by-one flight; the "Record
  list" option sets `view=records`. The flight loads the unreviewed list. When every record
  is decided it says "All done" and offers "Go to Redact" or "Nothing to redact: go to
  Release". Admins see only the record list.
- **Redact.** AI proposal groups from `RedactionProposals` sit above `RedactWorkspace`. A
  proposal opened from the groups sets `item` in the URL. The redaction workspace and its
  decisions are described in [record review](record-review-and-handling.md#the-redact-stage).
- **Release.** `Installments` for the case. Its readiness and packaging rules are in
  [installments and release](installments-and-release.md). Each prepared package
  shows a `ReleaseApproval` panel. A Records Officer may ask another Records Officer
  to approve the exact package. Once asked, the package is held until an approver
  approves it. The approver is never the officer who asked. Approving releases and
  sends nothing; the asking officer still presses Release and send. A package that was
  sent back or changed after approval is refused and must be asked for again.
- **Close.** The closure-readiness card renders only for roles that may open Release, so a
  Liaison sees the Close stage without the blocker report. Its blockers link to their own
  stage. The closing controls are the same as on Intake, and the card is read-only.

The Messages and Activity views sit beside the rail. Message work happens at every stage,
and the Activity view is the same running log as the Intake stage, without the rest of the
Intake content.

### Stage rail and tab maintenance

Adding or reordering a stage changes `STAGES` and `STAGE_IDS` in `stages.py`, the
`_open_work` table, `STAGE_ROLES` in `frontend/src/nav.ts`, the `STAGE_DECISIONS` and
`TabContent` branches in `frontend/src/case/CaseWorkspace.tsx`, and the agent capability
`ui_routes` in `apps/api/capabilities.py`. Then run
`test_case_ui_routes_name_a_stage_of_the_rail` in `apps/api/tests/test_agent_capabilities.py`.
That test parses the `STAGE_ROLES` block of `nav.ts` and compares it with the case-route
segments the capability `ui_routes` advertise, in both directions: it fails if a capability
names a stage the frontend does not authorize, and if a stage has no capability route at all.

Focused validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_case_stages apps.api.tests.test_case_workspace --settings=config.test_settings`.
Frontend: `cd frontend && bun run test -- src/case/CaseWorkspace.test.tsx`.

## Merged requests and matter kind

Two case facts change what the workspace shows. Both are enforced in the services layer; the
workspace only reads them. The rules are AGENTS.md rules 9 (merges) and 13 (matter kind).

### Merged duplicates

A duplicate is closed as `Closed – Duplicate` with `merged_into` set to its case of record.
Only `services.merge_requests()` sets that link. On the case screen:

- The stage rail reads every stage done, because a closed duplicate is a terminal status. The
  header's next step reads "View case".
- The duplicate's own Intake overview says "This case was merged into" and links to the case of
  record. It shows no next-action control and no close control. Its five-day plan reads
  `merged`: the obligation is tracked on the case of record.
- Reopening is refused. `reopen_request()` raises a validation error for a merged duplicate and
  points to the case of record. Requester emails and the five-day clock stay with the case of
  record.
- The case of record's Intake overview lists its merged sources, oldest receipt first, under
  "Includes merged case". The workspace of each merged duplicate points back to it.

### Matter kind

`matter_kind` is fixed at intake and cannot be changed. It shapes the workspace in these ways:

- The rail serves every matter kind. Only `public_records` reads "Received and not yet
  acknowledged" at Intake and offers "Send acknowledgment" as its next step. Other kinds read
  "Received and not yet triaged" and offer "Triage".
- The due phrase in the header comes from the next-due rule, which differs by matter kind. A
  litigation matter has no requester clock.
- Case notes apply to every matter kind.
- `merge_requests()` refuses to merge cases of different matter kinds. A merged duplicate
  therefore always shares its case of record's kind.

## Running log (timeline)

The running log is the case timeline. It is one endpoint, `GET /api/staff/requests/<number>/activity/`
(the `activity` action on `RequestsViewSet`), rendered by `CaseActivityFeed` both in
Intake's Running log and in the Activity view. Both views read the same response, so the
two cannot tell different stories. The response is serialized by `CaseActivitySerializer`
(fields `id`, `type`, `occurred_at`, `label`, `actor_username`, `detail`, `work_item_id`,
`delivery_status`, `flagged`), newest first.

```mermaid
flowchart TD
    A["Lifecycle events: newest 100 plus every flagged note"] --> M["Merge entries"]
    B["Work-item events the caller's role can see: newest 100"] --> M
    C["Delivery queued and attempt results: officer, liaison, admin only"] --> M
    M --> F{"flagged?"}
    F -->|"yes"| S["Seat every flagged entry first"]
    F -->|"no"| R["Fill remaining slots by recency up to 100"]
    S --> O["Sort newest first and return"]
    R --> O
```

Caption: the three sources are capped separately, then the final list is cut to 100 with
flagged entries seated first.

- **Labels.** A status change reads `From → To`. An event with no status on either side is
  labelled `Operational note`, not a transition, because the append-only history must not
  assert a change of legal state that never occurred
  (`test_a_note_only_event_is_not_reported_as_a_transition`).
- **Visibility.** The role checks use the staff roles from
  [Google identity and RBAC](../architecture/google-identity.md). `actor_username` and
  `detail` are populated for Records Officers only. Other roles get `null`, and a reviewer
  is never given a fabricated actor (`test_a_reviewer_is_given_no_actor_rather_than_a_fabricated_one`).
  Delivery rows are returned only to Records Officer, Liaison, and Admin callers.
  `test_activity_is_typed_and_hides_correspondence_and_notes_from_reviewer` pins the
  reviewer view.
- **Flagged notes.** Migration notes whose text contains a `COMPLIANCE_NOTE_MARKERS`
  marker, defined in [`apps/records/legacy_timeline.py`](../../apps/records/legacy_timeline.py)
  and read through `compliance_flagged_note()`, are queried regardless of age. The importer
  backdates them to the receipt date, so a plain newest-first cut would drop them on any
  case with routine history. `test_a_flagged_note_survives_the_hundred_entry_cap` covers
  this. Routine notes are not flagged (`test_a_routine_note_is_not_flagged`).
- **Flagged and readable.** The `flagged` marker is set for every role, but the note text
  is returned only to Records Officers. For any other role a flagged entry arrives with
  `detail: null`, so the marker has no visible body. The frontend draws the flagged
  emphasis on the detail text, so a non-officer sees an ordinary-looking entry. This is a
  known gap against the rule that a flagged item can be opened and read. Closing it means
  choosing what a non-officer may read of a compliance note, which is a decision for the
  Records Officer team, not a code-only change.
- **Display.** Intake's Running log and the Activity view render the full response, which
  the server caps at 100 entries. The cap is applied on the server, and
  `boundedActivity()` in [`frontend/src/case/activity.ts`](../../frontend/src/case/activity.ts)
  is available for a shorter excerpt. It seats flagged entries first, the same way the server does.

Focused tests are in `apps/api/tests/test_case_activity.py`. The delivery and reviewer
views are in `apps/api/tests/test_case_workspace.py`, under
`test_activity_retains_each_append_only_delivery_attempt_result`.

## Case stage surfaces

The stage screens above are built from the surfaces below. Their rules are unchanged by
the rail.

### Internal case notes

`CaseNote` is an append-only, attributed note in a staff member's own name.
`add_case_note()` in [`apps/records/services.py`](../../apps/records/services.py) is the only
write path. The note is internal. No letter, production manifest, or export reads it, and
`apps/records/tests/test_case_notes.py` asserts that against the real drafting and
production paths. A correction is another note. Any role that can see a case can write a
note on it, and the notes apply to every matter kind. The REST surface is the `notes` action
on `RequestsViewSet` (`GET` and `POST` at `/api/staff/requests/<number>/notes/`), scoped by
the same `get_object` rule as the case itself. The panel sits on Intake, beside the Running
log.

### Record uploads (candidate records)

A Records Officer can add files they already hold to a case, such as a department email
attachment, a USB handover, or a scan of a paper file. Each becomes an unreviewed
`RecordItem` with `source_system="upload"`. It is a *candidate*, and review decides whether
it is responsive, just as for Vault records. Upload is `POST /api/staff/requests/<number>/record-uploads/`
(multipart `files` parts), offered on the Collect stage. The path is in
[`apps/records/record_uploads.py`](../../apps/records/record_uploads.py):

```mermaid
sequenceDiagram
    participant Officer as Records Officer
    participant API as record-uploads action
    participant Uploads as upload_records
    participant Scan as scanned_records
    participant Store as Object storage
    Officer->>API: POST multipart files
    API->>Uploads: each file
    Uploads->>Uploads: server-side size and SHA-256, dedupe
    Uploads->>Scan: bytes to private quarantine
    Scan->>Scan: ClamAV verdict on the same bytes
    alt clean
        Scan->>Store: copy to immutable records key
        Scan->>Uploads: create RecordItem
    else infected or scanner unreachable
        Scan->>Uploads: refused, nothing retained
    end
    Uploads-->>API: per-file outcome
```

Caption: upload path. Each file gets its own outcome, so one infected file does not discard
the clean ones.

Guarantees, as documented in the module:

- **Fail closed.** Infected files and unreachable scanners both refuse the file. Nothing is
  retained "for now".
- **Server-side facts.** Size and SHA-256 come from the received bytes. The media type comes
  from the filename, never from the browser.
- **Officer only, open cases only.** Adding candidates to a closed case would change what a
  closed response rested on. A closed case refuses the upload and says it must be reopened
  first.
- **Custodian left blank.** `RecordItem.custodian` names where a record was found, not who
  handled it. The uploader is recorded in the audit trail.
- **Bounded input.** Count, per-file, and total-size limits are app settings
  (`PRR_RECORD_UPLOAD_MAX_COUNT`, `PRR_RECORD_UPLOAD_MAX_BYTES`,
  `PRR_RECORD_UPLOAD_TOTAL_MAX_BYTES`), read through [`apps/configuration`](../architecture/configuration.md).

`scanned_records.py` is the one path any loose, untrusted bytes take to become a
`RecordItem`. The same path serves the NextRequest file migration. Its order is fixed:
private quarantine, ClamAV verdict, immutable copy, quarantine delete, and only then the
row. No row can point at bytes that were not scanned.

### Next due

The **Next due** column answers "what is owed next, and under which rule?"
`next_response_due()` in [`apps/records/response_due.py`](../../apps/records/response_due.py)
is the canonical rule. It is annotated onto case lists by `annotate_next_response_due`. The
summary exposes it as `next_due` and `next_due_basis`.

The basis table (`statutory`, `estimate`, `district_target`, `ferpa`, or none, by matter
kind and situation) is canonical in [requests.md](requests.md#next-response-due). The column
is a label for the rule that applies. A `district_target` is a working target, not law. It
does not change the statutory clock, the day-5 safety net, the watchdogs, or JLARC, and
every surface that shows it says so.

### Staff intake and closure readiness

- `StaffIntakeSubmission` records a request taken by phone, mail, or in person. It is opened
  through the same intake pipeline as the public form, with the matter kind chosen by a staff
  actor. See `apps/api/tests/test_staff_intake.py`.
- `closure-readiness` (a `GET` action on the case) lists what still blocks closing a case,
  with the tab each blocker links to. It is read-only. Closing itself goes through the
  closure actions and the lifecycle service, not through the workspace view.

### Time entries

`TimeEntry` in [`apps/records/models.py`](../../apps/records/models.py) records staff minutes
against one request: a date, a minute count, and a short activity label. The entries feed
the estimated staff-time line of JLARC annual reporting
([JLARC annual reporting](jlarc-reporting.md)). The REST surface is `TimeEntryViewSet` in
[`apps/api/resources/records_misc.py`](../../apps/api/resources/records_misc.py), mounted at
`/api/staff/time-entries/`, which filters by `?request=<number>`.

- **Who may write.** Records Officers, Liaisons, Reviewers, and Admins (the
  `WORKFLOW_STAFF_ROLES` set in [`apps/api/identity.py`](../../apps/api/identity.py)) may list
  and create entries. Only a Records Officer may update or delete one (`role_permissions` on
  the viewset).
- **Whose entries are visible.** A caller who is neither a Records Officer nor an Admin sees
  only the entries they created (`get_queryset`).
- **Liaison scope.** A caller who holds the Liaison role and not the Records Officer role may
  log time only to a request with a `CollectionTask` assigned to that caller. A Records Officer
  who also holds the Liaison role is not checked. `perform_create` checks this under
  `select_for_update` and refuses otherwise, so the scope check and the insert are one
  transaction.
- **Ownership.** The `staff` field is set from the session in `perform_create`, never from the
  request body.

The time-entries panel is mounted on Intake, and it passes the case number, so the list uses
the same request scope as the API filter (`frontend/src/pages/TimeEntries.tsx`). Its list and
mutations invalidate the `time-entries` query key.

Focused tests: `apps/api/tests/test_records_misc.py` (`TimeEntryApiTests`) covers the create
and delete round trip, the list, the `?request=` scope, and update. The panel's role-dependent
rendering is in `frontend/src/pages/WorkflowSelectors.test.tsx`.

## Change guidance

- Keep the Next due table in `response_due.py` the single source of truth. Update its
  docstring table and the staff guide together if a basis changes.
- A new workspace write must check the same role scope and open-case rule as its neighbors.
  Record a test that a closed case refuses it.
- Do not route a new note, upload, or candidate into a letter or production without an
  explicit decision in an ADR.
- A new activity source must pass the same role gate as its neighbors, count against the
  100-entry cap, and get a reviewer-view test. Do not let it expose an actor or detail to
  non-officers.
- A new tab or stage changes `CASE_TAB_ROLES` in `nav.ts` and the stage rail together, and
  runs the capability test named in the rail section.
- Validate the feed with
  `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_case_activity apps.api.tests.test_case_workspace --settings=config.test_settings`.
  Run the full `apps` suite only when the change reaches shared lifecycle code, such as
  `services.transition()`.

Related: [Work queue](work-queue.md) (where the Inbox leads staff to a case),
[Collection and Vault](collection-and-vault.md) (the other source of candidate records),
[Advisory AI](advisory-ai.md) (the AI case title shown in the header and the Subject column).
