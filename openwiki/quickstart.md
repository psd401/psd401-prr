---
type: Overview
title: Quickstart
description: Entry point for the PSD401 Public Records Request system. Summarizes what the system is, the legal constraints (RCW 42.56, FERPA, compliance rules 1-13) that shape code, the reading order, local setup and test commands, the production-only deployment path, and a task-routing map into architecture, domain, workflows, integrations, and operations pages.
tags: [overview, quickstart, psd401, public-records, compliance, routing, entrypoint]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-6766b7a0c14857435d2077c9
    resource: repo://.github/workflows/deploy.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-6c33fa160702f79b0a327022
    resource: repo://apps/api/auth_backends.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-5548c90c5fde3e1724d5e3ea
    resource: repo://apps/append_only.py
  - id: openwiki-source-291c91095c57c25514d2dacd
    resource: repo://apps/audit/models.py
  - id: openwiki-source-285b068f9a0b0da471e35a9c
    resource: repo://apps/configuration/signin.py
  - id: openwiki-source-3e39676975e3cadac586b48c
    resource: repo://apps/records/installments.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-6b8c3ba108225314f8e7be98
    resource: repo://apps/records/release_package.py
  - id: openwiki-source-1eb289ef94aee5ab87d552bc
    resource: repo://apps/records/requester_downloads.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
  - id: openwiki-source-4118108a3dc3b6a1f7b979ce
    resource: repo://config/test_settings.py
  - id: openwiki-source-b79fbbd921df689b4bbdc82f
    resource: repo://docker-compose.yml
  - id: openwiki-source-d77a9b418e99ecc4c3e8e73f
    resource: repo://docs/aws-deploy.md
  - id: openwiki-source-70991026f1538e8215a8789e
    resource: repo://docs/development.md
  - id: openwiki-source-9d3ff5e157e729d55d439c78
    resource: repo://docs/project-status.md
  - id: openwiki-source-048f50fce1853a39ad1f301b
    resource: repo://scripts/verify-fast.sh
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Quickstart

This page is the entry point for the PSD401 Public Records Request (PRR) system. It
tells you what the system is, which legal rules constrain code changes, how to set up
and test locally, how production is deployed, and where to go next for a given task.
It deliberately stays short: each detail lives on the page that owns it.

## What the system is

The PRR system is custom-built request management for Peninsula School District No. 401
(WA). It tracks public records requests from intake through search, review, estimate,
release, and closure. Governing law is **RCW 42.56** (the Washington Public Records Act)
and **FERPA** (student records). Deadline math, exemption handling, and the audit trail
are legal artifacts. They are enforced in the database and by focused tests, not only
described in policy text.

The repository is a Django core (compliance, request state, exemptions, redactions,
intake, Gmail transport, and the audit trail), a React staff workspace, a public intake
front door, Celery workers for scheduled and asynchronous work, and Postgres, Redis, and
object storage behind them. Integrations with Google Workspace and the Avigilon Aware
camera system sit at the edges. The system map:

```mermaid
flowchart LR
  Staff["Staff React app"] --> Django["Django core and DRF API"]
  Public["Public intake form"] --> Django
  Django --> PG[("Postgres 16")]
  Django --> Redis[("Redis")]
  Redis --> Worker["Celery worker and beat"]
  Worker --> PG
  Django --> Store[("Object storage with ClamAV scan")]
  Django --> Google["Google Workspace OIDC, Gmail, Vault"]
  Django --> Aware["Avigilon Aware cameras"]
```

Caption: the main runtime components and their external integrations. The architecture
pages own the detail.

## Legal constraints that shape code

The full text of the rules is in [`docs/compliance-rules.md`](../docs/compliance-rules.md),
and [`AGENTS.md`](../AGENTS.md) carries the one-line index. Rule numbers are stable and are
cited from code, tests, and ADRs, so do not renumber them. The rules exist to keep the
system's legal effects accountable to a named person: deadlines and exemptions must be
traceable, requester-facing statements must be approved by a person where the law
requires one, and personal information must be minimized. Read the rule before changing
any code path it covers:

- **Rule 1:** Django owns compliance and its own transport edges. No external automation
  platform sits in a request or correspondence path.
- **Rule 2:** Status changes go through `apps/records/services.transition()`.
- **Rules 3 and 4:** Every redaction or withholding cites an exemption citation, and the
  audit log and status events are append-only.
- **Rule 5:** Requester personal information is minimized; do not add required intake fields.
- **Rule 6:** Only two requester-facing messages are automated (the day-5 safety-net
  acknowledgment and a non-statutory receipt). Estimate revisions and external-response
  attestations are human-only. System-drafted letters are sent only by a person.
- **Rule 7:** Camera footage is auto-held, never auto-denied. Exclusion and denial stay
  human decisions with a stated reason.
