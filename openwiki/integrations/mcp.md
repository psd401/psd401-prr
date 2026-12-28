---
type: Integration
title: MCP Server
description: MCP access to the PSD401 PRR staff API for LLM clients. The standalone stdio server exposes eight read-only tools under the shared read identity. The hosted /mcp endpoint exposes 17 tools, the same eight reads plus four attributed reads and five personal-token draft and proposal tools that never approve, send, decide, or change legal state.
tags: [integration, mcp, agent, llm, read-only]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-164e2da859b5277df81c7d94
    resource: repo://.github/workflows/ci.yml
  - id: openwiki-source-2c4237a2283ef4fcfdf7e3ec
    resource: repo://.github/workflows/mcp-scan.yml
  - id: openwiki-source-6cbcfee02a6ba9d04c62e810
    resource: repo://apps/api/tests/test_hosted_mcp.py
  - id: openwiki-source-c96dbeec456f2fbed400ccb0
    resource: repo://apps/api/tests/test_integration_identities.py
  - id: openwiki-source-6c6d6f982741dd842b445e9d
    resource: repo://apps/api/tests/test_mcp_evals.py
  - id: openwiki-source-fde0daea0bbfc387d2aa6a12
    resource: repo://apps/api/tests/test_mcp_tool_contract.py
  - id: openwiki-source-8b1ac56b51a52ff96459d415
    resource: repo://apps/api/tests/test_mcp_write_tools.py
  - id: openwiki-source-ab81fa5784f18c3bc6afc20a
    resource: repo://apps/records/management/commands/provision_mcp_readonly.py
  - id: openwiki-source-4a32d55d851a78c30f32bffc
    resource: repo://apps/records/service_identities.py
  - id: openwiki-source-291fd91742723172388ccd08
    resource: repo://config/asgi.py
  - id: openwiki-source-20713fce194f995d2ab37bac
    resource: repo://docs/agentic-integration.md
  - id: openwiki-source-dcaf88e74f4edde4b525f0b9
    resource: repo://docs/compliance-rules.md
  - id: openwiki-source-7501e61db97f4591cd581692
    resource: repo://docs/security.md
  - id: openwiki-source-4dfffceb48cab543949ebbd4
    resource: repo://integrations/mcp/client.py
  - id: openwiki-source-de96a44036c76c913e98bae9
    resource: repo://integrations/mcp/evals.py
  - id: openwiki-source-a66ef17a20ad1f89bfa9db10
    resource: repo://integrations/mcp/hosted.py
  - id: openwiki-source-46739b00d1843a9bb8ce055d
    resource: repo://integrations/mcp/server.py
  - id: openwiki-source-ff1924affe0fcfa99a5aae4b
    resource: repo://integrations/mcp/tools.py
  - id: openwiki-source-1dc440f1c32e4b1aa3404861
    resource: repo://server.json
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---

# MCP Server

MCP access to the PSD401 PRR staff API for LLM clients such as Claude Code and
Claude Desktop. There are two transports, and they differ in what they can do:

- **Standalone stdio** (`integrations/mcp/server.py`): read-only, for local and
  server-side automation under the shared read identity. It registers the eight
  shared reads and nothing else.
- **Hosted streamable HTTP** at `/mcp` (`integrations/mcp/hosted.py`, mounted in
  `config/asgi.py`): 17 tools in total. These are the same eight reads, four
  attributed reads of one request's records, clusters, advisories, and decision
  batches, and five gated tools. The five gated tools create drafts, return
  proposals, or propose a [decision batch](../domain/decision-batches.md) for a
  person to approve. Every gated tool refuses the shared read identity.

The shared identity holds read-only scope: its only direct permission is
`records.read_staff_api`. The gated tools require an attributed personal token
(`prr_pat_…`).

Both transports are facades over the staff REST API. No MCP tool holds a rule
of its own: the REST API stays the only authorization and serialization boundary.
The capability contract that maps these tools to REST primitives is in
[agent-parity.md](../architecture/agent-parity.md).

## Architecture

The stdio server and the hosted route share one tool registry in `tools.py`. Only
the hosted route passes `include_write_tools=True`, which adds the four hosted-only
reads and the five gated tools. Each transport supplies its own `PRRClient`.

