---
type: Operations
title: Testing and Quality Gates
description: Which test lanes exist for the PSD401 PRR repository, what each one proves, the verify-fast script and its flags, the CI gate jobs, the compliance guards written as tests, patch coverage, pyright ratchet, the flaky-test quarantine, and mutation testing. Read before choosing a validation command or changing a gate.
tags: [operations, testing, quality-gates, ci, verification, compliance]
openwiki:
  roles: [testing, delivery]
  change_kinds: [test-gate, validation, quality-gate]
  source_paths: [scripts/verify-fast.sh, scripts/run-postgres-contract-tests.sh, scripts/run-casework-acceptance.sh, scripts/patch_coverage.py, scripts/mutation_score.py, scripts/pyright_baseline.py, FLAKY.md, docs/development.md, .github/pull_request_template.md, .github/workflows/ci.yml, .github/workflows/nightly.yml, .github/workflows/mutation-testing.yml, .github/workflows/mcp-scan.yml]
  symbols: [verify-fast.sh, run-postgres-contract-tests.sh, run-casework-acceptance.sh, patch_coverage.py, mutation_score.py, pyright_baseline.py]
  test_paths: [apps/api/tests/test_quality_gates.py, apps/api/tests/test_flaky_register.py, apps/api/tests/test_patch_coverage.py, apps/api/tests/test_mutation_score.py, apps/api/tests/test_pyright_baseline.py, apps/api/tests/test_agent_capabilities.py, apps/records/tests/test_compliance.py]
  invariants:
    - "The Django suite is sharded by app label, and each shard gets a private in-memory SQLite database through config/test_settings.py."
    - "Quarantined tests (tagged quarantine) still run in a non-gating lane and are excluded from every gating lane."
    - "Patch coverage is measured on the lines a change adds, not on project-wide coverage."
    - "Mutation testing never gates a merge; it reports surviving mutants as follow-up work."
  validation_commands: ["bash scripts/verify-fast.sh --backend-only"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T08:16:58.523Z
sources:
  - id: openwiki-source-1fe463fcf07912e5cdbb5a91
    resource: repo://.claude/settings.json
  - id: openwiki-source-1e075575622e1a77a3dc46e6
    resource: repo://.github/pull_request_template.md
  - id: openwiki-source-164e2da859b5277df81c7d94
    resource: repo://.github/workflows/ci.yml
  - id: openwiki-source-27ce1ae36020d52e58c44818
    resource: repo://.github/workflows/mutation-testing.yml
  - id: openwiki-source-59c16bf7bd22b83f7591cc98
    resource: repo://.github/workflows/nightly.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-98da614756cb2d54679c495f
    resource: repo://apps/api/tests/test_agent_capabilities.py
  - id: openwiki-source-49ce11d204c8050bbe3f5a2f
    resource: repo://apps/api/tests/test_flaky_register.py
  - id: openwiki-source-613f2fc5014e9b5099b633e0
    resource: repo://apps/api/tests/test_quality_gates.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-3393990aa94241495aba679b
    resource: repo://apps/records/tests/test_deadlines_properties.py
  - id: openwiki-source-bf9bac7e12a1563c1167efb6
    resource: repo://config/postgres_test_settings.py
  - id: openwiki-source-4118108a3dc3b6a1f7b979ce
    resource: repo://config/test_settings.py
  - id: openwiki-source-2fd821e726e3b6f54b24dffc
    resource: repo://FLAKY.md
  - id: openwiki-source-80492d2e578a266342300bee
    resource: repo://frontend/e2e/reviewer-keyboard-flight.spec.ts
  - id: openwiki-source-2090dca405aa9c3acd6c7ff8
    resource: repo://frontend/playwright.config.ts
  - id: openwiki-source-94282d70dd6eb5295805c25f
    resource: repo://infra/cdk/test/app.test.ts
  - id: openwiki-source-05ccef8d4cf1698187f20464
    resource: repo://pyproject.toml
  - id: openwiki-source-d3ee2dee220ae4c44b26c3de
    resource: repo://pyright-baseline.json
  - id: openwiki-source-c32246d352fbffb6fde7e02a
    resource: repo://scripts/mutation_score.py
  - id: openwiki-source-88d5e90a47dc91e125cc39d5
    resource: repo://scripts/patch_coverage.py
  - id: openwiki-source-86b9f6d10c4ac469cf5d970e
    resource: repo://scripts/pyright_baseline.py
  - id: openwiki-source-f3911213bde800197e368869
    resource: repo://scripts/run-casework-acceptance.sh
  - id: openwiki-source-a93839e5c5e453afe49d98e6
    resource: repo://scripts/run-postgres-contract-tests.sh
  - id: openwiki-source-048f50fce1853a39ad1f301b
    resource: repo://scripts/verify-fast.sh
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---

# Testing and Quality Gates

PSD401 PRR has several test lanes with different costs. Most work needs one focused Django
label. The full backend shard set, the frontend suite, and the Postgres and browser lanes are
conditional. This page says which lane proves what, and when each one is required. The
per-domain focused commands live in the [quickstart routing table](../quickstart.md#task-routing).

## Lanes

| Lane | Command | What it proves | When it is needed |
|---|---|---|---|
| Focused Django labels | `PYTHON_DOTENV_DISABLED=1 uv run python manage.py test <dotted labels> --settings=config.test_settings` | One module's behavior, with complete failure output | Default for any change |
| Full backend (AGENTS.md form) | `PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps --settings=config.test_settings` | The whole backend in one process, without the shard split | Final check a reviewer can reproduce from `AGENTS.md`. Slower than the shards |
| Backend shards | `bash scripts/verify-fast.sh --backend-only` | Lint and the pyright ratchet first, then the four Django shards (`apps.correspondence`, `apps.api`, `apps.records`, and `apps.audit apps.configuration apps.integrations apps.work_queue`) run concurrently | A change crosses modules, or touches a shared symbol such as `services.transition()`, `runtime.get()`, or the capability registry |
| Default gate | `bash scripts/verify-fast.sh` | The backend lane above, then the frontend suite (`bun run test`, `lint`, `typecheck`, `build`) run alone | Before a merge that touches the frontend or the API contract |
| Patch coverage | `bash scripts/verify-fast.sh --patch-coverage` | Both suites under coverage, then 80% of added lines covered | Before merging a large branch. It is slower because instrumentation is not free |
| Postgres and browser | `bash scripts/verify-fast.sh --full` | Adds `scripts/run-postgres-contract-tests.sh` and every non-quarantined browser flow | A change touches concurrency, row locking, or a database-level guard |
| Casework acceptance smoke | `bash scripts/run-casework-acceptance.sh --smoke` | The six `SMOKE_SPECS` Playwright flows, which are the flows that gate a merge in CI | A change touches a staff workflow end to end |
| Lint and typecheck | `uv run ruff check .` and `uv run python scripts/pyright_baseline.py` | Ruff reports zero findings, and pyright's per-file error counts match `pyright-baseline.json` exactly | Any Python change. `scripts/verify-fast.sh` also runs both |
| Infrastructure | `cd infra/cdk && bun test` and `bunx cdk synth --quiet` | CDK stack tests, and a credential-free synth | A change touches `infra/cdk`. Patch coverage does not instrument it |
| IaC policy scan (CI only) | Checkov over the synthesized templates in `infra/cdk/cdk.out` and over the Terraform root, at the version in `PRR_CHECKOV_VERSION`. In the `terraform` job, `fmt`, `validate`, and tflint run first | The rule packs run, and no rule is disabled for every resource. Suppressions are per resource, in `Metadata.checkov.skip` or inline `checkov:skip`. `apps/api/tests/test_iac_gates.py` asserts this wiring | A change touches `infra/cdk`, `infra/terraform`, or the CI workflow that runs them. Minimal local check: `PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps.api.tests.test_iac_gates --settings=config.test_settings` |
| Terraform google-identity root | `terraform fmt -check -recursive`, then `terraform init -backend=false -input=false` and `terraform validate` in `infra/terraform/google-identity` | Formatting and provider-schema validity without touching remote state | A change touches the Terraform identity root. `init -backend=false` never reaches the remote state, as [development](../../docs/development.md) specifies |

`verify-fast.sh` prints one `PASS` or `FAIL` line per lane. On failure it prints the last 40
lines of each failing log. Use `--backend-only` while iterating on Python, and do not pipe the
output through a filter.

Claude Code also runs two infrastructure checks after agent edits. `.claude/settings.json`
registers `.claude/hooks/cdk-synth.sh` and `.claude/hooks/terraform-check.sh` as `PostToolUse`
hooks on `Edit`, `MultiEdit`, and `Write`. [Development](../../docs/development.md#local-guards)
says the CDK hook covers `infra/cdk/bin/`, `infra/cdk/lib/`, `cdk.json`, and `cdk.context.json`, and
the Terraform hook covers `.tf` and `.tfvars` files under `infra/terraform/`. Both
hooks are a convenience for the agent loop; CI and the commands above are the gates. The
[development guide](../../docs/development.md#local-guards) describes their behavior.

The Python lanes in `verify-fast.sh` take their interpreter from `scripts/prr-python.sh`, which
prints `PRR_PYTHON_BIN` when it is set, then the checkout's `.venv`, then the main checkout's
`.venv` for a git worktree that has none, and otherwise `python3`. An explicit `PY` variable
overrides the helper.

```mermaid
flowchart TD
    A[verify-fast.sh] --> S[Ruff and pyright ratchet]
    S --> B[Four Django shards run concurrently]
    B -->|default, --patch-coverage, or --full| C[Frontend suite runs alone]
    B -->|--backend-only| Z[Done]
    C -->|--patch-coverage| D[Combine coverage and enforce 80% of added lines]
    C -->|--full| E[Postgres contract lane, then browser acceptance]
    C -->|default| Z
    D --> Z
    E --> Z
```

Caption: lint and the pyright ratchet run first, the backend shards run concurrently, and vitest
runs alone afterward. Running vitest together with the shards caused worker starvation in the
script's own measurements.

The blocking verification gate is also declared in `.psd/verify.json`. It names the build,
lint, typecheck, test, and e2e commands, the required Playwright flows, and one screenshot
per flow written to `.verification/`. `test_verify_gate_is_blocking_and_covers_every_required_surface`
in `apps/api/tests/test_casework_verification_foundation.py` fails when the flow list, the
screenshot map, or the commands drift. Run that test after you edit `.psd/verify.json` or add
a flow under `frontend/e2e/`, with `PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps.api.tests.test_casework_verification_foundation --settings=config.test_settings`.

The Playwright browser lane is defined in `frontend/playwright.config.ts`. Its first web
server runs `scripts/run-e2e-server.sh`, which resolves the interpreter through
`scripts/prr-python.sh`, migrates a fresh SQLite database, seeds the casework test fixture,
and serves Django on `127.0.0.1:8000` with `config.e2e_settings` and `PRR_AUTH_MODE=local`.
The second server is the Vite dev server on port 4173. The e2e script deletes
`.verification/e2e.sqlite3` on each start, so it never reuses earlier browser state.

Two e2e-only stand-ins keep the browser run away from the real Vault and private bucket. Each
one is honoured only while `PRR_TEST_FIXTURE_SEED_ENABLED` is also on, so a deployed
environment cannot reach either one:

- `config/e2e_settings.py` sets `PRR_E2E_FAKE_VAULT`. `_e2e_stand_in` in
  [`apps/integrations/vault/client.py`](../../apps/integrations/vault/client.py) then answers
  matter, count, and export calls with synthetic identifiers and totals. The focused test is
  `apps/records/tests/test_vault_e2e_stand_in.py`, which also asserts that the real service is
  called when either switch is off. See [collection and Vault](../domain/collection-and-vault.md).
- `PRR_E2E_FILESYSTEM_OBJECT_STORE` makes `_object_store_client` in
  [`apps/secure_files.py`](../../apps/secure_files.py) use a local directory instead of the
  bucket. Its focused test is `apps/records/tests/test_filesystem_object_store.py`. See
  [object storage and scanning](../architecture/object-storage-and-scanning.md#local-acceptance-store).

Focused command: `PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps.records.tests.test_vault_e2e_stand_in apps.records.tests.test_filesystem_object_store --settings=config.test_settings`.

Browser flows that are not in the smoke list run only in the full acceptance lane. For example,
`frontend/e2e/reviewer-keyboard-flight.spec.ts` drives the records-review screen with the keyboard
alone: it checks that the AI suggestion is inline, that a decision applies without a modal, that
`u` undoes it, and that the command palette reaches the same decision. It writes screenshots to
`.verification/`. Because `SMOKE_SPECS` in `run-casework-acceptance.sh` does not list it, it gates
only the full `run-casework-acceptance.sh` run (used by `--full` and nightly), not the merge-gating
`--smoke` run.

The CDK suite, `infra/cdk/test/app.test.ts`, proves more than stack output. Its cdk-nag and Guard
tests synthesize the real app with two deliberately unacknowledged probe constructs, an unlogged
bucket and a public-IP subnet, and assert that synthesis throws. They fail if the rule packs stop
being registered. The same file asserts that every resource carries the six `psd:` district tag keys
and that every suppression names its rule pack and gives a reason longer than 80 characters.

## Compliance guards are tests

The statutory rules in [`AGENTS.md`](../../AGENTS.md) are enforced by tests that read source, not
only by review. A change that breaks one of these guards fails the ordinary Django lane, so you
do not need a separate command to run them. The guards that matter most are:

- **`test_compliance.test_no_automated_path_exists`** in `apps/records/tests/test_compliance.py`
  parses every `apps/**/tasks.py` with `ast` and fails if a background task calls a human-only
  entry point: estimate revision, an authored or approved draft, a camera exclusion, a bookmark
  delete, or a no-records or completion closure draft. Two checks are nested inside it.
  **`receipt-ast-guard`** keeps the non-statutory submission receipt the only automated send
  besides the day-5 acknowledgment. **`scope-ast-guard`** keeps the scope letter's
  clock-stopping form, and the scope conversation's only path to a letter, out of any automatic
  caller.
- **`count-export-ast-guard`** is the method `test_a_vault_count_never_downloads_holds_collects_or_makes_records`
  in the same file. It pins Rule 11's count-only Vault export: `apps/records/vault_counts.py` may
  not call the download, hold, collection, or `RecordItem` paths.
- **`test_agent_capabilities`** is the module `apps/api/tests/test_agent_capabilities.py`. It
  enforces GUI/agent parity (Rule 10): every GUI API operation has a registered capability, and
  every advertised UI route is served by the staff router. The
  [agent parity](../architecture/agent-parity.md) page describes what the registry holds.

Changing one of these guards is a rule change. Name the rule it implements in the pull request,
and do not weaken an AST check to make a new code path pass.

## Why the lanes are shaped this way

- **Tests run on SQLite, runtime runs on Postgres 16.** The Django lanes use
  `config/test_settings.py`, which points the default database at SQLite `:memory:`, so the
  suite needs no services. Production and local runtime use Postgres 16. Behavior that depends
  on database semantics, such as row locks and uniqueness races, must therefore also be checked
  in the separate Postgres contract lane described below, not only in the SQLite suite.
- **Sharding is by app label.** `config/test_settings.py` uses SQLite `:memory:`, so each
  process has a private database. The script does not use `manage.py test --parallel`, which
  the script notes fails with a pickling error and names no test.
- **Frontend runs alone.** The script runs vitest after the Django shards because vitest's
  own pool does not share the machine well with them.
- **Postgres is a contract lane.** `scripts/run-postgres-contract-tests.sh` starts a disposable
  `postgres:16` container, or uses a caller-supplied database that must carry an explicit
  disposable acknowledgment. It then runs a fixed list of concurrency and database-guard tests
  under `config.postgres_test_settings`. Those include `test_matter_kinds`, `test_next_response_due`,
  `test_lifecycle_authorization_concurrency`, `test_inbound_concurrency`, and
  `test_outbound_concurrency`. It then seeds a casework fixture and runs
  `measure_casework_performance` under `config.casework_performance_settings`. That module
  imports `config.postgres_test_settings` and calls `validate_disposable_database()` in
  [`apps/correspondence/performance_safety.py`](../../apps/correspondence/performance_safety.py) at
  import. The guard refuses fixture writes unless the explicit disposable sentinel is set and
  the database is a loopback URL with an allowlisted user. Do not point the performance
  settings at a shared database.
- **Quarantine excludes tests from gating.** `GATING` in `verify-fast.sh` passes
  `--exclude-tag=quarantine`. [`FLAKY.md`](../../FLAKY.md) is the register; see
  [Flaky-test quarantine](#flaky-test-quarantine) below.
- **Regression contracts.** `apps/api/tests/test_feature_inventory_regressions.py` groups
  cases for defects a feature audit found: the staff API, hosted MCP, the Alta verify
  command, last-admin mapping deletion, the Vault client and polling, and the OpenAPI
  schema. Its header says the cases were written before the fixes they describe, so a
  failure can mean a fix is still outstanding rather than a new regression. Check the
  file's history and the owning page before you change a case. Focused command:
  `PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps.api.tests.test_feature_inventory_regressions --settings=config.test_settings`.

## Test-writing rules the gates enforce

- **TDD.** [`AGENTS.md`](../../AGENTS.md) and the pull request checklist require a failing test
  first for every feature and bugfix. The gates cannot see the order in which you wrote the
  code, so the reviewer checklist in `.github/pull_request_template.md` asks whether each test
  would fail if the behavior broke.
- **Real calendar dates for deadline and tolling math.** Changes to the RCW 42.56.520 engine
  need tests with real Washington calendar dates. `apps/records/tests/test_deadlines.py` keeps
  the hand-checked dates, and `apps/records/tests/test_deadlines_properties.py` states the
  invariants for Hypothesis. Those property tests use `derandomize=True`, so a failure
  reproduces on the same commit. `test_quality_gates.py` asserts that setting, because a random
  search that found a bad date once would look like a flake.
- **No assertion-free or silently skipped tests.** `DjangoTestQualityTests` in
  `apps/api/tests/test_quality_gates.py` walks the Django suite's AST. A test that passes by
  not raising must say so with `# no-assert: <reason>` on its `def` line, and a skip must carry
  a reason. `PlaywrightTestQualityTests` applies the same rule to the Playwright specs, because
  oxlint's vitest rules do not recognize `@playwright/test` globals.

## Test-quality gates

- **Patch coverage (80% of added lines).** `scripts/patch_coverage.py` intersects the lines a
  diff adds with the lines the coverage reports say are executable. It reads coverage.py JSON
  and Istanbul JSON. The base defaults to `origin/main` and can be set with
  `PRR_PATCH_COVERAGE_BASE`. The project has no overall coverage floor on purpose. Coverage runs
  under `COVERAGE_CORE=sysmon`, and `[tool.coverage.run]` must not enable `branch`. A contract
  test fails if the two settings disagree.
- **Pyright ratchet.** `scripts/pyright_baseline.py` compares pyright's error count per file
  with `pyright-baseline.json`. It fails when a file gains errors, including a file the baseline
  has never seen. It also fails when a file has fewer errors than the baseline records, because
  a fix that is not recorded leaves slack that a later change could spend. The fix is to rerun
  with `--update` and commit the baseline. The comparison is per file, never a whole-tree total.
  `pyproject.toml` pins `pyright==1.1.414` and `ruff==0.17.6`, and the baseline states the
  pyright version it was produced with.
- **Mutation testing.** `.github/workflows/mutation-testing.yml` runs mutmut monthly over the
  deadline engine, identity, and the intake path that fixes `matter_kind`. `scripts/mutation_score.py`
  gates each module at an 80% kill rate. Mutation testing never blocks a merge. Surviving
  mutants become issues.
- **Contract tests for the gates.** `apps/api/tests/test_quality_gates.py` keeps the wiring of
  these gates in place. Its classes cover the CI caller and reusable workflow (`CiShapeTests`),
  the patch-coverage gate (`PatchCoverageGateTests`), the nightly run (`NightlyFullSuiteTests`),
  the mutation job (`MutationTestingTests`), and the static analysis lanes (`StaticAnalysisGateTests`).
  `apps/api/tests/test_patch_coverage.py`, `test_mutation_score.py`, and `test_pyright_baseline.py`
  cover the three scripts.

## Flaky-test quarantine

[`FLAKY.md`](../../FLAKY.md) is the register. A flaky test is one that passes and fails on the same
commit. Quarantine means the test still runs but no longer gates a merge. Nothing is deleted,
skipped, or `.only`-ed into silence.

- **Tagging.** Playwright flows carry `@quarantine` in the title, and the gating runs use
  `--grep-invert @quarantine`. Django tests carry `@tag("quarantine")`, and every gating lane passes
  `--exclude-tag=quarantine`.
- **Where quarantined tests still run.** CI has two non-gating steps with `continue-on-error`. One is
  `Run quarantined backend tests (non-gating)` in the `backend-audit` job, which runs
  `--tag=quarantine`. The other is `Run quarantined Playwright flows` in the `acceptance` job, which
  calls `run-casework-acceptance.sh --quarantine`. The nightly run also runs the quarantined flows
  non-gating. The `psd-ci` gate does not list them.
- **A row is required.** A row needs an owner, an issue that owns the fix, an expiry no more than
  four weeks after the quarantine date, a symptom, and the links to the two CI runs on the same
  commit, one red and one green. Those links are the control against silencing a test that fails
  every time.
- **Enforced by tests.** `apps/api/tests/test_flaky_register.py` fails when a row is missing a
  required field, when a row's expiry has passed, when a Playwright or Django test carries the tag
  without a row, or when the gating lanes stop excluding the tag. The register currently has no
  active quarantines.
- **Budget.** Suite flake above 2% of runs is an incident. Stop adding quarantines and fix the suite.
- **Retries are a signal.** Playwright sets `retries` to 1 when `CI` is set and to 0 locally, and
  keeps `failOnFlakyTests: true`, so a test that needs its retry still fails the run.
- **Leaving quarantine** means removing the tag and the row, and recording the root cause in the
  triage log of `FLAKY.md`.

## CI workflows

The lanes above are what an agent runs locally. GitHub Actions runs them from the workflows in
`.github/workflows/`, and each workflow has a different gating role:

| Workflow | Trigger | Gating role | What it runs |
|---|---|---|---|
| `ci.yml` (CI) | Pull request to `main` only. Superseded runs for one ref are cancelled | Blocks merge through the `psd-ci / psd-ci` check | Backend audits and quarantined tests, backend lint and pyright ratchet, four Django test shards with coverage, patch coverage, the PostgreSQL concurrency job, the frontend test, lint, and build job, the Playwright smoke job, the CDK job, the Terraform job, and the deployment Compose overlay checks |
| `nightly.yml` (Nightly) | Daily at 11:00 UTC, and manual | Not a PR gate. A failed scheduled run opens or updates a tracking issue | Every Playwright flow through `scripts/run-casework-acceptance.sh`, then the quarantined flows with `continue-on-error` |
| `mutation-testing.yml` | Monthly on the 1st at 12:00 UTC, and manual | Never blocks a merge | `mutmut` over the critical modules, scored by `scripts/mutation_score.py`. A report job files surviving mutants as an issue on a scheduled failure |
| `mcp-scan.yml` (MCP Scan) | Push to `main` that touches `integrations/mcp/**`, `server.json`, `pyproject.toml`, `uv.lock`, or the workflow; weekly on Monday at 09:30 UTC; manual | Not a PR gate, and deliberately not on `pull_request` because the job holds `SNYK_TOKEN` | Snyk Agent Scan analysis of `integrations/mcp/mcp-scan.json`. Without the `SNYK_TOKEN` secret it writes a skip notice to the step summary instead of passing. The token-free tool enumeration runs inside `ci.yml` |
| `security-scan.yml` (Security Scan) | Pull request, push to `main`, weekly on Monday at 09:00 UTC, manual | Calls the reusable security-scan workflow pinned in the shared `PSD401/.github` repository | Scan logic lives in that shared repository, not in this one. This repository's tests do not cover the reusable job's contents |
| `openwiki-update.yml` (OpenWiki Update) | Push to `main` that does not touch `openwiki/**`; weekly on Monday at 08:00 UTC; manual | Not a test gate | Calls the organization's reusable OpenWiki workflow to regenerate this wiki |
| `dependabot-auto-merge.yml` (Dependabot auto-merge) | `pull_request` | Auto-merges only patch-level dev-dependency Dependabot updates, under `permissions: contents: write`, `pull-requests: write` | `test_only_patch_level_dev_dependency_updates_auto_merge` in `apps/api/tests/test_security_boundaries.py` pins the trigger and the write permissions. Do not switch the trigger to `pull_request_target`, which would lose the write token |
| `claude.yml` (Claude Code) | Owner or member comments or reviews that mention `@claude`, or an issue opened or assigned | Not a merge gate | Runs a bounded agent session, one run per issue or PR |
| `claude-code-review.yml` (Claude Review) | Pull request events | Provides the `claude-review` check | Calls the reusable Claude review workflow. Dependabot pull requests get a no-op job that reports the same check name |

```mermaid
flowchart LR
    BA["backend-audit"] --> G["psd-ci / psd-ci"]
    BS["backend-static"] --> G
    BE["backend, four shards"] --> PC["patch-coverage"]
    FE["frontend"] --> PC
    PC --> G
    PG["postgres-concurrency"] --> G
    FE --> G
    AC["acceptance, smoke"] --> G
    IN["infrastructure"] --> G
    TF["terraform"] --> G
    DC["deployment-compose"] --> G
    BE --> G
```

Caption: every gate job in `ci.yml` feeds the `psd-ci / psd-ci` check. Patch coverage waits for the backend shards and the frontend job. The quarantined steps inside `backend-audit` and `acceptance` are non-gating, so they are not nodes here.

Inside `ci.yml`, the gate shape matters:

- The `psd-ci` job runs with `if: always()` and needs every other gate job. It hands their results
  to the reusable `psd-ci` workflow in `PSD401/.github`, which fails unless every upstream result
  is `success`. A skipped job therefore fails the gate, so no gate job may be skipped by a
  job-level `if:`.
- `backend-static` runs `ruff check .` and the pyright ratchet with no database or services.
- The `backend` matrix runs four shards with `fail-fast: false`, each under `COVERAGE_CORE: sysmon`,
  and uploads `.coverage.*` for the `patch-coverage` job to combine.
- `postgres-concurrency` uses a `postgres:16` service and the same fixed test list as
  `run-postgres-contract-tests.sh`, then runs the performance measurement and uploads its evidence.
- `acceptance` runs `run-casework-acceptance.sh --smoke` as the gating browser lane.
- `infrastructure` builds the staff workspace, runs `bun test` and `bunx cdk synth --quiet` with
  no AWS credentials, and then runs Checkov over `infra/cdk/cdk.out` at the version pinned in
  `PRR_CHECKOV_VERSION`.
- `deployment-compose` validates the Compose overlays and runs `shellcheck` on the deployment scripts.

The workflow shape is itself under test. `apps/api/tests/test_quality_gates.py` has
`CiShapeTests` for the caller and the reusable workflow, `NightlyFullSuiteTests` for the
nightly acceptance run, and `MutationTestingTests` for the monthly mutation job. Their
`PatchCoverageGateTests` and `SharedSetupActionTests` cover the patch-coverage gate and the
shared setup action. When you change a workflow file, run
`PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps.api.tests.test_quality_gates --settings=config.test_settings`
before you rely on the change. Do not run the nightly or mutation workflows to check a
single-file change; they are scheduled runs with their own cost.

## Change guidance

- **Find the focused test first.** Each domain page lists its focused test homes, and the quickstart
  routing table names the narrow command. Start there instead of running a full lane.
- **A new gate or lane** must be added to `verify-fast.sh` and documented here. It must also be
  covered by a contract test in `apps/api/tests/test_quality_gates.py`. A gate that is not
  wired to CI is not a gate.
- **A new Postgres-only concurrency test** belongs in the list inside
  `scripts/run-postgres-contract-tests.sh`. Otherwise `--full` will not run it.
- **Quarantine is a last resort.** Tag a test only with a complete `FLAKY.md` row, and never to
  hide a deterministic failure. The mutation, Postgres, and patch-coverage gates exist to make
  silent weakening visible.
- **Pyright baseline conflicts.** `pyright-baseline.json` is rewritten whole. After merging two
  branches that both changed it, take either side and rerun `--update` on the merged tree.
  Taking one side wholesale discards the other branch's recorded fixes.
- **Scope boundary.** Do not run `--full`, the mutation workflow, or the casework performance
  measurement for a single-file change. The source-backed condition for each is in the table above.

Related: [Development](../../docs/development.md) (local setup and the full quality-gate list),
[Background jobs](../architecture/background-jobs.md) and [Matter kinds](../domain/matter-kinds.md),
which name the focused test homes for the timing-sensitive and legal-rule areas, and
[Compliance](../domain/compliance.md), which maps each rule to its guard.