- **Rule 8:** The system registry routes collection. Assignments wait for a person's approval.
- **Rule 9:** `request.description` is never edited after intake.
- **Rule 10:** Every staff-UI outcome has a registered atomic REST primitive, and parity
  never weakens rules 6 or 7.
- **Rule 11:** Every integration fails closed and uses least privilege.
- **Rule 12:** Google group authorization stays keyless and read-only.
- **Rule 13:** A case's matter kind is fixed at intake and decides which law it answers to.

The human-only handoffs exist because an estimate, a denial, or a camera exclusion is a
legal position with a named owner, and the statutory clocks depend on it. An automated
path that makes one of those moves would be a compliance defect even if the code worked.

## Update-safe reading order

Read these in order when you start. Later pages assume the earlier ones.

1. This page, for the map and the rules.
2. [`AGENTS.md`](../AGENTS.md), the rule index, layout notes, and commands.
3. [`docs/compliance-rules.md`](../docs/compliance-rules.md), the full text of rules 1-13.
4. [System architecture overview](architecture/overview.md), for ownership boundaries.
5. [Public records requests](domain/requests.md) and [compliance](domain/compliance.md),
   for the request model and the guards.
6. [Request lifecycle end to end](workflows/request-lifecycle.md), for where automation
   stops and a person acts.
7. The page for your task, from the routing map below.

Configuration has one split to keep in mind. `config/` holds bootstrap settings only:
credentials, identity, infrastructure addresses, and the bootstrap switches. District-tunable
values live in `apps/configuration/` and are read through `runtime.get()`, not
`settings.PRR_*`, and written through `services.set_value()`. See
[configuration](architecture/configuration.md).

## Local setup and test commands

These commands come from [`AGENTS.md`](../AGENTS.md) and
[`docs/development.md`](../docs/development.md). Prerequisites are Docker, `uv` (0.13.1 or
newer), and Bun. Python dependencies come only from the committed `uv.lock`.

```bash
docker compose up -d db redis minio clamav    # local backing services; clamav is needed for intake scanning
uv sync --locked                              # Python deps from uv.lock
(cd frontend && bun install && bun run build) # staff SPA build
uv run python manage.py migrate
uv run python manage.py seed_exemptions       # exemption taxonomy
uv run python manage.py seed_systems          # system registry
PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps --settings=config.test_settings
uv run ruff check . && uv run python scripts/pyright_baseline.py   # lint and typecheck ratchet
uv run celery -A config worker -l info        # separate terminal, for asynchronous work
uv run celery -A config beat -l info          # exactly one beat process per database
bash scripts/verify-fast.sh                   # backend and frontend gates together
bash scripts/verify-fast.sh --full            # adds Postgres and every browser flow
```

- Create local configuration from `.env.example` yourself. Coding agents must never read,
  write, or commit `.env`; secrets live there.
- `PYTHON_DOTENV_DISABLED=1` is not optional locally: `config/settings.py` loads `.env` at
  import, and a populated `.env` can override values the tests assert on.
- Local development needs no Google or AWS access. `DJANGO_DEBUG=true` selects local
  Django-user sign-in, and a production deployment refuses password sign-in. Host-run
  overrides, the MinIO bucket, and local mail behavior are in
  [development](../docs/development.md).
- The Compose file in the repository root is a local developer dependency stack only;
  production runs the separate reviewed deploy overlays described below.
- Tests run on SQLite in memory through `config.test_settings`; the runtime database is
  Postgres 16 and deadline math depends on the America/Los_Angeles timezone. Check a
  database-dependent change against Postgres.
- `verify-fast.sh` runs the backend shards and the frontend by default. `--backend-only`
  skips the frontend, `--full` adds the Postgres and browser suites, and
  `--patch-coverage` enforces the 80% patch-coverage gate on added lines. There is no
  project-wide coverage floor. See [testing and quality gates](operations/testing.md).
- Pass dotted module labels to `manage.py test` while iterating; run the whole `apps`
  suite when a change crosses modules or touches a shared symbol such as
  `services.transition()`, `runtime.get()`, or the capability registry.

## Deployment

Production is the only deployed environment, hosted at `prr.psd401.net`. There is no dev
environment. Production is deployed from GitHub, never from a laptop: merging to `main`
starts the `Deploy` workflow (`.github/workflows/deploy.yml`). That workflow plans the
Terraform root `infra/terraform/prod`, and after a reviewer approves the `prod`
environment it applies any saved infrastructure plan and then runs the release on the
host through a Systems Manager Run Command document, which executes `deploy/release.sh`
for the merged commit. The release builds the application image, takes an application
backup, applies migrations, replaces the containers, and rolls back on a failed
replacement. Do not add steps between merge and that workflow, and do not treat a local
or CI test run as a deploy prerequisite.