```mermaid
sequenceDiagram
    participant Agent as MCP client
    participant Stdio as stdio server
    participant Hosted as hosted MCP route
    participant Rest as Staff REST API
    Agent->>Stdio: shared read tool call
    Stdio->>Rest: GET with configured token
    Agent->>Hosted: request with Token header
    Hosted->>Rest: list_capabilities probe, in process
    Rest-->>Hosted: 2xx or refusal
    Agent->>Hosted: gated tool call
    alt personal token
        Hosted->>Rest: POST with caller personal token
        Rest-->>Hosted: draft or proposal
        Hosted-->>Agent: never a legal effect
    else shared read identity
        Hosted-->>Agent: PermissionError before any REST call
    end
```

The sequence shows both transports. Stdio only issues GET calls. Hosted authenticates
each request with a probe before any tool runs. A gated tool POSTs or reads with the
caller's own personal token, and the shared read identity is refused before any REST call.

### Separation of Concerns

- **`client.py`**: pure HTTP client (`PRRClient`) with no MCP dependency. It loads in the
  Django venv, so Django tests can use it directly.
- **`tools.py`**: the FastMCP tool registry shared by both transports. `create_mcp_server()`
  always registers the eight shared reads, and registers the hosted reads and the five
  gated tools only when `include_write_tools=True`.
- **`server.py`**: the standalone stdio entrypoint. It runs through `uv run` with PEP 723
  inline metadata, so it has its own dependency tree.
- **`hosted.py`**: `DjangoPRRClient`, `create_hosted_mcp()`, the stateless HTTP app, and
  `StaffTokenAuthenticationMiddleware`, which guards the `/mcp` route. `DjangoPRRClient`
  does not open a loopback HTTP request. It calls Django's WSGI application in process,
  so the caller's `Authorization` header passes through Django's own URL, middleware, and
  token-authentication stack.
- **`config/asgi.py`**: imports `create_hosted_mcp()` and `create_hosted_http_app()`,
  delegates both `/mcp` and `/mcp/` to the MCP app without an auth-header redirect, and
  runs the MCP session manager.

Source: [`integrations/mcp/`](../../integrations/mcp/)

*Caption: request flow for the two transports. Stdio is read-only by registration; hosted
authenticates each request before any tool runs.*

## Identities

Identities are described by role only.

- **Shared read identity**: a dedicated nonstaff service account with an unusable password,
  no group membership, and exactly one direct permission, `records.read_staff_api`. An
  exact-scope check enforces this. It is provisioned with
  `manage.py provision_mcp_readonly <username>`, which prints the token once; `--rotate`
  revokes the current token and prints a replacement. It is never a staff credential.
- **Attributed personal token**: a staff member's personal access token (`prr_pat_…`,
  issued from the staff application). Its actions are attributed to that person in the
  audit trail, and it is the only identity the gated tools accept.

Hosted reads of records, clusters, advisories, and decision batches are limited to the
reviewer and Records Officer roles. See [integration identities](../architecture/integration-identities.md)
and [personal access tokens](../architecture/personal-access-tokens.md) for the lifecycle.

## Environment Variables

| Variable | Required | Purpose |
|----------|----------|---------|
| `PRR_BASE_URL` | Yes | Django app base URL (e.g., `https://prr.psd401.net`) |
| `PRR_API_TOKEN` | Yes | Token for the stdio server: the shared read identity or a personal token |

`server.py` exits with an error when either variable is unset. A personal token in
`PRR_API_TOKEN` does not unlock the gated tools on stdio, because stdio never registers
them. Never reuse a staff credential as the shared read identity, and never put a token in
source, `server.json`, or `.env.example`.

## Running the Server

```bash
# Run from repository root
uv run integrations/mcp/server.py
```

The `server.py` file includes PEP 723 inline metadata declaring its
dependencies, so `uv run` handles installation automatically without
touching the Django venv.

## Tool Catalog

The **shared read tools** are registered on both transports. The standalone
stdio server registers no other tools. Wire names are namespaced: every tool name
starts with `TOOL_NAMESPACE` (`psd_prr_`) and is defined once as a constant in
`integrations/mcp/tools.py`. The `PRRClient` method behind each name is a separate
vocabulary, mapped in `TOOL_CLIENT_METHODS`. Build guidance asks for about fifteen tools per
server. `tools.py` records that this is reviewed per change rather than enforced by a count
gate, and no test in the contract suite counts the tools. The hosted server serves 17, which is
above that guidance. The contract gate in `apps/api/tests/test_mcp_tool_contract.py` pins one SHA-256 digest over the tool
definitions (`test_tool_definitions_match_the_pinned_digest`), so a change to a name, title,
description, or annotation fails until the pin is regenerated on purpose.

