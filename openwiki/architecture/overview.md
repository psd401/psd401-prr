---
type: Architecture
title: System Overview and Layout
description: Architecture map of the PSD401 Public Records Request system - the Django/DRF backend, React staff workspace, hosted MCP and CLI integrations, Celery workers, and Postgres, Redis, and object storage - with the owned-system boundaries, the config/ versus apps/configuration split, and the compliance architecture rules that bind them.
tags: [architecture, overview, django, drf, react, celery, postgres, redis, object-storage, repository-layout]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-07T08:18:29.136Z
sources:
  - id: openwiki-source-164e2da859b5277df81c7d94
    resource: repo://.github/workflows/ci.yml
  - id: openwiki-source-a78ed9464e29957910295121
    resource: repo://apps/api/urls.py
  - id: openwiki-source-5548c90c5fde3e1724d5e3ea
    resource: repo://apps/append_only.py
  - id: openwiki-source-291c91095c57c25514d2dacd
    resource: repo://apps/audit/models.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-81ec69d3e1e6ed250a3faddf
    resource: repo://apps/configuration/runtime.py
  - id: openwiki-source-61576f862b5b74c070832d02
    resource: repo://apps/configuration/services.py
  - id: openwiki-source-a9b519e6225fa6a8b75ec5fb
    resource: repo://apps/integrations/vault/client.py
  - id: openwiki-source-c088ae5f8a5c945721124905
    resource: repo://apps/records/deadlines.py
  - id: openwiki-source-7716873e88a2e82da0a2d09f
    resource: repo://apps/records/public_tokens.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-d5b4aa3a00fc56d9964fb9c0
    resource: repo://apps/records/storage.py
  - id: openwiki-source-3766cf143dbf24c541119a5c
    resource: repo://apps/work_queue/models.py
  - id: openwiki-source-291fd91742723172388ccd08
    resource: repo://config/asgi.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
  - id: openwiki-source-bf9bac7e12a1563c1167efb6
    resource: repo://config/postgres_test_settings.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
  - id: openwiki-source-4118108a3dc3b6a1f7b979ce
    resource: repo://config/test_settings.py
  - id: openwiki-source-3f6d7888367d0b97e2d99251
    resource: repo://config/urls.py
  - id: openwiki-source-ae64f62c7d6c0748a465f0e3
    resource: repo://docker-compose.minio.yml
  - id: openwiki-source-b79fbbd921df689b4bbdc82f
    resource: repo://docker-compose.yml
  - id: openwiki-source-115b2dad781e2a2c5b5a980d
    resource: repo://docs/architecture.md
  - id: openwiki-source-dcaf88e74f4edde4b525f0b9
    resource: repo://docs/compliance-rules.md
  - id: openwiki-source-454c9bcdde0b77b35e0fc994
    resource: repo://frontend/src/App.tsx
  - id: openwiki-source-a66ef17a20ad1f89bfa9db10
    resource: repo://integrations/mcp/hosted.py
generated: { by: "openwiki/0.9.0", at: "2026-12-07T08:18:29.136Z" }
---

# System Overview and Layout

The PSD401 Public Records Request (PRR) system manages Washington Public Records
Act requests (RCW 42.56) and the student-records requests governed by FERPA for
Peninsula School District 401. It is one Django backend with several front doors:
an anonymous public intake form, a React staff workspace, hosted and standalone
MCP servers for agents, and a token-authenticated CLI. Compliance logic lives in
Django. The frontend and the agent surfaces render and call; they do not decide.

The authoritative layout for the repository is section 10 of
[`docs/architecture.md`](../../docs/architecture.md). This page restates that
layout as an architecture map and checks it against `apps/` and `config/`.

## Architecture map

```mermaid
flowchart TD
    Public["Public intake at /request"]
    Staff["Staff workspace React SPA"]
    Agents["Hosted MCP and CLI clients"]
    API["Django and DRF staff API apps/api"]
    Domain["Records services and deadline engine apps/records"]
    Corr["Correspondence apps/correspondence"]
    WQ["Work queue apps/work_queue"]
    Cfg["Configuration store apps/configuration"]
    Audit["Audit log apps/audit"]
    Integ["Integration clients apps/integrations"]
    Worker["Celery worker and beat"]
    PG["PostgreSQL 16"]
    Redis["Redis broker"]
    Obj["Object storage S3 or MinIO"]
    Google["Google Workspace Gmail and Vault"]
    Public --> API
    Staff --> API
    Agents --> API
    API --> Domain
    API --> Corr
    Domain --> WQ
    Domain --> Cfg
    Domain --> Audit
    Corr --> Audit
    Corr --> Integ
    Integ --> Google
    Worker --> Domain
    Worker --> Corr
    Worker --> Redis
    API --> PG
    Domain --> PG
    Domain --> Obj
```