The only local Terraform check is validation, not provisioning:

```bash
cd infra/terraform/prod && terraform init -backend=false && terraform validate   # local check only
```

Never apply, import, or deploy from a laptop. Terraform under `infra/terraform/prod/` is
the production AWS provisioning path ([ADR 0005](../docs/decisions/0005-terraform-migration.md)).
Container and Compose layering are in [deployment](operations/deployment.md), and the
hosting stack and release procedure are in [AWS production deployment](operations/aws-deployment.md)
and [`docs/aws-deploy.md`](../docs/aws-deploy.md).

## Task routing

Open the owning page first, then the entry points in code. Each page names its focused
tests.

| Change or intent | Read first | Start in code |
|---|---|---|
| Request status, transitions, closure, merge | [requests](domain/requests.md), [compliance](domain/compliance.md) | `apps/records/services.py` (`transition`) |
| Statutory clock, holidays, day-5 safety net | [compliance](domain/compliance.md), [background jobs](architecture/background-jobs.md) | `apps/records/deadlines.py`, `apps/records/tasks.py` |
| Matter kinds and FERPA intake | [matter kinds](domain/matter-kinds.md) | `apps/records/intake.py`, `apps/records/models.py` |
| Public request form and upload invitations | [public intake](domain/public-intake.md) | `apps/api/resources/requests.py`, `apps/records/intake.py` |
| Work queue and Inbox | [work queue](domain/work-queue.md) | `apps/work_queue/services.py` |
| Case screen and stage rail | [case workspace](domain/case-workspace.md) | `frontend/src/case/CaseWorkspace.tsx` |
| Record review, redaction, batches | [record review and handling](domain/record-review-and-handling.md) | `apps/records/review.py`, `apps/records/redaction_batches.py` |
| Decision batches and trust ladder | [decision batches](domain/decision-batches.md), [trust ladder](domain/trust-ladder.md) | `apps/records/decision_batches.py`, `apps/records/review_batches.py` |
| Advisory AI and its evaluation | [advisory AI](domain/advisory-ai.md), [advisory evaluation](domain/advisory-evaluation.md) | `apps/records/advisory_ai.py`, `apps/records/evaluation.py` |
| Collection, Vault counts, systems registry | [collection and Vault](domain/collection-and-vault.md) | `apps/records/vault_counts.py`, `apps/records/vault_collections.py` |
| Footage holds, widening, exclusion, release | [footage](domain/footage.md) | `apps/records/triage.py` |
| Estimates and fees | [estimates](domain/estimates.md), [fees and deposits](domain/fees-and-deposits.md) | `apps/records/estimates.py`, `apps/records/fees.py` |
| Installments and release packages | [installments and release](domain/installments-and-release.md) | `apps/records/installments.py`, `apps/records/release_package.py` |
| Requester correspondence and Gmail transport | [correspondence](domain/correspondence.md), [message templates](domain/message-templates.md) | `apps/correspondence/services.py`, `apps/correspondence/gmail_sync.py` |
| Configuration and district switches | [configuration](architecture/configuration.md) | `apps/configuration/registry.py`, `apps/configuration/runtime.py` |
| Staff sign-in and group roles | [Google identity](architecture/google-identity.md) | `apps/api/oidc.py`, `apps/api/identity.py` |
| Service identities and personal tokens | [integration identities](architecture/integration-identities.md), [personal access tokens](architecture/personal-access-tokens.md) | `apps/records/service_identities.py`, `apps/api/access_tokens.py` |
| GUI and agent parity | [agent parity](architecture/agent-parity.md) | `apps/api/capabilities.py`, `apps/api/handoffs.py` |
| Staff screens and API client | [staff frontend](architecture/staff-frontend.md) | `frontend/src/App.tsx`, `frontend/src/nav.ts` |
| Uploads, quarantine, malware scan | [object storage and scanning](architecture/object-storage-and-scanning.md) | `apps/records/storage.py` |
| Celery schedule and watchdogs | [background jobs](architecture/background-jobs.md) | `config/celery.py` |
| MCP tools | [MCP](integrations/mcp.md) | `integrations/mcp/tools.py`, `integrations/mcp/hosted.py` |
| Staff command-line client | [CLI](integrations/cli.md) | `integrations/cli/` |
| Compose, container startup | [deployment](operations/deployment.md) | `docker-compose.yml`, `docker/entrypoint.sh` |
| Production infrastructure and release | [AWS production deployment](operations/aws-deployment.md) | `infra/terraform/prod/`, `.github/workflows/deploy.yml`, `deploy/release.sh` |
| Backups and restore | [backups](operations/backups.md) | `infra/aws/run-app-backup.sh` |
| Operator management commands | [operator commands](operations/operator-commands.md) | `apps/*/management/commands/` |
| Test lanes and quality gates | [testing and quality gates](operations/testing.md) | `scripts/verify-fast.sh`, `.github/workflows/ci.yml` |
| Adding a new staff outcome | [adding a staff capability](workflows/adding-a-staff-capability.md) | `apps/api/capabilities.py` |