| Wire tool name | Client method | Endpoint | Purpose |
|------|------|----------|---------|
| `psd_prr_requests_list` | `list_requests` | `GET /api/staff/requests/` | Browse and filter the request queue |
| `psd_prr_request_get` | `get_request` | `GET /api/staff/requests/<number>/` | Request detail and status timeline |
| `psd_prr_overdue_requests_list` | `list_overdue_requests` | Client-side filter over the request list | Requests past their statutory deadline |
| `psd_prr_collection_tasks_list` | `list_collection_tasks` | `GET /api/staff/collection-tasks/` | Search assignments by system |
| `psd_prr_record_systems_list` | `list_record_systems` | `GET /api/staff/record-systems/` | System registry |
| `psd_prr_exemptions_list` | `list_exemptions` | `GET /api/staff/exemptions/` | RCW 42.56 and FERPA exemption taxonomy |
| `psd_prr_audit_log_search` | `search_audit_log` | `GET /api/staff/audit-log/` | Append-only audit log |
| `psd_prr_capabilities_list` | `list_capabilities` | `GET /api/staff/capabilities/` | GUI/agent parity contract and policy |

The **hosted-only reads** are four tools that a reviewer or Records Officer token can
call. They are not served on stdio.

The **five gated tools** require an attributed personal token (`prr_pat_…`). The shared
read identity is rejected before any REST call. Each one creates or returns something for a
human to act on, and none executes a legal action.

| Wire tool name | Client method | Behavior | Human handoff |
|------|------|----------|---------------|
| `psd_prr_acknowledgment_draft` | `draft_acknowledgment` | Creates one RCW 42.56.520 acknowledgment draft from the district's versioned statutory template; takes an optional ISO `estimated_completion` and rejects a date that disagrees with a published estimate. There is no batch form. The response confirms the draft but omits the letter text, because the letter quotes the full request description, which can name a student | A human reads and approves the letter in the case Messages tab. Drafting does not satisfy or defer the five-business-day response |
| `psd_prr_clarification_letter_draft` | `draft_clarification_letter` | Calls the staff clarification draft primitive; creates an editable draft | A Records Officer approves, queues, and sends it in the staff UI |
| `psd_prr_collection_task_notes_propose` | `update_collection_task_notes` | Reads the task and returns current and proposed instructions | The normal PATCH is performed by a human |
| `psd_prr_exemption_citations_suggest` | `suggest_exemption_citations` | Validates active candidate citations for one record item and returns a proposal | A reviewer confirms; nothing is attached or withheld |
| `psd_prr_decision_batch_propose` | `propose_decision_batch` | Stores a proposed batch of one of five kinds (review, supersede, scope and collect, redaction group, intake label) with its evidence and changes nothing else | A person with the kind's role approves or rejects it in the Decisions queue; see [decision batches](../domain/decision-batches.md) |

The four **hosted-only reads** are:

| Wire tool name | Client method | Behavior | Limit |
|------|------|----------|---------------|
| `psd_prr_decision_batch_get` | `get_decision_batch` | Reads one decision batch by id, or lists batches filtered by request number and state, with the proposer, records by id, and any decision | A read only |
| `psd_prr_record_items_list` | `list_record_items` | Lists one request's records, 50 per page, with id, custodian, sender domain, review state, redaction count, tags, and the standing AI suggestion. Rows omit record text, filenames, addresses, and model rationale | A read only, for choosing records to propose; requires a reviewer or Records Officer token |
| `psd_prr_record_clusters_list` | `list_record_clusters` | Groups one request's records by thread, sender, or tag, giving each cluster's size, majority AI suggestion, and record ids | A read only; requires a reviewer or Records Officer token |
| `psd_prr_advisories_get` | `get_advisories` | Returns the latest responsiveness suggestion and redaction candidates for one record, without the model rationale or record text | A suggestion for a person; requires a reviewer or Records Officer token |

Hosted reads of records, clusters, advisories, and decision batches have no client-side
personal-token check. Their reviewer and Records Officer restriction is declared in the tool
contract and the staff API role policy, and the shared read identity does not hold those roles.

