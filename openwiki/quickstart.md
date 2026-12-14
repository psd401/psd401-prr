---
type: Overview
title: PSD401 Public Records Request System
description: Entrypoint and task router for the PSD401 PRR knowledge base. Gives setup, test, and deploy commands, a routing table from common change tasks to the owning pages (request lifecycle, compliance rules, matter kinds, work queue, Vault collection, correspondence, configuration, identity, agent parity, MCP, and operations), and the list of every architecture, domain, integration, and operations page.
tags: [overview, psd401, public-records, compliance, routing, entrypoint]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-14T08:21:12.744Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-3e39676975e3cadac586b48c
    resource: repo://apps/records/installments.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
  - id: openwiki-source-4118108a3dc3b6a1f7b979ce
    resource: repo://config/test_settings.py
  - id: openwiki-source-b79fbbd921df689b4bbdc82f
    resource: repo://docker-compose.yml
  - id: openwiki-source-70991026f1538e8215a8789e
    resource: repo://docs/development.md
  - id: openwiki-source-9d3ff5e157e729d55d439c78
    resource: repo://docs/project-status.md
  - id: openwiki-source-e2fbade91419226c970833fb
    resource: repo://infra/cdk/lib/app.ts
  - id: openwiki-source-048f50fce1853a39ad1f301b
    resource: repo://scripts/verify-fast.sh
generated: { by: "openwiki/0.9.0", at: "2026-12-14T08:21:12.744Z" }
---

# PSD401 Public Records Request System

Custom-built Public Records Act request management for Peninsula School District
No. 401 (WA). Governing law: **RCW 42.56** and **FERPA**. Compliance is the product:
deadline math, exemption handling, and the audit trail are legal artifacts, enforced
at the database level and by focused tests. Start with the
[architecture overview](architecture/overview.md) for the system map and ownership
boundaries.

## Current status

Phase 2 workflows are implemented in the repository. What remains is operational
(district credentials, approvals, rehearsals, and cutover), tracked in a handoff
document outside this wiki. [`docs/project-status.md`](../docs/project-status.md) is a
dated ledger, not a current status page. The current validation gate is
`bash scripts/verify-fast.sh --full`; see [testing and quality gates](operations/testing.md).

## Quick start

These commands are taken from [`AGENTS.md`](../AGENTS.md) and
[`docs/development.md`](../docs/development.md).

```bash
docker compose up -d db redis minio          # backing services (add clamav for intake scanning)
uv sync --locked                             # Python deps from uv.lock
PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps --settings=config.test_settings
uv run ruff check . && uv run python scripts/pyright_baseline.py   # lint and typecheck ratchet
uv run celery -A config worker -l info       # separate terminal, for async work
uv run celery -A config beat -l info         # exactly one beat process per database
bash scripts/verify-fast.sh                  # backend and frontend gates together
```

- Create local configuration from `.env.example` yourself. Coding agents must never
  read, write, or commit `.env`.
- Local development needs no Google or AWS access. Local setup, host overrides, and
  local sign-in are in [development](../docs/development.md) and
  [deployment](operations/deployment.md).
- `verify-fast.sh` runs the backend shards and the frontend by default, `--backend-only`
  skips the frontend, `--full` adds Postgres and browser suites, and `--patch-coverage`
  enforces the 80% patch-coverage gate. See [testing and quality gates](operations/testing.md).

## Deployment

Production is the only deployed environment (`prr.psd401.net`); there is no dev
environment. After a change merges to `main`, the single CDK command documented in
[AWS production deployment](operations/aws-deployment.md) is the whole release path:

```bash
cd infra/cdk && bunx cdk deploy psd401-prr-prod --require-approval never --profile <production profile>
```

Do not add steps between merge and that command, and do not treat local or CI test
runs as deploy prerequisites. Container and Compose layering are described in
[deployment](operations/deployment.md).

## Task routing

Find the change you are making, open the owning page first, then the entry points.
Each page names its own focused tests. The most-used tests are labelled with their
module path. Pass dotted module labels to `manage.py test`, not the whole `apps`
suite, unless the change crosses modules.