## Map of the wiki

Routes by section. Start with the architecture overview, then go to the section that owns
your change.

**Architecture**

- [System architecture overview](architecture/overview.md): the Django core, staff app,
  intake, workers, storage, and integrations, and their boundaries.
- [Staff web application](architecture/staff-frontend.md): React routes, pages, and API calls.
- [Staff UI and agent capability parity](architecture/agent-parity.md): why each outcome
  needs a registered REST primitive.
- [Background jobs and scheduling](architecture/background-jobs.md): Celery queues, beat
  schedule, leases, and heartbeats.
- [Configuration and runtime settings](architecture/configuration.md): bootstrap settings
  versus district-tunable values.
- [Google Workspace identity](architecture/google-identity.md): staff OIDC and keyless group lookup.
- [Integration identities](architecture/integration-identities.md): least-privilege service identities.
- [Personal and service API tokens](architecture/personal-access-tokens.md): attributed tokens.
- [Object storage, uploads, and scanning](architecture/object-storage-and-scanning.md):
  scan-gated files and downloads.

**Domain**

- [Public records requests](domain/requests.md): the request aggregate, status model, and merge rules.
- [Compliance rules and legal guards](domain/compliance.md): the rule set and where the guards live.
- [Matter kinds](domain/matter-kinds.md): why a case's kind decides its law.
- [Public intake and upload invitations](domain/public-intake.md): the anonymous write-only
  request form, email intake, and staff upload invitations.
- [Case workspace](domain/case-workspace.md) and [work queue](domain/work-queue.md): the
  per-request screen and the ownership projection.
- [Record review and handling](domain/record-review-and-handling.md) and
  [decision batches](domain/decision-batches.md): review, redaction, and human approval.
- [Trust ladder](domain/trust-ladder.md), [advisory AI](domain/advisory-ai.md),
  [advisory evaluation](domain/advisory-evaluation.md), and
  [knowledge pack](domain/knowledge-pack.md): bounded automation and its context.
- [Collection and Vault counts](domain/collection-and-vault.md) and
  [footage](domain/footage.md): collection routing and camera preservation.
- [Estimates](domain/estimates.md), [fees and deposits](domain/fees-and-deposits.md),
  and [installments and release](domain/installments-and-release.md): time, money, and release.
- [Requester correspondence](domain/correspondence.md) and
  [message templates](domain/message-templates.md): requester mail and governed wording.

**Workflows**

- [Request lifecycle end to end](workflows/request-lifecycle.md): intake to closure, with
  the human stops.
- [Adding a staff capability](workflows/adding-a-staff-capability.md): the change path
  for new staff-UI outcomes.

**Integrations**

- [MCP integration](integrations/mcp.md): the shared stdio server and the hosted tools.
- [Command-line integration](integrations/cli.md): the token-authenticated `prr` client.

**Operations**

- [AWS production deployment](operations/aws-deployment.md): the Terraform-managed stack and its release path.
- [Container deployment and Compose](operations/deployment.md): images, overlays, and the release script.
- [Backups and restore](operations/backups.md): recovery layers and restore checks.
- [Operator management commands](operations/operator-commands.md): seeding, provisioning, and recovery commands.
- [Testing and quality gates](operations/testing.md): test lanes, CI gates, and quarantine.

## Current status and verification gaps

Phase 2 application workflows are implemented in the repository: public, email, and staff
intake; integrity-checked storage; Vault ingest; human review and redaction; exemption
logs and installment release; fees; JLARC reporting; migration tooling; advisory-only AI;
and human-only no-records closure. The repository being complete does not make the system
production-ready. District credentials, counsel and records-officer approvals,
representative-data rehearsals, backup and restore validation, and cutover remain
governed operational handoffs. The handoff checklist that `AGENTS.md` and
`docs/development.md` name is not present in this checkout, so confirm each readiness item
with the project team rather than inferring it from the code.

[`docs/project-status.md`](../docs/project-status.md) is a dated point-in-time ledger of the
2026-07-01 kickoff items, not a current status page. The current gate is
`bash scripts/verify-fast.sh --full`.

Open gap to check before relying on the FERPA path: the identity verification record for a
`ferpa_parent` matter is written and exposed through the request API, but the installment,
release package, and requester download code does not read it yet. Treat the
`ferpa_parent` disclosure gate as not enforced there. See
[matter kinds](domain/matter-kinds.md) and
[installments and release](domain/installments-and-release.md).