The diagram shows ownership and call direction. Public intake, the staff SPA,
and agents all enter through the same Django application; background work runs
in Celery workers that call the same domain services.

## Owned systems

The repository is organized into the owned systems below. Each owns its own
state and rules; a change that crosses a boundary should go through the owner's
service layer.

| Owned system | Location | What it owns |
|--------------|----------|--------------|
| records | `apps/records/` | The request domain: `models.py`, the lifecycle in `services.py` (`transition()`), the RCW 42.56.520 business-day engine in `deadlines.py`, triage, Vault collection and ingest, review, redaction, production, installments, and the advisory AI proposals. Public intake is implemented here (`public_views.py`, `public_urls.py`, `intake.py`). |
| api | `apps/api/` | The staff REST API under `/api/staff/`, session and personal-token authentication, sign-in routes, SPA serving, and the machine-readable capability contract in `capabilities.py`. |
| audit | `apps/audit/` | The `AuditLog` model and the `audit()` helper, built on the append-only mixin in `apps/append_only.py`. |
| configuration | `apps/configuration/` | The district-managed settings store: the typed registry, the single read path `runtime.get()`, and the audited write path `services.set_value()`. See [configuration](configuration.md). |
| correspondence | `apps/correspondence/` | Requester correspondence: rendered letters, lease-controlled delivery jobs, the Gmail send and inbound poll tasks, MIME parsing, attachment scanning, and inbound matching. See [correspondence](../domain/correspondence.md). |
| integrations | `apps/integrations/` (`gmail`, `vault`, `avigilon`) and top-level `integrations/` (`mcp`, `cli`) | Narrow clients for Gmail, Google Vault, and Avigilon Alta, plus the MCP facades and the CLI over the staff REST API. |
| work_queue | `apps/work_queue/` | Who owns the next action on a case and the Inbox. It is kept separate from legal status. See [work queue](../domain/work-queue.md). |
| frontend | `frontend/` | The React 19, TypeScript, and Vite staff workspace. It mirrors server rules for display only; compliance logic stays in Django. See [staff frontend](staff-frontend.md). |

Shared helpers sit outside the owned apps: `apps/append_only.py` provides the
append-only model mixin used by audit and status rows, and `apps/secure_files.py`
holds the shared object-store client.

## Config versus configuration

Two places hold settings, and they do different jobs.

- **`config/`** holds credentials, identity, infrastructure addresses, and the
  bootstrap seed switches. `config/settings.py` reads secrets from the
  environment, and on the deployed host `config/runtime_secrets.py` reads the
  signing and settings-store keys from AWS Secrets Manager before any other
  setting is read. The `PRR_*` switches still in `settings.py` are one-time
  seeds: the settings store imports them on first start and then ignores them.
  `config/celery.py` holds the beat schedule, and `config/urls.py` and
  `config/asgi.py` hold routing and ASGI composition.
- **`apps/configuration/`** holds every district-tunable value: on/off switches,
  limits, rates, timeouts, domain and address lists, and the advisory model. A
  registered key is read through `runtime.get(key)`, never through
  `settings.PRR_*` and never through a module-level constant or a default
  argument, because those are evaluated once at import. A value saved through
  `services.set_value()` takes effect in web, worker, and beat without a
  restart. Bounds are enforced when an Application Admin saves the value, not by
  raising at process start.

`services.set_value()` is the only write path. It re-verifies that the actor is
an Application Admin inside the write, requires a substantive reason, rejects
secret-typed keys (which have their own write-only path), and appends to the
setting history and the audit log.

## Entrypoints

- **Public intake.** `POST /api/public/requests/` (wired by `config/urls.py`
  through `apps/records/public_urls.py`) is the only anonymous application
  operation. It is write-only and returns a request number, not a record. The
  submission is handled by `submit_intake` in `apps/records/intake.py`.
- **Staff API.** `config/urls.py` mounts `apps/api/urls.py` under
  `/api/staff/`. A `DefaultRouter` auto-discovers every module in
  `apps/api/resources/`, and each module exposes `register()`. Both sign-in
  doors (local session and Google OIDC) are always routed; each refuses unless
  the settings store says it is the mode in use, so a sign-in change does not
  require a redeploy.
- **Staff SPA.** `frontend/src/App.tsx` defines the routes. `/request` and
  `/request/submitted` serve the public form and receipt; every other path falls
  through to the guarded staff application. The configuration screens live under
  `configuration/`, including `configuration/identity`.
- **ASGI.** `config/asgi.py` composes Django with the hosted streamable HTTP MCP
  endpoint at `/mcp`. The Starlette lifespan owns the MCP session manager, so
  mounted app lifespans do not run.
