<!-- OPENWIKI:START -->

## OpenWiki

This repository uses OpenWiki for recurring code documentation. Start with `openwiki/quickstart.md`, then follow its links to architecture, workflows, domain concepts, operations, integrations, testing guidance, and source maps.

OpenWiki deployment pages use the same direct production CDK command documented
below.

The scheduled OpenWiki GitHub Actions workflow refreshes the repository wiki. Do not hand-edit generated OpenWiki pages unless explicitly asked; prefer updating source code/docs and letting OpenWiki regenerate.

<!-- OPENWIKI:END -->

# AGENTS.md — PSD401 Public Records Request System

> Values in angle brackets (`<dev-host>`) stand in for internal names and addresses
> (standards/22 Part E). This repo is not private, so it keeps no `docs/restricted/`;
> the values are with each system's owner.

`CLAUDE.md` imports this file; edit this one.

Public Records Act request management for Peninsula School District No. 401 (WA).
Governing law: **RCW 42.56** (WA PRA) + **FERPA** (student records). Treat deadline
math and exemption logic as legal artifacts, not just features.

## Architecture rules (do not violate)

Full text, with every enforcement anchor, is
[`docs/compliance-rules.md`](docs/compliance-rules.md). Rule numbers are stable
and cited from code, tests, and ADRs; never renumber them.

1. **Django owns compliance and its own transport edges** — deadline math,
   request state, exemptions, redactions, intake, Gmail send/poll, and the audit
   trail live here and are unit tested. No external automation platform sits in a
   request or requester-correspondence path.
2. **All status changes go through `apps/records/services.transition()`** — never
   set `PublicRecordsRequest.status` directly.
3. **Every redaction/withholding requires an `ExemptionCitation` FK** (DB-level);
   the RCW 42.56.210(3) exemption log is generated from those rows.
4. **`AuditLog` and `StatusEvent` are append-only** — no update/delete paths.
5. **Requester PII is minimized** — the PRA forbids requiring purpose or identity
   beyond what's needed to respond; don't add required intake fields.
6. **Only two automated requester-facing paths** — the day-5 safety-net
   acknowledgment (`tasks.auto_acknowledge_safety_net`, in-app
   `AUTO_ACK_SAFETY_NET` switch) and the explicitly non-statutory submission
   receipt. Estimate revisions and external-response attestations are
   human-only. Two letters may be *drafted* by the system
   (`SYSTEM_PREPARED_DRAFT_KINDS`, never automated): the
   interpretation-and-estimate letter, and the scope letter after a count in
   its informational form only (CIO decision, 2026-11-08). Only a person
   approves and sends either, and the clock-stopping clarification form of the
   scope letter stays a person's choice. Guards:
   `test_compliance.test_no_automated_path_exists`, `receipt-ast-guard`,
   `scope-ast-guard`, `scope-letter-ast-guard`, `estimate-letter-ast-guard`.
7. **Footage: auto-hold always, auto-deny never** — `apps/records/triage.py`
   auto-holds every camera at each site the request names
   (`apps/records/footage_sites.py`), or every camera district-wide when no site
   is identified, with a no-expiry Aware bookmark per camera
   (`apps/integrations/avigilon/client.py`). Retention is per camera, from
   Aware's oldest retained footage. A hold narrower than the request (named
   sites only, or a date span clipped to `CAMERA_HOLD_MAX_SPAN_DAYS`) sends an
   URGENT scope notice; a Records Officer widens it district-wide with a reason
   through `triage.widen_preservation()`, which bookmarks only cameras not yet
   tried. Widening is refused while the first run is PENDING; a widen that
   cannot list Aware cameras keeps the hold's state and scope; its notices count
   only the cameras it added. Widening only preserves more, so it is a direct
   action, not a human-only handoff. Zero cameras at a named site goes to human
   adequate-search review plus an URGENT notice (`NO_CAMERAS`), never "held";
   PARTIAL sends an URGENT notice naming each short camera. A device Aware
   reports as recording no video (`capabilities.supportsVideo` false) and
   as not placed (live status `UNPLACED`) keeps a `NO_VIDEO` row with no
   bookmark and no URGENT notice (Reese Herber's decision, 2026-12-16, after
   placeholder devices failed every Swift Water hold); a placed device with
   the flag is held as usual. The
   row stays on the Preservations page and in the status note
   until a human checks Aware and excludes it with a reason. Where no camera
   retains the window, a human completes the search and chooses the response.
   There is no auto-denial code path and none may be added. Camera exclusion
   is human-only with a reason (`triage.exclude_camera()`, AST-guarded against
   background callers). Release is automatic, never a click:
   `tasks.release_due_footage_preservations` (hourly beat, and after every
   closing transition) is the only caller of `triage.release_preservation()`.
   A hold is released once the request and any case of record it was merged
   into are closed: at closing for fulfilled, withdrawn, duplicate, and
   non-request closures, and `triage.PRA_SUIT_WINDOW` (one year,
   RCW 42.56.550(6)) after a denial, no-records, or abandoned closure. A
   request with no closing time, or reopened, is not released; one reopened
   after its release gets a timeline entry to re-preserve by hand. Release and
   exclusion keep each bookmark `RELEASE_FAILED` (not yet confirmed deleted)
   until Aware confirms its delete, so a refusal or crash stays retryable; the
   next run retries it. Release waits while a hold run is still bookmarking.
   The hold task is
   enqueued only after intake commits, and claims each camera before calling
   Aware, so two runs never bookmark one camera. If Aware is down or
   unconfigured, or a hold task crashes or stops heartbeating for 15 minutes
   (the 5-minute sweeper), holds degrade to URGENT manual instructions to
   facilities — never to silence, and never to EXPIRED. A stalled widen sends
   the notice and keeps the hold's state; a run's final save never overwrites
   what the sweeper set.