### Tool Parameters

Each tool accepts parameters matching the staff API. Arguments are passed by name
to the wire tool:

```python
psd_prr_requests_list(status="review", search="transportation")
psd_prr_request_get(number="PRR-2026-0012")
psd_prr_audit_log_search(target="PRR-2026-0012")
psd_prr_clarification_letter_draft(request_number="PRR-2026-0012", clarification_questions="...", clarification_due="2026-09-30")  # hosted only
```

## Read-Only Enforcement

The standalone stdio server is **read-only by construction**. It registers only
the eight shared read tools, and every method it reaches is a GET on `PRRClient`.
Hosted `/mcp` adds the four hosted reads and the five gated tools, for 17 in total. The
draft tools POST to the staff draft endpoints. The proposal tools only read and return a
proposal, except `psd_prr_decision_batch_propose`, which stores a proposal row for a person
to decide. The five gated tools require an attributed personal token. The hosted reads of
records, clusters, advisories, and decision batches are limited to reviewer and Records
Officer roles. No hosted tool approves, queues, sends, applies an estimate, attaches a
citation, resolves a clarification, denies a request, excludes a camera, or approves or
rejects a decision batch.

The gated tools carry `readOnlyHint: false` on purpose. A gateway can then route them through
an approval flow instead of auto-approving them. Their `destructiveHint` is false, because the
worst outcome is an editable draft or a stored proposal that a Records Officer discards.

### Transport Security

The client enforces secure transport:

- **HTTPS required** for remote base URLs. Credentials, queries, and fragments in the base URL are refused.
- **HTTP allowed only for loopback** development (`http://127.0.0.1:8000`, `localhost`)
- **No authentication redirect following**: `allow_redirects=False` on all requests, and any 3xx
  response raises an error

These rules prevent credential-leaking redirects and ensure tokens are never
sent over plaintext to remote hosts. Transport validation runs before the
authenticated session is created.

The hosted route adds DNS-rebinding protection through `TransportSecuritySettings`, built from
Django's `ALLOWED_HOSTS`. Its HTTP app is stateless streamable HTTP with JSON responses, so it
can run on multiple workers.

Source: [`integrations/mcp/client.py`](../../integrations/mcp/client.py)

This aligns with the estimate-revision and footage rules in the
[compliance rules](../../docs/compliance-rules.md): estimate revisions still require a human
and a substantive reason, and footage is auto-hold always, auto-deny never. Agents must not be
able to perform statutory actions programmatically.

## Authentication

- Uses DRF TokenAuthentication with `Authorization: Token <token>` header
- Standalone stdio: the token belongs to a nonstaff, unusable-password service
  identity (`manage.py provision_mcp_readonly`), which has only
  `records.read_staff_api` and cannot mutate staff resources
- Hosted `/mcp`: `StaffTokenAuthenticationMiddleware` rejects a request that lacks a `Token`
  scheme header with `401`. For every other request, it probes the staff API with
  `list_capabilities` before the MCP handshake. A staff-API refusal returns `401`, and a server
  error or probe failure returns `503`. The probe means the shared read identity passes the
  hosted gate for the shared reads, and only the five gated tools and the hosted-read roles
  refuse it.