- **Background work.** `config/celery.py` defines the beat schedule. Examples:
  the deadline watchdog runs hourly, Vault export polling every ten minutes,
  inbound Gmail polling every minute, and the correspondence delivery and
  attachment-recovery sweeps every minute. The mechanisms are described in
  [background jobs](background-jobs.md).

## Request status control flow

Status changes are a single-door operation. Rule 2 names
`apps/records/services.transition()` as the only path, and the service enforces
the preconditions that depend on other systems.

```mermaid
sequenceDiagram
    participant Caller as Staff or agent
    participant View as API view
    participant Svc as records transition
    participant DB as PostgreSQL
    participant Corr as Correspondence delivery check
    Caller->>View: request a status change
    View->>Svc: transition with actor and note
    Svc->>DB: lock the request row
    Svc->>Corr: confirm delivery for correspondence-driven status
    Svc->>DB: set status and write StatusEvent and audit row
    Svc-->>View: updated request
```

Caption: a status change locks the request, confirms any correspondence it depends
on, and records the event in the same transaction.

Inside `transition()` (`apps/records/services.py`, around line 628) the function
is `transaction.atomic` and selects the request row `FOR UPDATE`. It refuses to
leave a closed status. It requires a confirmed correspondence delivery for
statuses that are driven by correspondence, and it checks terminal closures
through their own branch; the one closure without a human actor is the system
auto-close of a non-request case. A
separate reopen function in the same module is the only other code that assigns
`status`, and it applies only to requests already closed. Lifecycle values and
their transition rules are described in [requests](../domain/requests.md).

## Correspondence and external transport

Gmail is a mailbox transport, not a workflow engine. Rule 1 places Gmail send
and poll inside Django's own Celery work, and no external automation platform
sits in a request or requester-correspondence path. Django renders the message,
holds the lease, reserves raw storage, parses MIME, scans attachments, matches
conversations, and writes the audit row. Gmail carries bytes in and out.

Rule 6 limits automated requester-facing messages to two paths: the day-5
safety-net acknowledgment, which is the only automated statutory response, and
a non-statutory submission receipt that cannot change status or satisfy the
deadline. Scope-clarification and interpretation-and-estimate letters may be
drafted by the system, but only a Records Officer approves and sends them.

Inbound raw messages and attachments are staged before any external write. A
durable reservation records the generated key, byte count, and digest; each
upload is a single bounded `PutObject`; and the processing lease is committed
before each storage call. A recovery sweep removes only unadopted staging
objects after a grace period and a database cross-check, and adopted raw
messages are kept as evidence. The full storage contract is in
[object storage and scanning](object-storage-and-scanning.md).

## Identity and access

- **Staff sign-in.** In production, staff sign in with Google OIDC using PKCE
  (`OIDC_USE_PKCE` in `config/settings.py`). Local development uses Django
  session authentication. Workspace groups map to the Records Officer, Intake
  Clerk, Department Liaison, Reviewer, and Application Admin roles through
  audited runtime configuration. See [Google identity](google-identity.md).
- **Group lookups.** Rule 12 keeps Google access keyless and read-only.
  Application code performs named-user direct membership lookups against the
  configured groups. There is no Admin SDK directory client and no Google Drive
  API client in `apps/`; Drive and Chat content is reached only through Vault
  exports.
- **Agents and scripts.** Personal access tokens (`apps/api/access_tokens.py`)
  attribute each call to a staff member. The standalone MCP client uses a
  separate nonstaff identity that is read-only. Hosted MCP exposes a small set of
  attributed draft and proposal tools; none approves, queues, or sends anything.
  See [personal access tokens](personal-access-tokens.md) and
  [integration identities](integration-identities.md).
- **Anonymous surface.** Rule 11 allows exactly one anonymous application
  operation, `POST /api/public/requests/`. Every other business or data API
  requires an explicit identity, and each integration fails closed.

## Data stores

| Store | Role | Where it is defined |
|-------|------|---------------------|
| PostgreSQL 16 | Primary database: request state, audit and status rows, configuration rows, and correspondence. Full-text search and JSONB are used. | `docker-compose.yml`, `config/settings.py`, and the CI service image |
| Redis 8 | Celery broker for the worker and beat processes. | `docker-compose.yml` |
| S3 in production, MinIO locally | Opaque record, production, exemption-log, Vault export, and derivative objects. Keys are generated under allowed prefixes such as `records/`, `productions/`, and `vault-exports/`, and stored bytes are checked against recorded digests (`ObjectIntegrityError`). | `apps/records/storage.py`, `infra/cdk`, `docker-compose.minio.yml` |
| ClamAV | Scans uploaded and inbound attachments before they are downloadable. | `docker-compose.yml` |

Production runs on one EC2 host defined in `infra/cdk` (TypeScript CDK). The
deployment shape is in [deployment](../operations/deployment.md) and
[AWS deployment](../operations/aws-deployment.md).

