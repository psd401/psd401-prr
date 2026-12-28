---
type: Workflow
title: Adding a Staff Capability
description: Numbered change checklist for a coding agent adding a new staff-UI outcome. Covers the failing test first, the atomic REST primitive registered in the capability catalog in the same change, the parity guards that fail on drift, the human-only handoffs and footage rules that parity never weakens, and the UI, browser, and coverage evidence the change must carry.
tags: [workflow, parity, capabilities, staff-ui, tdd, human-handoff, testing, coverage]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-1e075575622e1a77a3dc46e6
    resource: repo://.github/pull_request_template.md
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-a85bceea45fffe15ec230f0b
    resource: repo://apps/api/handoffs.py
  - id: openwiki-source-8ef220876f3ec8cf55cee065
    resource: repo://apps/api/identity.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-98da614756cb2d54679c495f
    resource: repo://apps/api/tests/test_agent_capabilities.py
  - id: openwiki-source-49ce11d204c8050bbe3f5a2f
    resource: repo://apps/api/tests/test_flaky_register.py
  - id: openwiki-source-1cf06f96350e4d1d1449da23
    resource: repo://apps/api/tests/test_human_only_handoffs.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-b86fec2b4b0cdbd8ca3d5157
    resource: repo://config/e2e_settings.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
  - id: openwiki-source-70991026f1538e8215a8789e
    resource: repo://docs/development.md
  - id: openwiki-source-2fd821e726e3b6f54b24dffc
    resource: repo://FLAKY.md
  - id: openwiki-source-e1203af9dfebfe1b0264745d
    resource: repo://frontend/src/api/client.ts
  - id: openwiki-source-454c9bcdde0b77b35e0fc994
    resource: repo://frontend/src/App.tsx
  - id: openwiki-source-07bbd86ea5bb5a1bc5f59fde
    resource: repo://frontend/src/nav.ts
  - id: openwiki-source-f3911213bde800197e368869
    resource: repo://scripts/run-casework-acceptance.sh
  - id: openwiki-source-048f50fce1853a39ad1f301b
    resource: repo://scripts/verify-fast.sh
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Adding a Staff Capability

This is the change path for a new staff-UI outcome: a button, screen, or action a
Records Officer performs in the staff application. Follow the steps in order. The
path exists because AGENTS.md rule 10 makes GUI and agent parity mandatory, and
the same rule is what lets an agent reach the same outcome, so a shortcut here
silently creates an agent power nobody reviewed.

Two constraints frame every step. **Parity never weakens the human-only
handoffs or the footage rules.** An outcome that a person must perform (rule 6,
for example a denial, an estimate revision, or an external-response attestation)
stays human-only for agents too, and footage holds stay automatic while camera
exclusion stays a human action (rule 7). The guard tests enforce this, and you
must not work around them. Read [GUI and Agent Parity](../architecture/agent-parity.md)
for the catalog model and [Compliance](../domain/compliance.md) for the rules
themselves.

The commands below are copied from [`AGENTS.md`](../../AGENTS.md) and
[`docs/development.md`](../../docs/development.md). Run them as written.

## 1. Classify the outcome before writing code

Decide what the action does to a legal record or to an external party. The answer
sets the execution policy you will register in step 4.

- **`direct`**: an agent may run it with its attributed personal token. Use this
  only for reads, drafts, or actions that have no statutory or external effect.
- **`human_confirmation`**: an agent may prepare it, but a person must confirm the
  exact selection before it runs. Bulk actions take this policy.
- **`human_only`**: the agent gets a handoff, not an effect. Anything that changes
  a request's legal status, sends a requester-facing notice, excludes a camera, or
  attests to an external response is in this group.

If the outcome changes what a requester is told, or the statutory clock, or a
footage hold, stop and read AGENTS.md rules 6, 7, and 9 before continuing. Do not
add a `direct` row for an action those rules keep human.

Also decide the matter kind. Rule 13 says RCW 42.56 clocks and letters are
`public_records`-only, so a new statutory query, watchdog, report, or letter kind
must state which kinds it applies to.

## 2. Write the failing test first

AGENTS.md requires a failing test before the code for every feature and bugfix.
For a staff outcome, there are usually three tests to write. Write them red, run
them, and confirm each fails for the reason you expect.