| Change area or intent | Read first | Start in code | Focused test |
|---|---|---|---|
| Request status, transitions, closure, reopen, merge | [requests](domain/requests.md), [compliance](domain/compliance.md) | `apps/records/services.py` (`transition`), `apps/api/resources/requests.py` | `apps/records/tests/test_services.py`, `apps/api/tests/test_requests.py` |
| Statutory clock, holidays, tolling | [compliance](domain/compliance.md) | `apps/records/deadlines.py`, `apps/records/tasks.py` | `apps/records/tests/test_deadlines.py` (real WA dates) |
| Initial-response plan and day-5 safety net | [initial response](domain/initial-response.md) | `apps/api/resources/requests.py`, `apps/records/tasks.py` | `apps/api/tests/test_requests.py` |
| Matter kinds and FERPA intake rules | [matter kinds](domain/matter-kinds.md) | `apps/records/models.py` (`MatterKind`), `apps/records/intake.py` | `apps/records/tests/test_matter_kinds.py` |
| Public intake, form tokens, rate limits | [requests](domain/requests.md) | `apps/records/public_views.py`, `apps/records/throttles.py` | `apps/records/tests/test_public_intake.py` |
| Work queue and Inbox ownership | [work queue](domain/work-queue.md) | `apps/work_queue/services.py`, `apps/api/resources/work_items.py` | `apps/work_queue/tests/test_domain.py` |
| Case screen, stage rail, notes, time entries | [case workspace](domain/case-workspace.md) | `apps/records/stages.py`, `frontend/src/case/CaseWorkspace.tsx` | `apps/records/tests/test_case_stages.py` |
| Record review, redaction, handling paths | [record review and handling](domain/record-review-and-handling.md) | `apps/records/review.py`, `apps/records/handling.py` | `apps/records/tests/test_record_review.py` |
| Record email facts and review tags | [record facts and tags](domain/record-facts-and-tags.md) | `apps/records/email_metadata.py`, `apps/records/record_tags.py` | `apps/records/tests/test_review_throughput.py` |
| Decision batches (agent proposal, person approves) | [decision batches](domain/decision-batches.md) | `apps/records/decision_batches.py` | `apps/records/tests/test_decision_batches.py` |
| Trust ladder: sampled batch approval, automatic intake closure | [trust ladder](domain/trust-ladder.md) | `apps/records/review_batches.py`, `apps/records/intake_trust.py` | `apps/records/tests/test_review_batches.py` |
| Advisory AI proposals and first-pass review | [advisory AI](domain/advisory-ai.md) | `apps/records/advisory_ai.py` | `apps/records/tests/test_advisory_ai.py` |
| Advisory model scoring | [advisory evaluation](domain/advisory-evaluation.md) | `apps/records/evaluation.py` | `apps/records/tests/test_evaluation.py` |
| District knowledge pack | [knowledge pack](domain/knowledge-pack.md) | `apps/api/resources/knowledge.py` | `apps/api/tests/test_knowledge_pack.py` |
| Collection, Vault counts, holds, exports | [collection and Vault](domain/collection-and-vault.md) | `apps/records/vault_counts.py`, `apps/records/vault_collections.py` | `apps/records/tests/test_vault_counts.py` |
| Footage holds, widening, exclusion, release | [footage](domain/footage.md) | `apps/records/triage.py`, `apps/api/resources/preservations.py` | `apps/api/tests/test_preservations.py` |
| Estimates and the interpretation letter | [estimates](domain/estimates.md) | `apps/records/estimates.py` | `apps/records/tests/test_estimates.py` |
| Fees, deposits, unpaid-fee watchdog | [fees and deposits](domain/fees-and-deposits.md) | `apps/records/fees.py` | `apps/records/tests/test_fees.py` |
| Installments, package build, release, exemption log | [installments and release](domain/installments-and-release.md) | `apps/records/installments.py`, `apps/records/release_package.py` | `apps/records/tests/test_installment_lifecycle.py` |
| Requester correspondence, Gmail transport, delivery | [correspondence](domain/correspondence.md) | `apps/correspondence/services.py`, `apps/correspondence/gmail_sync.py` | `apps/correspondence/tests/test_services.py`, `apps/correspondence/tests/test_internal_gmail_poller.py` |
| Versioned requester message templates | [message templates](domain/message-templates.md) | `apps/correspondence/automatic_templates.py`, `templates/correspondence/` | `apps/correspondence/tests/test_automatic_message_templates.py` |
| Exemption citations | [compliance](domain/compliance.md) | `apps/api/resources/exemptions.py`, `apps/records/models.py` (`ExemptionCitation`) | `apps/api/tests/test_exemptions.py` |
| Audit log | [compliance](domain/compliance.md) | `apps/audit/models.py`, `apps/api/resources/audit.py` | `apps/api/tests/test_audit.py` |
| JLARC annual worksheet | [JLARC reporting](domain/jlarc-reporting.md) | `apps/records/jlarc.py` | `apps/records/tests/test_jlarc.py` |
| NextRequest import and cutover | [NextRequest migration](domain/nextrequest-migration.md) | `apps/records/nextrequest_migration.py` | `apps/records/tests/test_nextrequest_migration.py` |
| District settings and switches | [configuration](architecture/configuration.md) | `apps/configuration/registry.py`, `runtime.py`, `services.py` | `apps/configuration/tests/test_settings_store.py` |
| Google sign-in, group roles, role revalidation | [Google identity](architecture/google-identity.md) | `apps/api/oidc.py`, `apps/api/identity.py` | `apps/api/tests/test_staff_identity.py` |
| Service identities and integration principals | [integration identities](architecture/integration-identities.md) | `apps/records/service_identities.py` | `apps/api/tests/test_integration_identities.py` |
| Personal access tokens | [personal access tokens](architecture/personal-access-tokens.md) | `apps/api/access_tokens.py`, `apps/api/authentication.py` | `apps/api/tests/test_personal_api_tokens.py` |
| GUI and agent parity, capability catalog | [agent parity](architecture/agent-parity.md) | `apps/api/capabilities.py`, `apps/api/handoffs.py` | `apps/api/tests/test_agent_capabilities.py` |
| Staff screens, routes, navigation, API client | [staff frontend](architecture/staff-frontend.md) | `frontend/src/App.tsx`, `frontend/src/nav.ts`, `frontend/src/api/client.ts` | `frontend/src/nav.test.ts` |
| Hosted and stdio MCP tools | [MCP](integrations/mcp.md) | `integrations/mcp/tools.py`, `integrations/mcp/hosted.py` | `apps/api/tests/test_mcp_client.py`, `apps/api/tests/test_mcp_tool_contract.py` |
| Staff command-line client | [staff CLI](integrations/cli.md) | `integrations/cli/prr.py` | `apps/api/tests/test_cli_client.py` |
| Object storage, quarantine, malware scan | [object storage and scanning](architecture/object-storage-and-scanning.md) | `apps/secure_files.py`, `apps/records/storage.py` | `apps/records/tests/test_record_storage.py` |
| Celery beat schedule, watchdogs, staff alerts | [background jobs](architecture/background-jobs.md) | `config/celery.py`, `apps/records/tasks.py` | `apps/correspondence/tests/test_internal_gmail_poller.py` |
| Compose files, container startup, TLS front end | [deployment](operations/deployment.md) | `docker-compose.yml`, `docker/entrypoint.sh` | `apps/api/tests/test_deployment_settings.py` |
| Production CDK stack and release | [AWS production deployment](operations/aws-deployment.md) | `infra/cdk/bin/prr.ts`, `infra/cdk/lib/prr-hosting-stack.ts` | `cd infra/cdk && bun test test/prr-hosting-stack.test.ts` |
| Backups and restore | [backups](operations/backups.md) | `infra/aws/run-app-backup.sh` | `apps/api/tests/test_backup_system.py` |
| Operator management commands | [operator commands](operations/operator-commands.md) | `apps/*/management/commands/` | `apps/correspondence/tests/test_operations.py`, `apps/records/tests/test_systems.py` |
| Test lanes, CI gates, quality rules | [testing and quality gates](operations/testing.md) | `scripts/verify-fast.sh`, `.github/workflows/ci.yml` | `apps/api/tests/test_quality_gates.py` |