## Time and deadline math

`config/settings.py` sets `TIME_ZONE = "America/Los_Angeles"`, and Celery uses
the same zone. Datetimes are stored as UTC-aware values. Close of business, the
calendar day, and the business-day count are wall-clock concepts in Pacific
time, so `apps/records/deadlines.py` converts with `localtime()` before it reads
an hour or a date. The five-business-day RCW 42.56.520 window starts the day
after receipt, excludes weekends and state and district holidays, and a
request received after close of business is treated as received the next
business day. Anyone changing deadline code should read that module's docstring
first. Deadline rules are in [compliance](../domain/compliance.md).

## Architecture rules

The thirteen compliance rules are indexed in `AGENTS.md` and written in full in
[`docs/compliance-rules.md`](../../docs/compliance-rules.md). Rule numbers are
stable and must not be renumbered. The rules that shape this architecture are:

- **Rule 1.** Django owns compliance and its own transport edges: deadline math,
  request state, exemptions, redactions, public intake, Gmail send and poll, and
  the audit trail. No external automation platform sits in a request or
  requester-correspondence path.
- **Rule 2.** Status changes go only through `apps/records/services.transition()`.
  `PublicRecordsRequest.status` is never set directly; the service writes the
  StatusEvent, handles clarification tolling, and audit-logs the change.
- **Rule 4.** `AuditLog` and `StatusEvent` have no update or delete code paths.
- **Rule 6.** Automated requester-facing messages are limited to the two paths
  above. Estimate revisions require a named human.
- **Rule 10.** Every staff-UI outcome has a registered capability with a human
  handoff where the rules require one (`apps/api/capabilities.py`).
- **Rule 11.** Every integration fails closed and uses least privilege. Hosted
  MCP's gated tools use attributed personal tokens, never the shared nonstaff
  identity.
- **Rule 12.** Google group authorization stays keyless and read-only.
- **Rule 13.** A case's matter kind (`public_records`, `litigation_discovery`,
  or `ferpa_parent`) decides which law governs it, and therefore its clock,
  letters, and intake restrictions. See [matter kinds](../domain/matter-kinds.md).

## Testing and runtime parity

- **Default suite.** `config/test_settings.py` runs the suite on SQLite in
  memory with eager Celery, a locmem cache whose TTL is set to zero so each
  test reads the store, and a fast password hasher. SQLite does not exercise
  row locks or database uniqueness under concurrency.
- **Race tests on PostgreSQL.** `config/postgres_test_settings.py` requires an
  explicit `PRR_POSTGRES_TEST_DATABASE_URL` and is the settings module for real
  row-lock and uniqueness race tests.
- **Runtime.** The deployed application runs on PostgreSQL 16, and CI runs its
  tests against `postgres:16`. Deadline and transition behavior should be checked
  against Postgres when a change touches locking or the Pacific-time boundary.

Focused tests that guard these boundaries include
`apps/records/tests/test_services.py` (the transition path),
`apps/records/tests/test_deadlines.py` (business-day and timezone math),
`apps/records/tests/test_admin.py` (the admin surface's status and append-only
guards), and `apps/api/tests/test_agent_capabilities.py` (the parity contract).

## Extension points

- **New status or transition rule.** Change the lifecycle in
  `apps/records/services.py` and its tests; never assign `status` elsewhere.
- **New district-tunable value.** Add a typed entry to
  `apps/configuration/registry.py` with its bounds and consequence text, read it
  with `runtime.get()`, and add a cross-setting check to `prerequisites.py` if
  it depends on another setting.
- **New bootstrap credential or identity setting.** Add it to `config/` only
  when it is a credential, identity, or infrastructure address.
- **New staff outcome.** Register it in `apps/api/capabilities.py` and give it a
  human handoff if the outcome is human-only (rule 10).
- **New periodic job.** Add it to the beat schedule in `config/celery.py` and
  keep it idempotent; see [background jobs](background-jobs.md).
- **New integration.** Add a narrow client under `apps/integrations/`, keep its
  credentials out of `settings.py`, and fail closed (rule 11).

## Related pages

- [Agent parity](agent-parity.md) - the capability contract and human handoffs
- [Background jobs](background-jobs.md) - the Celery beat schedule and watchdogs
- [Configuration](configuration.md) - the district-managed settings store
- [Staff frontend](staff-frontend.md) - routes, guards, and the API client
- [Google identity](google-identity.md) - Workspace SSO and role mapping
- [Compliance](../domain/compliance.md) - deadline engine and enforced rules
- [Requests](../domain/requests.md) - request lifecycle and transitions
- [Correspondence](../domain/correspondence.md) - requester correspondence and Gmail transport
- [MCP](../integrations/mcp.md) and [CLI](../integrations/cli.md) - agent and command-line surfaces