1. **The parity guard.** Add the frontend call (step 5) first if that is the
   quickest way to make the guard fail. The guard then reports the operation as
   unregistered. The tests in
   [`apps/api/tests/test_agent_capabilities.py`](../../apps/api/tests/test_agent_capabilities.py)
   that matter most are:
   - `test_every_gui_api_operation_has_an_agent_capability`: scans every non-test
     `frontend/src` file for quoted `/api/staff/` literals and compares the
     `(method, path)` set against the registered rows that advertise at least
     one `ui_routes` entry. Drift fails in both directions. A row with no UI
     route sits outside this comparison, and a primitive that no frontend file
     calls is not detected by it at all, so rule 10 and review still have to
     catch those.
   - `test_every_capability_has_policy_and_transport_metadata`: checks the
     execution, risk, and transport values, and that a row with no UI route is an
     authentication path, an anonymous path, or a named agent-only capability.
   - `test_every_advertised_ui_route_is_served_by_the_staff_router`: each route
     must match a `path=` in `frontend/src/App.tsx`.
   - `test_every_constraint_is_defined_for_catalog_consumers`: each constraint
     name must exist in `AGENT_CONSTRAINT_DEFINITIONS`.
2. **The behavior test for the primitive.** Put it beside the owning resource
   tests in `apps/api/tests/`. Assert the real outcome: the stored state, the audit
   row, and the refusal for a caller who lacks authority. For a human-only action,
   copy the pattern in
   [`apps/api/tests/test_human_only_handoffs.py`](../../apps/api/tests/test_human_only_handoffs.py):
   a personal token receives HTTP 403 with `code: human_approval_required` and a
   `handoff` object, and the record is unchanged.
3. **The UI test, when the screen has logic.** Vitest tests live beside the code
   as `*.test.ts` or `*.test.tsx`. For a route-level rule, add a case to the nav
   test that calls `routeIsAuthorized`.

Confirm each red run with a focused command, for example:

```bash
PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps.api.tests.test_agent_capabilities --settings=config.test_settings
```

A test that passes before the change proves nothing. If it passes, it does not
test the new behavior yet.

## 3. Implement the atomic REST primitive

The primitive is the one REST operation that performs the outcome. It must do
the same thing whether a person or an agent calls it: the same records, actor,
validation, events, and audit trail (the parity principles in
`AGENT_NATIVE_PRINCIPLES`).

- Put the domain logic in Django services, not in the view or the frontend.
  Status changes go through `apps/records/services.transition()`, never a direct
  write to `PublicRecordsRequest.status` (rule 2).
- For a human-only action, call `human_only_handoff` from
  [`apps/api/handoffs.py`](../../apps/api/handoffs.py) before any work. It returns
  a 403 for a `TokenAuthentication` caller and `None` for a staff session, so the
  rest of the view runs only for a person. `requests.close_non_request` in
  [`apps/api/resources/requests.py`](../../apps/api/resources/requests.py) is the
  pattern:

```python
handoff = human_only_handoff(
    request,
    capability_id="requests.close_non_request",
    action="Propose an intake-label decision batch, or close in the staff application.",
    required_role="records_officer",
)
if handoff is not None:
    return handoff
```

- A bulk action uses a confirmed selection of explicit IDs, not a model's
  proposals accepted in bulk. The `bounded_human_selection` and
  `explicit_confirmation` constraints describe the limits. Decision batches are the
  existing proposal path: an agent proposes, and a person approves in the staff
  application.
- Use the existing `AppSettingViewSet`, `RequestsViewSet`, and similar viewsets as
  the shape to follow. Do not add a second route for the same outcome.

## 4. Register the capability in the same change

Rule 10 requires the row in [`apps/api/capabilities.py`](../../apps/api/capabilities.py)
in the same change as the primitive. A frontend call without a row fails the
parity test. A primitive that no frontend file calls is not caught by that test,
so the row is still required by rule 10 and must be checked in review. A row
without a primitive is a catalog lie an agent will act on.

Add one `_capability(...)` entry to `CAPABILITIES`, with these arguments:

- `capability_id`: a stable dotted id such as `requests.close_non_request`.
- `outcome`: one plain sentence saying what the action achieves, in the words
  the Records Officer uses.
- `method` and `path`: the REST primitive exactly as routed.
- `ui_routes`: the staff route or routes where a person performs the outcome.
  Case routes must name one of the seven stages, `messages`, or `activity`
  (`test_case_ui_routes_name_a_stage_of_the_rail`).