Broad checks are conditional. The full Django suite is needed when a change crosses
modules or touches a shared symbol such as `services.transition()`, `runtime.get()`, or
the capability registry. The lane choices are in [testing and quality gates](operations/testing.md).

## Verification gaps

Unresolved items are recorded on their owning pages, not here. Check the owner before
relying on them:

- FERPA disclosure gate for `ferpa_parent` matters: [matter kinds](domain/matter-kinds.md).
- Meaning of the Gmail activation overlay on the AWS host: [deployment](operations/deployment.md).
- Restore-drill gate before migration-bearing releases: [backups](operations/backups.md).

## Page index

Every page in the architecture, domain, integrations, and operations sections.

**Architecture**

- [Architecture overview](architecture/overview.md): system map, owned-system boundaries.
- [Staff frontend](architecture/staff-frontend.md): React and Vite workspace, routes, role guards.
- [Configuration](architecture/configuration.md): bootstrap config versus district-tunable settings.
- [GUI and agent parity](architecture/agent-parity.md): capability catalog and human-only handoffs.
- [Google identity](architecture/google-identity.md): staff OIDC sign-in and keyless group lookup.
- [Integration identities](architecture/integration-identities.md): service principals and least privilege.
- [Personal access tokens](architecture/personal-access-tokens.md): attributed staff API tokens.
- [Object storage and scanning](architecture/object-storage-and-scanning.md): scan-gated files and verified reads.
- [Background jobs](architecture/background-jobs.md): beat schedule, watchdogs, recovery loops, staff alerts.

