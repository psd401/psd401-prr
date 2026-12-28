---
type: Architecture
title: GUI and Agent Parity
description: How every staff-UI outcome maps to an atomic REST primitive registered in the capabilities catalog, classified by execution policy (anonymous, direct, human confirmation, human only), and how human-only actions hand off to the accountable person when a token caller reaches them. Read before adding a staff action, an agent tool, or any path an API token can reach.
tags: [architecture, agent, parity, capabilities, human-in-the-loop, authorization]
openwiki:
  roles: [architecture, integration, workflow]
  change_kinds: [capability, agent-parity, human-handoff, public-api]
  source_paths: [apps/api/capabilities.py, apps/api/handoffs.py, apps/api/access_tokens.py, apps/api/authentication.py, apps/api/urls.py, apps/api/resources/preservations.py, apps/records/service_identities.py, integrations/mcp/tools.py, integrations/cli/prr.py]
  symbols: [CAPABILITIES, _capability, AGENT_CONSTRAINT_DEFINITIONS, MCP_TOOL_FIELD_POLICY, capability_catalog, AgentCapabilityCatalogView, human_only_handoff, WRITE_TOOL_NAMES]
  test_paths: [apps/api/tests/test_agent_capabilities.py, apps/api/tests/test_agent_auth.py, apps/api/tests/test_mcp_tool_contract.py, apps/api/tests/test_mcp_write_tools.py, apps/api/tests/test_cli_client.py, apps/api/tests/test_human_only_handoffs.py, apps/api/tests/test_hosted_mcp.py]
  invariants:
    - "Every GUI API operation the production frontend calls has exactly one capability row with a policy and REST transport metadata; the parity test fails on drift."
    - "A token caller receives a human_approval_required handoff, not an effect, for a human_only capability."
    - "Estimate revisions, denials, camera exclusions, and other statutory effects are never direct agent actions; agents may only draft or propose them."
    - "The catalog is served at a staff-only endpoint and is a fresh copy on every call."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_agent_capabilities --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-d70b2ac3979735196960ddf9
    resource: repo://apps/api/access_tokens.py
  - id: openwiki-source-77a8429b816c0dbad76aba0f
    resource: repo://apps/api/authentication.py
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-a85bceea45fffe15ec230f0b
    resource: repo://apps/api/handoffs.py
  - id: openwiki-source-e1f34db92a0010b460d7da3d
    resource: repo://apps/api/resources/decision_batches.py
  - id: openwiki-source-efe41220e18b7e58dcafae7f
    resource: repo://apps/api/resources/preservations.py
  - id: openwiki-source-98da614756cb2d54679c495f
    resource: repo://apps/api/tests/test_agent_capabilities.py
  - id: openwiki-source-2ddae24ba68c6cd832ec9eba
    resource: repo://apps/api/tests/test_cli_client.py
  - id: openwiki-source-fde0daea0bbfc387d2aa6a12
    resource: repo://apps/api/tests/test_mcp_tool_contract.py
  - id: openwiki-source-8b1ac56b51a52ff96459d415
    resource: repo://apps/api/tests/test_mcp_write_tools.py
  - id: openwiki-source-a78ed9464e29957910295121
    resource: repo://apps/api/urls.py
  - id: openwiki-source-4a32d55d851a78c30f32bffc
    resource: repo://apps/records/service_identities.py
  - id: openwiki-source-a1eff6990d3ab7678eb960d0
    resource: repo://integrations/cli/prr.py
  - id: openwiki-source-ff1924affe0fcfa99a5aae4b
    resource: repo://integrations/mcp/tools.py
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# GUI and Agent Parity

AGENTS.md rule 10 makes GUI and agent parity mandatory. Every outcome in the
staff UI must have an agent-accessible atomic REST primitive, or an explicit
human handoff. Parity never weakens rules 6 and 7: a human-only step stays
human-only for agents too. The contract is in
[`apps/api/capabilities.py`](../../apps/api/capabilities.py). It is the single
catalog that tells an agent what it may do, what it must hand to a person, and
which MCP tool, if any, names the action.

## The catalog

`CAPABILITIES` is a tuple of 233 rows built by `_capability(...)`. A row carries:

- `id`, `outcome`, `method`, and `path`, which is the REST primitive.
- `ui_routes`, the canonical staff UI routes where the same outcome appears. Case routes
  name a stage of the rail (`/requests/:number/<stage>`), and each stage must be one the
  frontend authorizes ([case stage rail](../domain/case-workspace.md#the-stage-rail)).
- `agent_transport`, which is `rest` on every row.
- `execution`, the policy below.
- `risk` (`read`, `low`, `moderate`, or `high`).
- `constraints`, names from `AGENT_CONSTRAINT_DEFINITIONS` such as
  `accountable_human_actor`, `substantive_reason`, `append_only_audit`, and
  `malware_scanned`.
- `mcp_tool`, when an MCP tool is named for discovery. The value is the tool's wire
  name (`psd_prr_*`). `MCP_TOOL_FIELD_POLICY` states that it is not a parity promise:
  a `null` value does not mean agents are excluded, because every row is reachable over REST
  with an attributed personal token. Most rows name no tool.

Query variations are inputs to one list operation, not separate powers. The
catalog holds one row per distinct operation the production React application
calls, plus the rows for agent-only, anonymous, and authentication operations.
`capability_catalog()` returns a fresh deep copy on each call, so a caller cannot
mutate policy. It is served by `AgentCapabilityCatalogView` at
`/api/staff/capabilities/` (wired in [`apps/api/urls.py`](../../apps/api/urls.py)),
and the same data is discoverable through the MCP `psd_prr_capabilities_list` tool.

## Execution policies

| Policy | Rows in source | Meaning |
|---|---|---|
| `anonymous` | 1 | The public intake submission only (`requests.submit_public`). It is write-only, CSRF-protected, rate-limited, and idempotent. |
| `direct` | 111 | An agent may execute with its attributed token through the REST API. These rows omit an explicit `execution` argument, so `direct` is the default. |
| `human_confirmation` | 83 | An agent may prepare the action, but a human must explicitly approve it before it runs. |
| `human_only` | 38 | The agent must hand off. The accountable human executes the action in the staff UI. |

The `human_only` and `human_confirmation` rows cover legal and statutory actions:
correspondence approval and queueing, denials, camera exclusions, no-action
decisions on work items (`work_items.no_action_required`, `human_only`), decision
batch approval (`decision_batches.approve`, `human_only`), manual association of retained inbound mail, and
administrative request transitions (`requests.transition`, `human_confirmation`,
which excludes communication-driven denial). See
[inbound review queue](../domain/correspondence.md#inbound-review-queue-and-manual-association)
for the inbound rows. These are the rows that rules 6 and 7 of AGENTS.md protect.

Rule 7's footage split is visible in the rows too. `preservations.exclude_camera` is
`human_only` with the `substantive_reason`, `accountable_human_actor`, and
`interactive_staff_session` constraints, so a token caller gets a handoff. `preservations.widen`
keeps the default `direct` policy, because widening a site-narrowed hold only preserves
more footage. The footage rows are preservation actions only: the catalog has no
`preservations.release` row, and the statutory test asserts that absence, because release is automatic
and never an agent or token action.

Some `direct` rows touch legal subjects, but only as preparation.
`correspondence.draft_estimate_revision` lets an attributed staff identity draft an
estimate revision with a substantive reason. The request has no
`requests.revise_estimate` row, and a test asserts that absence. A draft has no
requester-facing or legal effect until a person approves and queues it.

## How a GUI outcome reaches the registry

```mermaid
sequenceDiagram
    participant Agent as Token caller
    participant View as Staff API view
    participant Handoff as human_only_handoff
    participant Officer as Staff session user
    Agent->>View: POST human-only action with personal token
    View->>Handoff: check the successful authenticator
    Handoff-->>Agent: 403 human_approval_required with handoff
    Officer->>View: same action with session and CSRF header
    View->>Handoff: session caller passes through
    View-->>Officer: service effect and audit row
```

Caption: a human-only action checks the authenticator before any state change.
A token caller gets the structured handoff; the accountable person completes the
same action through the CSRF-protected staff session.

## Human-only handoffs

Token callers are not blocked silently. `human_only_handoff()` in
[`apps/api/handoffs.py`](../../apps/api/handoffs.py) returns a `403` response
with `code: human_approval_required`, the capability id and action, and the
required role (default `records_officer`), before any state changes. It returns
`None` for every caller whose successful authenticator is not a token, so session
callers pass through. The check is the first step of a human-only action; for
example `exclude_camera` in
[`apps/api/resources/preservations.py`](../../apps/api/resources/preservations.py)
calls it before loading the hold. Attributed personal tokens may draft or preview.
They cannot run a human-only catalog entry, and the same check guards the
personal-token management routes in `apps/api/access_tokens.py`.

Human-only policy is also enforced for statutory reads and writes that are not
listed as a separate capability. Decision batches show the pattern: a token may
propose a batch, which changes nothing else, but approve and reject are human-only,
and a token gets `403 human_approval_required` on them.

## Tokens and identities

- Personal tokens are created, rotated, and revoked through session-only routes in
  `apps/api/access_tokens.py`. Those four token-management rows are `human_only` with
  the `interactive_staff_session` constraint. The lifecycle, limits, and authentication
  failure codes are in [personal access tokens](personal-access-tokens.md).
- `apps/api/authentication.py` authenticates session users first, then hashed
  personal tokens. `PersonalAccessTokenAuthentication` compares the presented token's
  hash in constant time and returns distinct failure codes for invalid, revoked, and
  expired tokens. The service-token identity boundary stays separate.
- The shared stdio MCP identity is a nonstaff account with `records.read_staff_api`
  only. Hosted MCP acts as the attributed personal-token holder.
  [MCP server](../integrations/mcp.md) explains the transports.
- Named integration principals are provisioned by `apps/records/service_identities.py`;
  see [integration identities](integration-identities.md) for the exact-scope rules.
  Each call to `require_exact_outbound_identity` or `require_exact_inbound_identity`
  re-reads the principal's row under a lock and checks it against the exact transport
  permission; when a credential is presented, that credential must also still be current. Transport behavior for those principals is in
  [requester correspondence](../domain/correspondence.md#gmail-transport). These
  principals are not catalog rows; they are backend actors, not GUI outcomes.

## Agents, MCP, and the CLI

The catalog is the contract, and the agent surfaces are consumers of it.

- **Hosted MCP** exposes exactly five gated write tools, listed in `WRITE_TOOL_NAMES`
  in [`integrations/mcp/tools.py`](../../integrations/mcp/tools.py): acknowledgment
  draft, clarification letter draft, collection-task note proposal, exemption citation
  suggestion, and decision batch proposal. Each one drafts or proposes and changes no legal
  record. The batch proposal is decided by a person in the staff UI. Tests in
  `test_mcp_write_tools.py` assert the hosted write surface has no approval or legal-effect tool.
- **The `mcp_tool` field** is checked both ways. `test_the_capability_catalog_names_every_executing_tool`
  fails when an MCP tool executes a catalog row without naming it, and
  `test_a_cited_tool_is_never_on_a_human_only_row` keeps a tool off a human-only row.
- **The command-line client** in [`integrations/cli/prr.py`](../../integrations/cli/prr.py)
  maps each command to a capability id through `COMMAND_CAPABILITIES`.
  `test_each_command_maps_to_a_non_human_only_capability` keeps every command on a
  non-human-only row. When an endpoint returns `human_approval_required`, the CLI prints
  the capability id, action, and staff-UI route, then exits nonzero. See
  [command-line client](../integrations/cli.md).

## Parity guard

`apps/api/tests/test_agent_capabilities.py` scans every production frontend `api()`
call and compares its method and path to the registered rows that have a `ui_routes`
entry. A new GUI operation fails the backend suite until its agent primitive and policy
are registered. The only excluded calls are browser session login, logout, `me`, and
the OIDC authenticate redirect, because agents authenticate with DRF tokens instead.

Other guards keep the catalog honest:

- Every advertised `ui_routes` entry must be served by the staff router, so a
  handoff never lands on a 404.
- Every constraint used by a row must be defined in `AGENT_CONSTRAINT_DEFINITIONS`,
  and every defined constraint must be used.
- Rows with no UI route are allowed only for authentication paths, the anonymous
  intake, or the named `AGENT_ONLY_CAPABILITIES` set, which holds five ids:
  `requesters.list`, `requesters.update`, `correspondence.approve`,
  `installments.release`, and `decision_batches.retrieve`. Each has a stated reason
  in the test file, for example `correspondence.approve` is no longer a screen because
  the staff workspace approves and sends in one action (`correspondence.approve_and_send`).
  `decision_batches.propose` is not in the set: it is registered with a UI route
  (`/requests/:number/release`) and is covered by the GUI parity guard like any other row.
  The set is the only named exception to the no-UI-route rule, and a test checks that
  each entry is registered with no UI route.

## Change guidance

To add a staff action:

1. Add the REST primitive and its permission check in the owning resource
   (`apps/api/resources/*.py`), delegating to the service layer.
2. Add a `_capability(...)` row with `ui_routes`, the correct `execution`, `risk`,
   and `constraints`. If the operation is human-only, call `human_only_handoff`
   in the view before any effect.
3. Add an `mcp_tool` only when the action is safe for agents under the policy. A
   hosted MCP write tool must stay draft or proposal only.
4. Run `test_agent_capabilities`. It scans the production frontend for API calls
   and fails if the GUI and the catalog drift.

Do not register an agent-only operation as `direct` when a statutory effect
is reachable. The tests `test_statutory_human_handoffs_remain_explicit` and
`test_work_item_operations_are_explicit_and_no_action_is_human_only` exist to
catch that.

Related: [Compliance](../domain/compliance.md) (the statutory boundary this
catalog enforces), [Work queue](../domain/work-queue.md) (work actions and
their human-only decisions), [Decision batches](../domain/decision-batches.md)
(human-approved proposals), [Advisory AI](../domain/advisory-ai.md) (proposal
actions are human confirmation).

The intake-label operations are registered as advisory-only rows.
`requests.advisory_intake.read` and `requests.advisory_intake.request` carry the
`advisory_only` constraint. The request row keeps the default `direct` policy and
is registered at risk `high`. The officer's answer,
`requests.advisory_intake.feedback`, is `human_confirmation`. The behavior behind
these rows is in [advisory AI](../domain/advisory-ai.md#boundary).