- `execution`, `risk`, and `constraints`: from the policy in step 1. Every
  constraint name must be a key of `AGENT_CONSTRAINT_DEFINITIONS`.
- `mcp_tool`: leave it `None` unless the action is a workflow an agent must
  drive through the MCP server. The field is discovery only, and most rows name
  no tool. A named tool must exist and must not sit on a `human_only` row
  (`test_the_capability_catalog_names_every_executing_tool`,
  `test_a_cited_tool_is_never_on_a_human_only_row`).

Three exceptions to the ui-route rule exist, and each is narrow:

- An authentication path or an anonymous public path may have no UI route.
- `AGENT_ONLY_CAPABILITIES` in `test_agent_capabilities.py` lists the few
  capabilities whose screen was removed on purpose. The test checks only that each
  listed id is registered and has no UI route. The rule that an entry names a
  screen that existed and was removed, not one never built, is written in the
  list's comment and is not checked by the test, so review it by hand. Do not add
  an entry to make a new outcome pass.
- The statutory handoff tests pin specific rows. For example,
  `test_statutory_human_handoffs_remain_explicit` asserts that
  `requests.revise_estimate` has no row, that `preservations.release` has no row,
  and that `correspondence.approve`, `clarifications.resolve`, and
  `inbound_correspondence.match` are `human_only`. If your change touches one of
  these, the test fails until the policy is right, not until the assertion is
  bent.

## 5. Wire the screen

The frontend has four pieces that must agree with the catalog.

1. **The page.** Add it under `frontend/src/pages/`. Call the server through the
   `api()` helper in [`frontend/src/api/client.ts`](../../frontend/src/api/client.ts).
   It sends the `X-CSRFToken` header on every non-GET call, and it normalizes
   errors into `ApiError`.
2. **The mount.** Add a `<Route>` in [`frontend/src/App.tsx`](../../frontend/src/App.tsx)
   wrapped in `guard(...)`. Without the guard, the route is reachable by URL.
3. **The menu and roles.** Add a `NavItem` and its roles to `nav.ts`, and an
   entry in the route-role table that `routeIsAuthorized` reads. A route missing
   from that table is denied.
4. **The literal URL.** The parity scanner reads each `/api/staff/` string on
   the line where it appears. Keep the literal quoted and on one line. Put the
   HTTP method in the same call, as `method: 'POST'`, on that line or within the
   five lines that follow it. The scanner's default method is `GET`. A `POST`
   written further away is recorded as a `GET` and fails the parity test, which
   is a confusing failure to chase.

The frontend guard only hides a screen. The server check is the only real
control, as the [Staff Frontend](../architecture/staff-frontend.md) guidance states.
A role change must therefore change `nav.ts` and the server policy together, with
a test for the visible item and a test for the denial.

For a list or bulk action, check the five staff-UI rules in AGENTS.md before
you finish: counts match rows, every row is actionable or none is, repeated
work is one action, lists open on open items, and every page is reachable from
the menu.

## 6. Verify in the browser against production-like data