**Domain**

- [Requests](domain/requests.md): request model, lifecycle, single transition gate.
- [Compliance](domain/compliance.md): the thirteen rules and how code and tests enforce them.
- [Matter kinds](domain/matter-kinds.md): which law a case answers to.
- [Initial response](domain/initial-response.md): RCW 42.56.520 initial-response plan.
- [Case workspace](domain/case-workspace.md): per-request screen and stage rail.
- [Work queue](domain/work-queue.md): ownership projection and Inbox.
- [Record review and handling](domain/record-review-and-handling.md): review, redaction, media.
- [Record facts and tags](domain/record-facts-and-tags.md): email facts and review tags.
- [Trust ladder](domain/trust-ladder.md): sampled batch approval and intake closure.
- [Decision batches](domain/decision-batches.md): agent proposals and human approval.
- [Advisory AI](domain/advisory-ai.md): proposal-only AI assistance.
- [Advisory evaluation](domain/advisory-evaluation.md): candidate model scoring.
- [Knowledge pack](domain/knowledge-pack.md): district role accounts and search notes.
- [Collection and Vault](domain/collection-and-vault.md): record-system routing and Google Vault.
- [Footage](domain/footage.md): camera preservation, auto-hold, never auto-deny.
- [Estimates](domain/estimates.md): fee and time estimates and the estimate letter.
- [Fees and deposits](domain/fees-and-deposits.md): fee schedules and deposit gates.
- [Installments and release](domain/installments-and-release.md): packaging, release, exemption log.
- [Correspondence](domain/correspondence.md): requester mail, Gmail transport, drafts.
- [Message templates](domain/message-templates.md): governed requester wording.
- [JLARC reporting](domain/jlarc-reporting.md): annual metrics worksheet.
- [NextRequest migration](domain/nextrequest-migration.md): legacy import and cutover.

**Integrations**

- [MCP](integrations/mcp.md): stdio read client and hosted attributed tools.
- [Staff CLI](integrations/cli.md): token-authenticated command-line client.

**Operations**

- [AWS production deployment](operations/aws-deployment.md): the single CDK release path.
- [Deployment and Compose overlays](operations/deployment.md): images, Compose layering, runtime config.
- [Operator commands](operations/operator-commands.md): management commands and their guards.
- [Backups](operations/backups.md): recovery layers and restore verifier.
- [Testing and quality gates](operations/testing.md): test lanes, CI gates, quarantine, mutation testing.

## Related sources

- [`AGENTS.md`](../AGENTS.md): the rule index and repository map; `CLAUDE.md` imports it.
- [`docs/development.md`](../docs/development.md): local setup and quality gates.
- [`docs/compliance-rules.md`](../docs/compliance-rules.md): full text of the compliance rules.
- [`docs/architecture.md`](../docs/architecture.md): original architecture spec, partly superseded by this wiki.