8. **The system registry routes collection** — `RecordSystem`, seeded by
   `manage.py seed_systems`; `triage.route_to_systems` opens a CollectionTask at
   once only for urgent_hold systems (bus video!), which fire a preservation
   email. Every other match, and each non-Google system the AI reading names, is
   a `CollectionSuggestion` a Records Officer approves or dismisses
   (`collection_suggestions.py`); nothing is assigned before a person approves.
9. **`request.description` is never edited after intake** — it is the legal record
   of what was asked. Clarifications are new StatusEvents; two numbers for one
   request merge only through `services.merge_requests()`.
10. **GUI/agent parity is mandatory** — every staff-UI outcome needs an atomic
    REST primitive registered in `apps/api/capabilities.py` in the same change;
    `test_agent_capabilities` fails on drift. Parity never weakens rules 6 or 7.
11. **Every integration fails closed and uses least privilege** — `POST
    /api/public/requests/` is the sole anonymous operation (write-only,
    rate-limited, no PII echo). Staff upload invitations
    (`/api/public/upload-invites/<token>/`) need the live link *and* a Google
    sign-in as the exact invited account before showing or accepting anything,
    and grant no staff role. Shared stdio MCP holds only
    `records.read_staff_api`; hosted MCP uses attributed personal staff tokens,
    never that shared identity for its gated tools, and exposes exactly five
    gated draft/proposal tools (the fifth proposes a `DecisionBatch`, which
    only a person approves in the staff UI; tokens are handed off on the
    endpoints a batch replaces). Never put tokens in source or `.env.example`.
    Unattended Vault actions are exactly two: the automatic intent *counts*
    of Gmail, Drive, and Chat (iterative scoping), which never hold, collect,
    change status, or reach the requester — Drive and Chat, which Vault's
    `matters.count` does not support, are counted with a count-only export,
    never downloaded, deleted once its count is read (`count-export-ast-guard`);
    and, only with the
    in-app `PRR_TRUST_SCOPE_MODE=auto`, the export of a finished automatic
    scoping session's final count on a request with no Vault collection yet,
    recorded `trigger=automatic` (`vault_collections.queue_automatic_vault_collection`).
    That export covers Gmail, Drive, and Chat — every source that counted above
    zero or could not be counted (CIO decision, 2026-11-08) — and places
    Gmail's targeted hold only, no Drive or Chat hold. Do not widen either
    unattended action beyond this. Web-form files are scan-gated
    `IntakeAttachment`s, never `RecordItem`s; no unscanned file is downloadable.
12. **Google group authorization stays keyless and read-only** — a dedicated
    group-reader service account plus named-user membership lookups. The staff
    name lookup uses its own keyless `prr-directory-reader` ("Users > Read" only). No private
    key, domain-wide delegation, Vault-identity reuse, or Groups Editor/Admin
    role. A `DirectStaffRoleGrant` only adds roles; it never bypasses the last-admin guard.
13. **A case's matter kind decides which law it answers to** —
    `PublicRecordsRequest.matter_kind` is fixed at intake and immutable in ORM and
    database ([ADR 0004](docs/decisions/0004-matter-kinds.md)). The public form
    and intake mailbox open only `public_records`; kinds never merge. RCW 42.56
    clocks and letters are `public_records`-only — litigation sends no requester
    mail, FERPA none asserting RCW 42.56. New statutory queries, watchdogs,
    reports, and letter kinds must say which kinds they apply to.

## Layout

Full annotated map: [`docs/architecture.md`](docs/architecture.md) §10. What it won't tell you:

- `config/` holds credentials, identity, infrastructure addresses, and the Phase A
  bootstrap switches only. District-tunable values live in `apps/configuration/`:
  read via `runtime.get()`, never `settings.PRR_*`; write via `services.set_value()`.
- `apps/records/deadlines.py` is the RCW 42.56.520 engine — read its docstring first.
- Read [`docs/record-formats.md`](docs/record-formats.md) before adding a media
  format (`apps/records/handling.py`).
- `templates/correspondence/` holds versioned requester templates with COUNSEL
  REVIEW REQUIRED markers.
- `infra/cdk/` (TypeScript, bun) is the only AWS provisioning path — no console,
  CLI, or Terraform. Stack `psd401-prr-prod` hosts production.
- `openwiki/` is generated, except `openwiki/INSTRUCTIONS.md` (the wiki brief) and
  `.openwikiignore`, which are hand-written.

## Commands

```bash
PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps --settings=config.test_settings   # run everything
uv run ruff check . && uv run python scripts/pyright_baseline.py  # lint; typecheck ratchet
uv run python manage.py makemigrations --settings=config.test_settings
uv run python manage.py seed_exemptions                       # exemption taxonomy
uv sync --locked && docker compose up -d db redis minio      # deps from uv.lock; dev services
uv run celery -A config worker -l info && uv run celery -A config beat -l info
cd infra/cdk && bunx cdk deploy psd401-prr-prod --require-approval never --profile psd401-prr-prod   # break-glass only; merges deploy via deploy.yml
```

Tests use SQLite via `config/test_settings.py`; runtime is Postgres 16. Timezone is
America/Los_Angeles and deadline math depends on it.

Production is the sole deployed target (`prr.psd401.net`). After merging to
`main`, `.github/workflows/deploy.yml` runs the single CDK deploy command above
(without `--profile`; GitHub OIDC supplies the credentials) once the `prod`
environment's reviewer approves — documented in
[`docs/aws-deploy.md`](docs/aws-deploy.md). That is the whole deployment path: the
reviewer's approval (psd-dev-standards 08's prod gate) is the only thing between
merge and that command; add no other step, and do not treat local or CI tests as
prerequisites. Agents never run the deploy from a laptop (psd-dev-standards
08); the local command is a person's break-glass only. No dev environment
(`<dev-host>`, decommissioned 2026-10-13).

## Staff UI rules

The staff app has one user: the Records Officer doing the work. The CIO set these
on 2026-11-23 after an evening of broken, unreachable, and confusing screens.

1. **Plain words.** Name screens, tabs, and buttons the way the officer says them
   out loud ("Requests", "Email", "Deny and close"). No invented terms.
2. **Everything is reachable.** Every staff page is in the menu or linked from a
   page that is. No URL-only screens.
3. **One place per job.** Never two lists of the same thing under different names.
4. **Counts match the rows.** A count on a link or tab equals the rows that page
   shows.
5. **Every row can be acted on.** In a list, every row is selectable or none is.
   Anything held or flagged can be opened and read.
6. **Repeated work is one action.** If the officer does the same thing to many
   rows, there is a bulk action that finishes the job (send and close), not a
   draft step to click through.
7. **Sensible defaults.** Lists open on open items; closed is a filter. Do not ask
   the CIO questions whose answer is obvious.
8. **Use it before calling it done.** Click through the change in a browser
   against production-like data (Postgres, real roles). Passing tests alone are
   not evidence a screen works.

## Evidence a change must carry

- TDD: a failing test first, then the minimal code to pass, for every feature and
  bugfix. Deadline/tolling changes require tests with real WA calendar dates.
- The test suite passes, plus the frontend and `infra/cdk` gates in
  [`docs/development.md`](docs/development.md), and ≥80% patch coverage on added
  lines (`verify-fast.sh --patch-coverage`) — never a project-coverage floor. A
  test you cannot make reliable is quarantined through [`FLAKY.md`](FLAKY.md):
  owner, issue, four-week expiry, never skipped.
- A new or changed staff-UI outcome has its registered capability (rule 10).
- The PR follows `.github/pull_request_template.md`, including the human-handoff
  checks for rules 6 and 7.
- Never read, write, or commit `.env`; secrets live there.

## Where the rest lives

- Calling a deployed instance, not editing code: [`docs/agentic-integration.md`](docs/agentic-integration.md)
- Readiness and accounts still needed: [`docs/phase-2-production-handoffs.md`](docs/phase-2-production-handoffs.md)
- Record locations and custodians — READ before changing registry or triage scope: [`docs/custodian-gap-analysis.md`](docs/custodian-gap-analysis.md)