Passing tests are not evidence that a screen works (AGENTS.md "Use it before
calling it done"). Click the change through in a browser before you report it
complete, against a stack that matches production in the ways that matter:
PostgreSQL, real staff roles, and the real route for the action.

Set up the stack from [`docs/development.md`](../../docs/development.md):

```bash
docker compose up -d db redis minio clamav
uv sync --locked
source .venv/bin/activate
cd frontend && bun install && bun run build && cd ..
python manage.py migrate
python manage.py seed_exemptions
python manage.py seed_systems
python manage.py runserver  # Django routes; the staff workspace at http://127.0.0.1:8000/
```

Use `bun run dev` in `frontend/` for hot reload at `http://127.0.0.1:5173/`.
Set `DATABASE_URL` to the Postgres container, not SQLite. Local identity mode
gives every staff user without explicit `prr-role:*` groups the roles listed in
`PRR_LOCAL_IMPLICIT_STAFF_ROLES`. When `DEBUG` is on, that default is five roles:
`records_officer`, `intake_clerk`, `liaison`, `reviewer`, and `admin`. Local
identity mode is selected by `PRR_AUTH_MODE=local`. For a role-sensitive change,
sign in as an account whose roles come from a real mapping or a grant, and
confirm the denial as well as the allowed path.

Two automated browser lanes exist, and they are not the same thing:

- `bash scripts/run-casework-acceptance.sh --smoke` runs six Playwright flows,
  including the matter-kind and reviewer no-PII flows. Its settings
  (`config/e2e_settings.py`) use SQLite and deterministic fixture seeding, so it
  proves the flows, not the Postgres behavior. Use it as a gate, not as the
  production-like check.
- `bash scripts/verify-fast.sh --full` adds `scripts/run-postgres-contract-tests.sh`
  and every browser flow. Run it when the change depends on database semantics.

The browser evidence you report is what you saw in the Postgres stack with the
roles you used. Do not commit screenshots as PR evidence; `.verification/` is
regenerated and not tracked, and CI keeps its own copy.

## 7. Run the gates and carry the evidence

Run the narrowest quiet check that proves the change first, then the full gates
the change requires. The AGENTS.md commands are:

```bash
PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps --settings=config.test_settings
uv run ruff check . && uv run python scripts/pyright_baseline.py
```

When frontend code changed, run the frontend gates in `frontend/`:

```bash
bun run test
bun run lint
bun run build
```

When `infra/cdk` changed, run its gates as listed in
[`docs/development.md`](../../docs/development.md). A staff UI change rarely needs
them.

The one-command equivalents are:

```bash
bash scripts/verify-fast.sh                 # backend + frontend
bash scripts/verify-fast.sh --patch-coverage
```

The coverage rule is 80% of the lines your change adds, backend and frontend
together, measured against `origin/main` by default. There is deliberately no
project-coverage floor. Only lines in files a coverage report instruments count:
a change confined to code no report instruments reports "patch coverage does not
apply", so a staff-UI change in an instrumented file is always measured. Write the
test that covers the new branch rather than relaxing the gate.

## 8. Quarantine rather than skip a flaky test

If a test you added cannot be made reliable, do not skip it and do not delete it.
Follow [`FLAKY.md`](../../FLAKY.md):

- Tag it. Playwright titles carry `@quarantine`; Django tests carry
  `@tag("quarantine")`. Gating lanes exclude both.
- Add a register row with an owner, an issue, an expiry no more than four weeks
  out, and links to two CI runs on the same commit, one red and one green.
- `test_flaky_register.py` fails when a row expires, when a row is incomplete, or
  when a quarantined test has no row.

A test that fails every time is a bug report, not a quarantine.

## 9. Complete the pull request

Use [`.github/pull_request_template.md`](../../.github/pull_request_template.md).
Its required checklist asks you to confirm the failing-test-first step, the
registered capability, and the human-handoff review for each new or changed
capability. Record the actual test output and the browser check. Do not claim a
check you did not run.

Two items in the same template are easy to skip and are not optional:

- Do not read, modify, or commit `.env` or any other secret-bearing file.
- Do not hand-edit generated `openwiki/` pages. Update the owning hand-written
  document (for example `docs/` or `AGENTS.md`) and let OpenWiki regenerate.

## Failure reference

| Symptom | Cause | Fix |
|---|---|---|
| `test_every_gui_api_operation_has_an_agent_capability` lists an operation | A frontend `/api/staff/` call has no registered row with the same method and path | Add the row in step 4, or correct the path normalization in the frontend call |
| The same test lists a method you did not expect (for example `GET` for a write) | The `method:` option sits more than five lines from the literal | Move the method into the call's first lines |
| `test_every_advertised_ui_route_is_served_by_the_staff_router` | A `ui_routes` value has no matching `path=` in `App.tsx` | Mount the route, or fix the route string |
| `test_case_ui_routes_name_a_stage_of_the_rail` | A case route names a tab that is not one of the stages, Messages, or Activity | Use the stage segment that owns the action |
| `test_every_constraint_is_defined_for_catalog_consumers` | A constraint name has no definition | Add the definition, or use an existing constraint name |
| A token caller reaches a human-only action and gets an effect | The view skipped `human_only_handoff` | Call the helper before any work and add a token-caller test |

## Related pages

- [GUI and Agent Parity](../architecture/agent-parity.md): the catalog, execution policies, and handoff model.
- [Staff Frontend](../architecture/staff-frontend.md): routes, the role table, and the screen change guidance.
- [Compliance](../domain/compliance.md): the rules that parity must never weaken.
- [Testing and Quality Gates](../operations/testing.md): the gate lanes, coverage, and the Playwright suites.
- [Quickstart](../quickstart.md): the entrypoint and the task routing table.