- The personal-token format and lifecycle are described in
  [agent-parity.md](../architecture/agent-parity.md#tokens-and-identities)

Gated tools with a personal token are attributed to that person. The hosted client
also forwards the caller's `Authorization` header to the staff API. Hosted authentication
logs rejections and unavailability at status level without the presented token.

## Testing

Client and tool tests run against a Django test server:

- [`apps/api/tests/test_mcp_client.py`](../../apps/api/tests/test_mcp_client.py): shared read tools and transport validation
- [`apps/api/tests/test_hosted_mcp.py`](../../apps/api/tests/test_hosted_mcp.py): hosted `/mcp` route, token authentication, and the gated tools. It also pins the live split: stdio exposes exactly the eight shared reads, hosted exposes those eight plus the four hosted reads and five gated tools, and `PRRClient` and `DjangoPRRClient` invoke only `post` as a write verb
- [`apps/api/tests/test_mcp_write_tools.py`](../../apps/api/tests/test_mcp_write_tools.py): the five hosted draft and proposal tools, the shared read-only identity rejection, and the absence of approval or legal-effect tools; [`apps/api/tests/test_mcp_decision_batch_tools.py`](../../apps/api/tests/test_mcp_decision_batch_tools.py): the decision-batch read and proposal tools and their filename redaction
- [`apps/api/tests/test_mcp_client_security.py`](../../apps/api/tests/test_mcp_client_security.py): plaintext-URL refusal before a session is created, loopback-only HTTP, and no redirect following
- [`apps/api/tests/test_mcp_tool_contract.py`](../../apps/api/tests/test_mcp_tool_contract.py): a static gate on the tool list itself. It checks the tool-name namespace, that read and write registries do not overlap, that every tool maps to a real `PRRClient` method, the read-only and destructive hints, and the pinned tool-definition digest and `server.json` inventory (`server.json` at the repository root). A change to a tool name, annotation, or description fails here until the manifest and pin are updated. Tool descriptions are prompts that connected agents follow, so a wording change alters agent behavior even when no code changes. When wording changes on purpose, the failure message prints the new digest, and the `TOOL_DEFINITION_DIGEST` constant in `apps/api/tests/test_mcp_tool_contract.py` is updated in the same commit so review sees the wording diff beside it ([package README](../../integrations/mcp/README.md#tool-contract-and-the-definition-pin)).
- [`apps/api/tests/test_mcp_evals.py`](../../apps/api/tests/test_mcp_evals.py): runs every case in `integrations/mcp/evals.py` over a real hosted MCP session with an attributed personal token, rather than calling `PRRClient` directly. A case fails when the wire contract breaks, for example a renamed tool, a dropped annotation, a changed argument name, or a serializer that stops returning a field an agent is told to read. The suite requires that every shared read tool has an eval case.

Eval scope: the cases cover the eight shared reads and three hosted write paths, the acknowledgment draft (including its date-format error), the clarification draft, and the collection-task instruction proposal. They do not cover the four hosted-only reads, the exemption-citation suggestion, or the decision-batch proposal. Those are pinned by the unit suites listed above, and the eval suite does not prove their guardrails.

Focused command:
`PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_mcp_client apps.api.tests.test_hosted_mcp apps.api.tests.test_mcp_write_tools apps.api.tests.test_mcp_tool_contract --settings=config.test_settings`

The eval suite exercises the mounted transport, so run `apps.api.tests.test_mcp_evals`
when a change touches `integrations/mcp/evals.py`, a serializer behind a read tool,
or the hosted route in `config/asgi.py`. A new or renamed tool also needs the
`server.json` inventory and the tool-definition pin updated together. Hand-editing
only one of them fails the contract gate. A wire-name change also touches the
`mcp_tool=` field on the matching capability in `apps/api/capabilities.py`, the
name constant in `tools.py`, and the eval case in `integrations/mcp/evals.py`.
Keep these in step with the [agent parity](../architecture/agent-parity.md) catalog
that `list_capabilities` returns.

Two CI lanes also read the MCP surface. `ci.yml` enumerates the tools through the token-free
`inspect` step of Snyk Agent Scan, so pull requests are checked without a secret. The separate
`mcp-scan.yml` workflow runs the authenticated analysis for prompt-injection and toxic-flow
findings. It runs on pushes to `main` that touch the MCP paths and on a weekly schedule, not on
pull requests, and it is skipped until the analysis secret is provisioned.
[Testing and quality gates](../operations/testing.md#ci-workflows) has the workflow table.

Tests verify:

- Client connects and authenticates
- Each tool returns expected data structure
- Error handling for non-existent resources

## Related Concepts

- [../domain/requests.md](../domain/requests.md): Request lifecycle and data model
- [../domain/correspondence.md](../domain/correspondence.md): Correspondence domain, which hosts the draft tools' outputs
- [cli.md](cli.md): Terminal client that exposes the same staff capabilities with the same human handoffs
- [../architecture/overview.md](../architecture/overview.md): API architecture
- [../architecture/agent-parity.md](../architecture/agent-parity.md): Capability catalog that maps each MCP tool to its REST primitive
- [../architecture/integration-identities.md](../architecture/integration-identities.md): Provisioning and exact scope for the shared read identity
- [../architecture/personal-access-tokens.md](../architecture/personal-access-tokens.md): Personal token issuance, rotation, and attribution
