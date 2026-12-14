---
type: Architecture
title: Staff Frontend Shell, Routing, and API Client
description: How the React and Vite staff workspace is organized, routed, and guarded by role, how it reaches the Django staff API, how the Installments release screen works, and which staff UI rules govern its screens. Read before adding a screen, changing a route or navigation role, changing the frontend API client, or changing how a list, bulk action, or release step behaves.
tags: [architecture, frontend, routing, react, access-control, staff-ui, installments]
openwiki:
  roles: [architecture, integration]
  change_kinds: [route, navigation, frontend-api-client, staff-ui]
  source_paths: [frontend/src/App.tsx, frontend/src/nav.ts, frontend/src/api/client.ts, frontend/src/today.ts, frontend/src/pages/Today.tsx, frontend/src/pages/Requests.tsx, frontend/src/pages/Email.tsx, frontend/src/pages/Review.tsx, frontend/src/pages/SectionIndex.tsx, frontend/src/pages/AgentAccess.tsx, frontend/src/pages/Reporting.tsx, frontend/src/pages/Registry.tsx, frontend/src/pages/WorkItem.tsx, frontend/src/pages/Tasks.tsx, frontend/src/pages/Installments.tsx, frontend/src/case/CaseWorkspace.tsx, frontend/src/case/AiFirstPass.tsx, frontend/src/case/CollectionCards.tsx, frontend/src/case/LegacyScopedRoutes.tsx, frontend/src/layout/AppLayout.tsx, frontend/src/caseStatus.ts, frontend/src/work.ts, frontend/src/statutory.ts, frontend/src/vaultQuery.ts, frontend/src/scopeCountNotice.ts, frontend/src/caseSort.ts, frontend/src/queueCounts.tsx, frontend/src/messages/MessageWorkspace.tsx, frontend/src/messages/boundedInfiniteCache.ts, frontend/src/theme.ts, frontend/src/main.tsx, frontend/src/ui/ThemePicker.tsx, frontend/src/index.css, frontend/src/nexus/SOURCE.txt, frontend/vite.config.ts, frontend/package.json, apps/api/spa.py, apps/api/capabilities.py, apps/api/resources/correspondence.py, apps/api/resources/records_misc.py, apps/api/resources/requests.py, apps/api/resources/work_items.py, AGENTS.md]
  symbols: [App, StaffApp, AuthorizedRoute, routeIsAuthorized, defaultLanding, PRIMARY_NAV, LINKED_ROUTES, CONFIGURATION_NAV, OVERSIGHT_NAV, Today, nextStep, dueLabel, Requests, BatchNoticeBar, FOCUS_OPTIONS, Email, CASE_TAB_ROLES, STAGE_ROLES, LEGACY_CASE_TABS, caseTabPath, stageLabel, CaseWorkspace, StageRail, Installments, api, ApiError, unwrap, index, MessageWorkspace, invalidateBoundedInfiniteQueries, markBoundedInfiniteQueriesStale, thread_messages, statusLabel, statusTone, isTerminalStatus, CASE_STATUS_CHOICES, WorkItemDetail, DISPOSITION_LABELS, THEMES, resolveTheme, applyTheme, startTheme, ThemePicker, LegacyInboxRedirect, LegacyCorrespondenceRedirect]
  test_paths: [frontend/src/App.test.tsx, frontend/src/AppAuthorizedRoutes.test.tsx, frontend/src/nav.test.ts, frontend/src/pages/Today.test.tsx, frontend/src/pages/Requests.test.tsx, frontend/src/pages/Email.test.tsx, frontend/src/pages/AgentAccess.test.tsx, frontend/src/pages/Installments.test.tsx, frontend/src/layout/AppLayout.test.tsx, frontend/src/case/CaseWorkspace.test.tsx, frontend/src/case/LegacyScopedRoutes.test.tsx, frontend/src/vaultQuery.test.ts, frontend/src/scopeCountNotice.test.ts, frontend/src/caseSort.test.ts, frontend/src/queueCounts.test.tsx, frontend/src/messages/MessageWorkspace.test.tsx, frontend/src/messages/boundedInfiniteCache.test.ts, frontend/src/pages/RequestDetail.test.tsx, frontend/src/theme.test.ts, frontend/src/nexus-foundation.test.ts, frontend/src/ui/TrustFooter.test.tsx, apps/api/tests/test_agent_capabilities.py]
  invariants:
    - Route and navigation roles are a client-side convenience; every API endpoint enforces its own role check.
    - Compliance logic stays in Django; the SPA only renders and submits.
    - Every staff outcome the UI performs has a registered REST primitive in apps/api/capabilities.py, and test_agent_capabilities fails on drift.
    - Non-GET API calls send the Django CSRF token from the csrftoken cookie.
    - Every role-restricted case segment (stage or side view) is listed in CASE_TAB_ROLES and enforced by routeIsAuthorized and CaseWorkspace.
  validation_commands: ["cd frontend && bun run test", "cd frontend && bun run lint"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-14T08:21:12.744Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-ba3c81a46e6c8fd90f3636c8
    resource: repo://apps/api/resources/correspondence.py
  - id: openwiki-source-7efdb9e2f96e6e99985ca1d1
    resource: repo://apps/api/resources/records_misc.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-00ca77f306aacfaea18f724e
    resource: repo://apps/api/spa.py
  - id: openwiki-source-98da614756cb2d54679c495f
    resource: repo://apps/api/tests/test_agent_capabilities.py
  - id: openwiki-source-4bd70c2aedcbee0476c35edd
    resource: repo://frontend/e2e/officer-fee-estimate-and-deposit.spec.ts
  - id: openwiki-source-9480a86e849b0d4971419814
    resource: repo://frontend/e2e/officer-one-step-release.spec.ts
  - id: openwiki-source-e1203af9dfebfe1b0264745d
    resource: repo://frontend/src/api/client.ts
  - id: openwiki-source-454c9bcdde0b77b35e0fc994
    resource: repo://frontend/src/App.tsx
  - id: openwiki-source-d894a339defba7171d9cf2f4
    resource: repo://frontend/src/case/CaseWorkspace.test.tsx
  - id: openwiki-source-1612a5a12c539fd5aa06ef6e
    resource: repo://frontend/src/case/CaseWorkspace.tsx
  - id: openwiki-source-2448717977d1c53c8e885247
    resource: repo://frontend/src/case/LegacyScopedRoutes.tsx
  - id: openwiki-source-0611e296e56be5a11b4098c8
    resource: repo://frontend/src/nav.test.ts
  - id: openwiki-source-07bbd86ea5bb5a1bc5f59fde
    resource: repo://frontend/src/nav.ts
  - id: openwiki-source-c73fa76414480d8472940bc5
    resource: repo://frontend/src/pages/Email.tsx
  - id: openwiki-source-e0df8dd4fc7201a0d5ac735f
    resource: repo://frontend/src/pages/Installments.test.tsx
  - id: openwiki-source-baa78f487919eaae389b7149
    resource: repo://frontend/src/pages/Installments.tsx
  - id: openwiki-source-160e8d5fa73076587399e45f
    resource: repo://frontend/src/pages/Requests.tsx
  - id: openwiki-source-90295a5be58632405f401b8c
    resource: repo://frontend/src/pages/SectionIndex.tsx
  - id: openwiki-source-6572acf876ddbfb26dcf27a6
    resource: repo://frontend/src/pages/Today.tsx
  - id: openwiki-source-85f39709cae120e0211b7670
    resource: repo://frontend/src/theme.ts
  - id: openwiki-source-eb9e1e5675ed46649d213ddb
    resource: repo://frontend/src/today.ts
  - id: openwiki-source-378e3cf05ab0d05d335c68d5
    resource: repo://frontend/vite.config.ts
generated: { by: "openwiki/0.9.0", at: "2026-12-14T08:21:12.744Z" }
---

# Staff Frontend Shell, Routing, and API Client

The staff workspace is a React 19 and TypeScript single-page app in `frontend/`, built
with Vite and styled with Tailwind. It owns screens, not legal decisions. Requests,
deadlines, exemptions, fees, installments, and audit records are enforced by the Django
staff API that the app calls. Every outcome an officer can reach on a screen is also a
REST primitive that agents can call ([agent parity](agent-parity.md)). The main user is
the `records_officer` role, and the screens are written for that person's daily work.

Read this page before adding a screen, changing which roles see a route, changing how
the browser calls the API, or changing how a list, bulk action, or release step behaves.
Domain behavior belongs in the owning domain page.

## Staff UI rules

[`AGENTS.md`](../../AGENTS.md) sets eight staff UI rules for every screen. They were set
after a session of broken and confusing screens, and they are the test a screen change
must pass. In short:

1. **Plain words.** Screens, tabs, and buttons use the words the officer says aloud. The
   menu reads "Today", "Requests", "Email", "New request", and "Settings" (`PRIMARY_NAV`
   in `frontend/src/nav.ts`). No invented terms.
2. **Everything is reachable.** Every staff page is in the menu or linked from a page
   that is. There are no URL-only screens. Review, Decisions, and the Oversight index are
   reached from Today or Settings. The Settings landing page lists configuration and the
   Reports cards for Oversight, both built from the same registry
   (`frontend/src/pages/SectionIndex.tsx`).
3. **One place per job.** Mail that is not on a request lives on Email. Requests live on
   Requests. A requester's replies live on that request's Messages tab, and the Email
   subtitle says so. Old Inbox views redirect to these two pages instead of living on.
4. **Counts match the rows.** Each Email tab's count comes from the work-item counts for
   the queue that tab lists. On Requests, the officer's focus chips show a count only
   while the view is open requests.
5. **Every row can be acted on.** The Requests table offers row selection to the
   `records_officer` role only, and other roles get no checkboxes, so no list mixes
   selectable and unselectable rows. Email rows carry a "Work details" link that opens the
   item, so a flagged or held row can always be read.
6. **Repeated work is one action.** The Requests bulk notice bar drafts one notice for
   many selected cases and then sends them. A denial can run both steps in one click. See
   [Requests and Email](#requests-and-email).
7. **Sensible defaults.** Lists open on open items. Requests opens on open requests, and
   "All closed" or a single status is a filter. Today lists open cases, most urgent first.
8. **Use it before calling it done.** A change is clicked through in a browser against
   production-like data (Postgres, real roles). Passing tests alone are not evidence that a
   screen works. This is a review rule, not something the code enforces.

The parity rule that binds the UI to the API is stated under
[GUI and agent parity](#gui-and-agent-parity).

## Two front doors

`frontend/src/App.tsx` mounts two trees under one `BrowserRouter`:

- **Public:** `/request` (`PublicRequestForm`) and `/request/submitted`
  (`PublicRequestReceipt`). These are outside the staff shell and need no session. The
  public form is the anonymous intake described in [requests](../domain/requests.md#intake-and-triage).
- **Staff:** every other path goes to `StaffApp`. The app first calls `useMe()` from
  `frontend/src/api/auth.ts`. While it is pending, the user sees a session spinner. On
  error or an empty session, the user sees `Login`. The login screen offers only Google
  sign-in in deployed mode, and a password form only in local developer mode
  ([Google identity](google-identity.md)).

```mermaid
flowchart TD
    A[Browser request] --> B{"Path is /request or /request/submitted"}
    B -->|yes| P[Public intake screen, no session]
    B -->|no| C[StaffApp calls useMe]
    C -->|pending| S[Session spinner]
    C -->|error or no user| L[Login screen]
    C -->|user| D{routeIsAuthorized for pathname and roles}
    D -->|yes| R[Mount screen inside AppLayout]
    D -->|no| N[Not authorized screen]
```

Caption: a staff route mounts only after the session loads and the client-side role
table allows it. The denial is for the screen only. The API still checks each call.

## Role-aware routes and navigation

`frontend/src/nav.ts` is the single registry for the authenticated shell. Its navigation
lists feed `ROUTE_ROLES`, the map that guards each path.

| Registry | What it covers |
|---|---|
| `PRIMARY_NAV` | Today (all workflow roles), Requests (workflow roles), Email (`records_officer` and `admin`, with badge counts for unmatched, unreadable, and bounced mail), New request (`/staff-intake`, `records_officer` and `intake_clerk`), and Settings (`/configuration`, every role) |
| `LINKED_ROUTES` | Routes reached from Today or Settings rather than the menu: Review (`records_officer`, `reviewer`), Decisions (`records_officer`, `reviewer`; see [decision batches](../domain/decision-batches.md)), and the Oversight index |
| `CONFIGURATION_NAV` | Agent access, identity and integrations, system registry, message templates, exemptions, knowledge pack ([knowledge pack](../domain/knowledge-pack.md)), district counsel domains, district settings, and message operations |
| `OVERSIGHT_NAV` | JLARC reporting, audit log ([audit trail](../domain/compliance.md#audit-trail)), AI evaluation ([advisory model comparison](../domain/advisory-evaluation.md), `records_officer` only), and AI agreement ([AI-human agreement](../domain/advisory-ai.md#ai-human-agreement), `records_officer` only) |

- `visibleNav(items, roles)` filters a list to the items that share a role with the user.
  `AppLayout` builds the menu from `PRIMARY_NAV` this way.
- `routeIsAuthorized(path, roles)` checks the path pattern (`/work/:id`,
  `/requests/:number`, or an exact registry path). A case path such as
  `/requests/<number>/<tab>` is checked against `CASE_TAB_ROLES`. An unknown tab is denied.
- `defaultLanding(roles)` chooses the first screen. Any workflow role other than admin
  (records officer, liaison, reviewer) lands on `/today`, intake clerks on
  `/staff-intake`, and admins on `/configuration`. The `nav.test.ts` role table pins each
  case.

Role names come from `StaffRole` in `frontend/src/api/auth.ts`: `records_officer`,
`intake_clerk`, `liaison`, `reviewer`, and `admin`. Those names must match the server's
roles. `nav.ts` says that API role policies remain authoritative.

### Case stages and views

A case opens at `/requests/:number/:segment`. `CaseWorkspace` in
`frontend/src/case/CaseWorkspace.tsx` accepts seven stage segments (`intake`, `scope`,
`collect`, `review`, `redact`, `release`, `close`) and two side views (`messages`,
`activity`). The stage rail that orders them is derived on the server
([case stage rail](../domain/case-workspace.md#the-stage-rail)).

- **Roles.** `CASE_TAB_ROLES` in `nav.ts` gives each segment its roles. Stage roles come
  from `STAGE_ROLES`, so `scope` is Records Officer only, and `review` is Records Officer,
  Reviewer, and Admin. `messages` is Records Officer and Liaison. `activity` is every
  workflow role.
- **Shown, not linked.** The rail lists every stage so progress reads the same for
  everyone. A stage the viewer cannot open renders without a link (`StageRail` and
  `roleCanOpen`).
- **Direct URLs.** A direct URL to a segment the user cannot use shows a "Not authorized"
  screen and does not mount the content (`CaseWorkspace.test.tsx`, "shows a useful denial
  without mounting an unauthorized direct tab").
- **What each stage mounts.** `TabContent` picks one stage's screens. Intake shows
  `RequestDetail` in overview mode, with the running log and the time-entries panel. Scope
  shows the scoping trail and the Vault count form. Collect shows `CollectionCards`,
  Tasks, Preservations, and the upload panel. Review (`ReviewStage`) shows `ReviewFlight`
  by default, or the record list with `?view=records`. Only Records Officers and Reviewers
  get the one-by-one flight; other roles see the record list
  ([record review](../domain/record-review-and-handling.md#keyboard-review-in-the-case-review-tab)).
  Redact shows `RedactionProposals`, and Release shows `Installments`
  ([Installments](#installments)). Close shows the closure readiness card and the
  close-mode `RequestDetail`. Messages mounts `CorrespondencePanel`, and Activity mounts
  `CaseActivityFeed` in full.
- **Server tab names.** Some server payloads still name pre-rail tabs (`next_action.tab`,
  closure blockers). `caseTabPath()` maps them to stage URLs, and `?view=records` is kept
  for the record list. `stageLabel()` gives the rail name for either form.

Each stage's decision card shows its state and open count. Only the current or blocked
stage asks for a call, and the card links to the evidence below it (`#stage-evidence`).

## Requests and Email

Mail and cases are split into two pages, so an officer does not search two lists for one
job.

**Requests** (`/requests`, `frontend/src/pages/Requests.tsx`) lists every request.

- The default view is open requests. For a `records_officer` it calls
  `/api/staff/requests/?queue=inbox`, which carries triage flags. Other roles and the
  closed or all-status views use the plain `status` filter. "All closed", "Every status",
  and one named status are the status choices.
- Focus chips narrow the list. "All" and "Assigned to me" are for every workflow role.
  "5-day response due", "New email", and "Unpaid fee" are officer only, and show open
  counts from the shell's work-item counts. `?focus=mine` and `?focus=new_email` are the
  links that older Inbox views redirect to.
- Search matches case number, requester, or request text. Sorting is server-side through
  `caseSort.ts`, and the list pages 50 rows at a time (`CASE_PAGE_SIZE`). A new filter
  returns to page one.
- Selection is for `records_officer` only. A selected request is sent with the bulk bar
  only when it is on screen, so a selection under another filter, search, or page is
  never acted on.

`BatchNoticeBar` is the bulk action for officers, and it is deliberately two steps:

```mermaid
flowchart LR
    S[Officer selects requests on Requests] --> D[Draft one notice per case: correspondence/batch/closure-drafts]
    D --> R{Read the drafts}
    R -->|Send the drafts| X[Second confirmation: correspondence/batch/approve-and-send]
    R -->|Leave them as drafts| Z[Drafts stay on each case's Messages tab]
    S -->|Deny and close, bot-request denial| Y[Draft and send in one click, each case closed as denied when its letter goes out]
```

Caption: the bulk notice flow drafts one notice per selected case, then requires a second
confirmation before any send.

The code comment gives the reason: a bulk send with no intermediate state could reach
many requesters before anyone read the text, so each draft is rendered for its own case
and a second confirmation is required. Non-payment closures cannot be drafted in bulk,
because the amount owed differs per case. Rule 6 asks that bulk work finish the job, and
the send step is the documented exception that keeps a human confirmation.

**Email** (`/email`, `frontend/src/pages/Email.tsx`) holds mail that is not on a request yet.

- Tabs: "No matching request" and "Couldn't be read" are for `records_officer` only, and
  "Bounced" is for every workflow role. Each tab's chip shows its waiting count.
- The first two tabs render `InboundCorrespondenceReview` for the `unmatched` or
  `quarantined` queue. "Bounced" lists the `inbox_delivery_exceptions` work-item queue,
  and the officer gets a link to the source case.
- Non-officers see only the Bounced tab, so the default tab is the first one they can use.
- Old `/inbox` mail views redirect to these tabs (see [retired URLs](#retired-urls)).

The screens do not decide anything. Triage, matching, and send decisions are server
actions that the screens call.

## Today, the home screen

`/today` is the default landing for workflow roles. `frontend/src/pages/Today.tsx`
lists every open case, most urgent first, and gives each one next step.
`frontend/src/today.ts` holds the presentation rules:

- **Cases.** The list calls `GET /api/staff/requests/?status=open&ordering=due&page_size=200`.
  A search box switches it to `?search=…&ordering=due&page_size=200`. The client follows
  `next` links, so the list is complete rather than cut at one page. Each row carries the
  `stage` object the server computes for the case rail
  ([case stage rail](../domain/case-workspace.md#the-stage-rail)). The ordering is the
  server's due-date sort (`CASE_ORDERINGS` in
  [`apps/api/resources/requests.py`](../../apps/api/resources/requests.py)).
- **Next step.** `nextStep(row)` turns the current stage into one action and route.
  An intake case for a `public_records` matter offers "Send acknowledgment" in Messages,
  because only that matter kind owes a requester acknowledgment (rule 13 in
  [`AGENTS.md`](../../AGENTS.md)). A blocked scope or release stage is shown as waiting
  on the requester or the deposit, with a secondary button.
- **Due labels.** `dueLabel` renders the due date relative to the Pacific date
  (`pacificDateString` in `frontend/src/date.ts`): "3 days late", "Due tomorrow", or a
  calendar date. Deadline math itself stays in [compliance](../domain/compliance.md).
- **Needs you.** Chips come from `GET /api/staff/work-items/counts/` (unmatched email,
  quarantined email, delivery exceptions), each linking to its Email tab, and from the
  count of proposed decision batches, linking to `/decisions`. The work queue semantics are
  in [work queue](../domain/work-queue.md).

Today decides nothing. It reads server state and links to the stage that owns the next
call. Focused test: `frontend/src/pages/Today.test.tsx`. Run
`cd frontend && bun run test -- src/pages/Today.test.tsx`.

## Installments

The Release stage of a case (`/requests/:number/release`) mounts `Installments`
(`frontend/src/pages/Installments.tsx`) with the case's request number. `CaseWorkspace`
passes `roles` and `requestNumber` and keys the screen by request number. The screen is
where an officer turns release-ready records into a requester installment: the package,
the fee, the requester notice, and the download link. The rules behind each step are in
[installments and release](../domain/installments-and-release.md) and
[fees and deposits](../domain/fees-and-deposits.md). This section covers what the screen
does and how it calls the API.

The screen has four parts, top to bottom:

- **Release package** (`records_officer` only). Three numbered steps.
  1. **Build package** calls `POST /api/staff/requests/<number>/release-package/`. The
     server opens an installment from every release-ready record, generates the exemption
     log when one is needed, and prepares the package. The server comment says it never
     releases or sends. A blocker in the response becomes a link to the case tab that
     fixes it, except the Releases tab itself.
  2. **Preview** states whether the exemption log is included, the package size, and any
     fee due. It lists the packaged records, with withheld and redaction counts.
  3. **Release and send** appears only after the package is prepared. While a fee balance
     is unpaid, the step says "Record the fee payment before releasing" instead of
     offering the button. The button opens a confirmation dialog, then calls
     `POST /api/staff/installments/<id>/release-and-send/` with `is_final`.
- **Choose records for a partial installment** (`records_officer` only, folded in a
  `details` element). A table of release-ready records with an Include checkbox per
  record and a "Select all" control. "Create installment (n)" posts the selected record
  ids to `POST /api/staff/installments/`.
- **Fee panels.** Three panels for the adopted fee rules:
  - The adopted fee schedule, entered on the screen and sent to
    `POST /api/staff/fee-schedules/`. The schedule form carries the basis
    (`statutory_default` or `actual_cost`), the per-page and per-file rates, and the
    counsel and adoption references.
  - A waiver floor, sent to `POST /api/staff/fee-waiver-floors/`.
  - Deposit gates, scoped to `collection` or `production`, created with
    `POST /api/staff/fee-deposit-gates/`, paid through `record-payment/`, and lifted
    through `lift/` with a reason.
  The panels lead when a fee applies, meaning an open deposit gate or an unpaid balance
  on a live installment. Otherwise they fold under "Fees and deposits — no fee applies".
- **Installments table.** One row per installment, with a state badge chosen in a fixed
  order: Revoked, then Needs exemption log, Needs package, Released, Fee paid, Ready for
  release with no fee, and Awaiting payment. Row actions call the installment endpoints
  for fee assessment (`assess-fee/`, with the current schedule id), payment
  (`record-payment/`), access codes (`set-access-code/` and `clear-access-code/`),
  contents (`set-items/`), exemption log, prepare, revoke, and release.

The "open" installment that the package card works on is the newest one that is neither
released nor revoked. Build package finishes that installment before another opens. When
ready records remain outside it, the screen says how many, and the officer builds again
after release.

```mermaid
sequenceDiagram
    participant O as Records Officer
    participant I as Installments screen
    participant A as Staff API
    O->>I: Build package
    I->>A: POST release-package for the request
    A-->>I: Prepared installment or blocker
    O->>I: Release and send
    I->>A: POST release-and-send with is_final
    A-->>I: Download link and notice id
    I->>I: Refresh installments and case reads
```

Caption: the one-step release path. The server drafts and sends the requester notice in
the same action as the release, and the screen only shows the result.

Behavior the screen depends on:

- **Server decides the rules.** The screen collects officer choices and displays server
  state. The adopted-schedule comment says the server still enforces the RCW 42.56.120
  caps. A waiver floor is adopted but waives nothing by itself, and the assessment
  prompts the officer when a fee falls under the floor.
- **Notice failure is a stated state.** The release mutation's `onError` refreshes the
  reads. If the server reports `installment_notice_unsent`, the release stands with its
  notice still a draft, and the row shows Released, not pending.
- **Contents are editable only before packaging.** Membership of an open installment
  changes through `set-items/`. Once a package is prepared, the contents lock and the
  edit action disappears.
- **Ready lists are server-filtered.** The partial-installment list asks for
  `release_ready=true&unreleased=true`, so only records no live installment holds appear.
  Editing an open installment also loads the records it already holds.
- **Access codes are never read back.** The typed code is sent once. Closing the dialog,
  saved or not, clears it from the screen state.
- **Revocation and deposit lifts need a reason.** The screen checks length with the
  shared reason rule before sending.
- **Every change refreshes the case.** Each installment mutation invalidates the
  installment list, both release-ready lists, the case summary, and closure readiness, so
  the Today and Requests views and the closure card stay consistent with the release.

**Parity.** Each installment action is a registered `installments.*` capability in
`apps/api/capabilities.py` with the Release stage as its UI route. The exception is
`installments.release`, which has no UI route and is listed in
`AGENT_ONLY_CAPABILITIES` in `apps/api/tests/test_agent_capabilities.py`. The screen uses
`release-and-send` instead, so the two-step release-then-notify sequence is one officer
action.

**Tests.** `frontend/src/pages/Installments.test.tsx` covers the screen: officer
confirmation before a package is prepared, no prepare controls for a reviewer, the
exemption-log gate, the one-step release and its notice-not-sent state, schedule
activation before fee assessment, payment, the ready list, revocation reasons, access
codes, set-items and locked contents, the waiver floor, deposit gates and lift reasons,
paged ready lists, build and preview, the blocker link, fee-panel folding, the partial
installment exclusions, and reopening an expired download. Browser checks run in
`frontend/e2e/officer-one-step-release.spec.ts` and
`frontend/e2e/officer-fee-estimate-and-deposit.spec.ts`. Run the unit file with
`cd frontend && bun run test -- src/pages/Installments.test.tsx`.

## Screen map

Every route in `App.tsx` mounts one screen behind `guard(...)`. The owning domain page
holds the rules that screen displays.

| Route | Screen (`frontend/src/pages/` unless noted) | Owning page |
|---|---|---|
| `/today` | `Today.tsx` | this page, [case workspace](../domain/case-workspace.md) |
| `/requests` | `Requests.tsx` | [case workspace](../domain/case-workspace.md), [requests](../domain/requests.md) |
| `/requests/:number/:tab` | `case/CaseWorkspace.tsx` (stage tabs mount `Tasks.tsx`, `Installments.tsx` on the Release stage, `RecordItems.tsx`, `case/RedactWorkspace.tsx` for the Redact stage, and others) | [case workspace](../domain/case-workspace.md), [Redact stage](../domain/record-review-and-handling.md#the-redact-stage), [installments and release](../domain/installments-and-release.md) |
| `/work/:id` | `WorkItem.tsx` | [work queue](../domain/work-queue.md) |
| `/email` | `Email.tsx` (tabs mount `InboundCorrespondenceReview`) | [correspondence](../domain/correspondence.md) |
| `/review` | `Review.tsx` | [record review](../domain/record-review-and-handling.md) |
| `/decisions` | `Decisions.tsx` | [decision batches](../domain/decision-batches.md) |
| `/staff-intake` | `StaffIntake.tsx` | [requests](../domain/requests.md#intake-and-triage), [case workspace](../domain/case-workspace.md) |
| `/oversight` | `SectionIndex.tsx` (`OversightIndex`) | this page |
| `/oversight/reporting` | `Reporting.tsx` | [JLARC annual reporting](../domain/jlarc-reporting.md) |
| `/oversight/audit` | `Audit.tsx` | [audit trail](../domain/compliance.md#audit-trail) |
| `/oversight/ai-evaluation` | `AiEvaluation.tsx` | [advisory model comparison](../domain/advisory-evaluation.md) |
| `/oversight/ai-agreement` | `AiAgreement.tsx` | [AI-human agreement](../domain/advisory-ai.md#ai-human-agreement) |
| `/configuration` | `SectionIndex.tsx` (`ConfigurationIndex`) | [configuration](configuration.md) |
| `/configuration/agent-access` | `AgentAccess.tsx` | [personal access tokens](personal-access-tokens.md) |
| `/configuration/identity` | `IdentitySettings.tsx` | [Google identity](google-identity.md) |
| `/configuration/registry` | `Registry.tsx` | [collection and Vault](../domain/collection-and-vault.md) |
| `/configuration/message-templates` | `MessageTemplates.tsx` | [message templates](../domain/message-templates.md) |
| `/configuration/exemptions` | `Exemptions.tsx` | [compliance](../domain/compliance.md#exemption-taxonomy) |
| `/configuration/knowledge` | `Knowledge.tsx` | [district knowledge pack](../domain/knowledge-pack.md) |
| `/configuration/counsel-domains` | `CounselDomains.tsx` | [record facts and tags](../domain/record-facts-and-tags.md) |
| `/configuration/settings` | `DistrictSettings.tsx` | [configuration](configuration.md) |
| `/configuration/correspondence` | `Correspondence.tsx` | [correspondence](../domain/correspondence.md#operations-and-readiness) |

Retired paths redirect to these routes (see [retired URLs](#retired-urls)). The screen
does not decide access. `ROUTE_ROLES` in `nav.ts` gates each one, and the API still checks
every call.

## Retired URLs

`App.tsx` keeps redirects for retired paths so bookmarks still work. Each redirect goes to
the screen that now does the job.

- `/cases` goes to `/requests`, and `/my-work` goes to `/requests?focus=mine`.
- `/inbox` goes through `LegacyInboxRedirect`. Mail views (`unmatched`, `quarantined`,
  `delivery_exceptions`) go to the matching Email tab. Other views keep their meaning as a
  Requests focus: `needs_attention`, `new`, and `received` become `new_email`;
  `awaiting_statutory_response` becomes `response_due`; `fee_unpaid` and `personal` become
  `fee_unpaid` and `mine`.
- `/requests/:number` without a tab goes to the Intake stage, or to Messages when a message
  id is given (`LegacyRequestRedirect`).
- `/correspondence` goes through `LegacyCorrespondenceRedirect`, which chooses Email,
  a request's Messages tab, Message operations, or Requests by role and by the legacy
  filters.
- Pre-rail case tabs redirect to their stage. `LEGACY_CASE_TABS` maps `overview` to
  `intake`, `collection` to `collect`, `records` to `review`, and `releases` to `release`.
  `CaseWorkspace` keeps the query string, so `?view=records` still opens the record list.
- `/intake`, `/registry` and other configuration paths go to `/staff-intake` and
  `/configuration/...`. `/reporting` and `/audit` go to `/oversight/...`.

Legacy case-scoped correspondence URLs are tested in
`frontend/src/case/LegacyScopedRoutes.test.tsx`, which covers filter preservation and
dropped filters.

## Serving and build

- **Production.** Django serves the built shell from `frontend/dist/index.html` for every
  non-API route. `apps/api/spa.py` (`index`) injects `data-auth-mode` from the
  `PRR_AUTH_MODE` runtime setting and a `data-google-login-url` into the root element.
  It sets the public-form cookie and `Cache-Control: no-store` on `/request`. Without a
  build, it returns a fallback page that asks for `bun run build`. Settings are read
  through [configuration](configuration.md).
- **Build base.** `vite.config.ts` sets `base: '/static/app/'`, so assets load under the
  Django static path.
- **Development.** `bun run dev` serves Vite and proxies `/api` to `http://127.0.0.1:8000`,
  the Django process ([deployment](../operations/deployment.md)).

## Themes and design tokens

The look of the shell comes from a vendored design system, not from app code. The
Nexus tokens and bundle are copied into `frontend/src/nexus/` and imported by
`frontend/src/index.css` (`tokens.css` in the base layer, `bundle.css` in the
components layer). `frontend/src/nexus/SOURCE.txt` pins the upstream commit, and the
folder must not be edited by hand; `frontend/src/nexus-foundation.test.ts` checks that
the pin and the files exist. [`frontend/README.md`](../../frontend/README.md) describes
how to copy a newer export.

`frontend/src/theme.ts` chooses a `data-theme` value on `<html>` from five themes:
`nexus`, `commons`, `dark`, `commons-dark`, and `high-contrast`. A user picks one in
`ThemePicker` (`frontend/src/ui/ThemePicker.tsx`, mounted in the shell by
`layout/AppLayout.tsx`), or leaves it on "Match this device". In that mode,
`resolveTheme` reads `prefers-contrast: more` and then `prefers-color-scheme: dark`,
and falls back to `nexus`.

- The choice is a browser preference stored under `prr-theme` in local storage. It is
  never a district setting, so it does not go through [configuration](configuration.md).
- `main.tsx` calls `startTheme()` before the app mounts. That applies the stored
  choice and listens for device changes while the choice is "system".
- Storage that is blocked falls back to the device setting for the page.

Focused tests: `frontend/src/theme.test.ts` (resolution, persistence, and listeners),
`frontend/src/ui/TrustFooter.test.tsx` (its footer test loops over all five themes), and
`frontend/src/nexus-foundation.test.ts` (the vendored files). Run one with
`cd frontend && bun run test -- src/theme.test.ts`.

## API client contract

`frontend/src/api/client.ts` exports `api<T>(path, options)` and `ApiError`.

- Requests use `credentials: 'same-origin'`. Non-GET requests send `X-CSRFToken` from the `csrftoken` cookie.
- JSON bodies get a JSON `Content-Type`. `FormData` bodies are sent as they are, for uploads.
- A non-JSON response becomes an `ApiError` with a generic detail.
- `ApiError.messageFrom` prefers a `detail` string. Otherwise it joins field errors.
- For a GET with a paginated `results` body, `api` follows `next` and combines the pages.
  It throws if the `next` chain loops. Pass `fetchAllPages: false` to fetch one page.
  Screens that need a bounded first page use this option, such as the request list, the
  Email bounced list, and the message workspace.
- `unwrap(payload)` accepts either a paginated envelope or a bare array, so a screen
  reads list endpoints the same way whichever shape the server returns.

## Case message workspace

The case Messages view renders `CorrespondencePanel`, which mounts `MessageWorkspace`
(`frontend/src/messages/MessageWorkspace.tsx`) for one request. The workspace is a
browser over that request's correspondence. The server decides which rows exist and
which actions a role may take, as described in [correspondence](../domain/correspondence.md#staff-rest-api).

- **Two modes.** `messages` mode lists `GET /api/staff/correspondence/` filtered to
  the request. A search term switches it to `POST /api/staff/correspondence/search/`.
  `threads` mode lists `/api/staff/correspondence/threads/`. Selecting a thread then
  calls `/api/staff/correspondence/thread-messages/?request=<number>&thread=<token>`.
  The server checks that the request is authorized and scopes the messages to the
  representative message's provider thread (`thread_messages` in
  [`apps/api/resources/correspondence.py`](../../apps/api/resources/correspondence.py)).
  A call without `request` is refused.
- **Bounded paging.** Pages come from `useInfiniteQuery` with `fetchAllPages: false`,
  so the browser loads one page at a time and follows `next` only when the reader asks.
  `pageNext` keeps the next link on the current origin.
- **Bounded cache.** `frontend/src/messages/boundedInfiniteCache.ts` trims an infinite
  query back to its first page when it is invalidated or marked stale
  (`invalidateBoundedInfiniteQueries`, `markBoundedInfiniteQueriesStale`). The
  correspondence panel, the inbound review screen, and the correspondence page call
  these after mutations, so a long thread does not keep every loaded page in memory.
- **Filters.** `FILTER_KEYS` in `MessageWorkspace.tsx` lists the filters sent to the
  server (direction, kind, status, work and read state, delivery and matching state,
  attachments, date range, assignee). The server validates them.

Focused tests: `frontend/src/messages/MessageWorkspace.test.tsx` and
`frontend/src/messages/boundedInfiniteCache.test.ts`. The server side of
`thread-messages` is in `apps/api/tests/test_correspondence_workspace.py`. Run
`cd frontend && bun run test -- src/messages` for the client. Keep the page-size and
trim behavior in `boundedInfiniteCache.ts` in step with any change to the paging contract.

## Helpers that mirror server contracts

Some frontend modules restate a server rule so the screen can display it. Five of the six
have a server-side twin; the queue-count announcer has none. Where a twin exists, a shared
fixture or a server test pins the rule, except `statutory.ts` and `caseStatus.ts`, which have no
dedicated unit test and are covered through the screen tests listed below. The screens never
decide legal outcomes with them.

`frontend/src/work.ts` is the other side of this boundary: it declares the PII-minimal
work-item response types (`WorkItemSummary`, `WorkItemDetail`, `WorkItemCounts`) and
`DISPOSITION_LABELS`. Those shapes follow the serializers in
[`apps/api/resources/work_items.py`](../../apps/api/resources/work_items.py), and the queue
semantics are in [work queue](../domain/work-queue.md).

| Module | What it mirrors | Invariant | Tests |
|---|---|---|---|
| `frontend/src/caseStatus.ts` | `RequestStatus` in `apps/records/models.py` | `statusLabel` and `statusTone` are the only label and colour source for a request status, so the case workspace, Requests, and the request detail agree. A closed case is neutral, a denial is red, and an unknown status falls back to neutral rather than active blue. `TERMINAL_STATUSES` is the no-work-owed set. See [requests](../domain/requests.md). | `pages/RequestDetail.test.tsx`, `pages/Requests.test.tsx`, `case/CaseWorkspace.test.tsx` |
| `frontend/src/statutory.ts` | The initial-response ladder in `apps/api/resources/requests.py` | Labels and tones name the outstanding step. A draft, an approval, or a queued message is never shown as a delivered response. `outstandingStatutoryStep()` returns no step for a terminal state or for the provider's `deliver` step. See [initial response](../domain/initial-response.md). | `pages/CorrespondencePanel.test.tsx`, `pages/RequestDetail.test.tsx`, `pages/Requests.test.tsx` |
| `frontend/src/vaultQuery.ts` | `vault_query_from_intent()` in `apps/records/vault_counts.py` | Required terms are AND-ed and alternatives form one OR group, so the Count button and the automatic count scope the same search. Both read `frontend/src/vaultQueryCases.json`. See [collection and Vault](../domain/collection-and-vault.md#query-construction). | `vaultQuery.test.ts`, `apps/records/tests/test_scope_conversation.py` (`VaultQueryFromIntentTests`) |
| `frontend/src/vaultSources.ts` | `source_count_summary()` in `apps/records/vault_counts.py` and the Vault task kinds in `apps/records/models.py` | Each Google source (Gmail, Drive, Chat) reads as counting, as a number, or as not available with a plain reason. A source is never silently left out. A count from before Drive and Chat keeps the Gmail-only headline. `VaultSourceCounts.tsx` renders the rows on the request detail page, and `ScopingTrail.tsx` uses the same text. See [collection and Vault](../domain/collection-and-vault.md#count). | `vaultSources.test.ts`, `case/VaultSourceCounts.test.tsx`, `apps/records/tests/test_vault_source_counts.py` |
| `frontend/src/scopeCountNotice.ts` | The latest Vault count from `apps/records/vault_counts.py` | Warns when a typed count differs from the latest complete count or while one is running. It never blocks sending. | `scopeCountNotice.test.ts` |
| `frontend/src/caseSort.ts` | `CASE_ORDERINGS` in `apps/api/resources/requests.py` | `CASE_SORT_KEYS` must match the server whitelist. An unknown `?sort=` value is dropped, not sent. Sorting is server-side. The cycle is ascending, descending, then the view's default order. | `caseSort.test.ts`, `RequestsOrderingTests` in `apps/api/tests/test_requests.py` |
| `frontend/src/queueCounts.tsx` | The shell's work-item counts | `QueueCountStatus` announces changed counts politely to screen readers. The first render stays silent. | `queueCounts.test.tsx` |

Sort keys are ordered nulls-last in both directions on the server, so a deadline column
puts undated cases at the bottom either way. The `requester` sort is restricted to Records
Officers on the server (`_IDENTITY_ORDERINGS`), and the screen must not assume that every
role can use it.

## GUI and agent parity

Rule 10 in `AGENTS.md` makes parity mandatory: every staff-UI outcome needs an atomic REST
primitive registered in `apps/api/capabilities.py` in the same change. A screen that does
something no primitive can do is a defect, and so is a primitive with no screen unless it
is a named exception.

`apps/api/tests/test_agent_capabilities.py` enforces this from the frontend side:

- `test_every_gui_api_operation_has_an_agent_capability` extracts every `/api/staff/`
  operation the frontend calls and requires it to match a registered capability that names
  a UI route. A new call without a registration fails the test.
- `test_every_advertised_ui_route_is_served_by_the_staff_router` parses the `path=` values in
  `App.tsx` and fails if a capability advertises a route the router does not serve. Agents
  hand an officer that route, so a dead route would send them nowhere.
- `test_case_ui_routes_name_a_stage_of_the_rail` checks that every case action points at one
  of the seven stages or the Messages and Activity views.
- `AGENT_ONLY_CAPABILITIES` lists the few named capabilities that intentionally have no
  screen, such as approve-without-send, release-without-notice, and decision-batch
  proposal. Each entry must still be registered and must have no UI route, so the list
  cannot rot silently.

When you add a staff outcome, add its primitive to `capabilities.py` with its UI route, then
run the test. The test is the enforcement point; this page only describes it.

## Change guidance

- **New screen.** Add the page under `frontend/src/pages/`, mount it in `App.tsx` inside
  `guard(...)`, and add a `NavItem` with the roles to the right registry in `nav.ts`.
  If it is not in the menu, link it from a page that is. Add a row to the
  [screen map](#screen-map). Without the `ROUTE_ROLES` entry, `routeIsAuthorized` denies
  the route. Register the outcome's capability in `apps/api/capabilities.py` with its UI
  route, which `test_agent_capabilities` checks ([GUI and agent parity](#gui-and-agent-parity)).
- **New case stage action or release step.** Add it under the matching stage in
  `CaseWorkspace` and `CASE_TAB_ROLES`, then register its capability with the stage route.
  Installment actions follow the same path under `/requests/:number/release`, as in
  [Installments](#installments).
- **Changed role for a screen.** Change it in `nav.ts` and in the server policy together.
  The server check is the only real control. Add tests for both the visible item and
  the denial.
- **Retired URL.** Add a `<Navigate>` redirect in `App.tsx` rather than removing the route.
  Point it at the screen that now does the job, as the [retired URLs](#retired-urls) do.
- **List or bulk change.** Check it against rules 4 to 7 above: counts equal rows, every
  row is actionable or none is, repeated work is one action, and lists open on open items.
- **Focused checks.** `cd frontend && bun run test` runs all Vitest suites under
  `src/**/*.test.{ts,tsx}`. For one file, pass its path after `--`, for example
  `bun run test -- src/nav.test.ts` or `bun run test -- src/pages/Installments.test.tsx`.
  Use `bun run lint` (`oxlint --deny-warnings`) and `bun run typecheck` (`tsc -b`) for
  static checks. `bun run build` also runs the type check and bundles the app, so run it
  when `dist/` must change for a server test. The parity contract is checked from the
  repository root with
  `PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps.api.tests.test_agent_capabilities --settings=config.test_settings`.
- **Browser check.** Rule 8 is a required step, not a test: click the change through in a
  browser against production-like data before calling it done.
- **Scope boundary.** The full Playwright end-to-end run (`bun run test:e2e`) and the
  coverage run are conditional. Use them when a change alters a whole flow or the patch
  coverage gate ([testing and quality gates](../operations/testing.md)).

## Related concepts

- [GUI and agent parity](agent-parity.md): the capability registry that screens and
  agents must both use.
- [Google identity](google-identity.md): the sign-in and role refresh that `useMe` reflects.
- [Case workspace](../domain/case-workspace.md): the screens behind `/requests/:number/:tab`.
- [Installments and release](../domain/installments-and-release.md): the release rules that
  the Installments screen displays and submits.
- [Work queue](../domain/work-queue.md): the Email, Requests, and work item screens.
- [Configuration](configuration.md): the `PRR_AUTH_MODE` setting that `spa.py` reads.
