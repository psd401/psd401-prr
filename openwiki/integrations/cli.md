---
type: Integration
title: Command-Line Integration
description: The single-file, token-authenticated prr.py client that calls a deployed PRR instance's staff REST API. It maps each command to a registered capability, adds no compliance logic, prints human-only server handoffs with exit status 2, and refuses unsafe transport or configuration before any request. Read before changing a CLI command, its capability mapping, its configuration checks, or its error handling.
tags: [integration, cli, agent, capabilities, human-in-the-loop, personal-access-token]
openwiki:
  roles: [integration, architecture]
  change_kinds: [cli-command, capability-mapping, human-handoff]
  source_paths: [integrations/cli/prr.py, integrations/cli/README.md, apps/api/capabilities.py]
  symbols: [COMMAND_CAPABILITIES, CLIError, HumanApprovalRequired, PRRClient]
  test_paths: [apps/api/tests/test_cli_client.py]
  invariants:
    - "Every CLI leaf command maps to a non-human-only capability id or to the auth/me exception; human-only rows are never CLI commands."
    - "The CLI never writes a token to disk, refuses plain HTTP except for loopback hosts, and refuses redirects."
    - "A human-only server response prints the capability id, action, required role, and staff UI route, then exits with status 2."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_cli_client --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-a85bceea45fffe15ec230f0b
    resource: repo://apps/api/handoffs.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-98da614756cb2d54679c495f
    resource: repo://apps/api/tests/test_agent_capabilities.py
  - id: openwiki-source-55c6548f910ab312caeacb43
    resource: repo://apps/api/tests/test_audit.py
  - id: openwiki-source-2ddae24ba68c6cd832ec9eba
    resource: repo://apps/api/tests/test_cli_client.py
  - id: openwiki-source-1cf06f96350e4d1d1449da23
    resource: repo://apps/api/tests/test_human_only_handoffs.py
  - id: openwiki-source-a1eff6990d3ab7678eb960d0
    resource: repo://integrations/cli/prr.py
  - id: openwiki-source-7e605b79e48da9e7d7c5f467
    resource: repo://integrations/cli/README.md
  - id: openwiki-source-867505ba1cecb437b74e5245
    resource: repo://manage.py
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Command-Line Integration

`integrations/cli/prr.py` is a single-file command-line client that calls the
staff REST API of a deployed PRR instance. An operator or an agent working in a
shell runs it against the deployment's origin; nothing in the client edits the
application's code or database directly. Like the MCP transports, it is a thin
presentation layer: it does not reproduce deadline, authorization, exemption,
correspondence, or lifecycle rules. Django validates every read and write,
attributes it to the personal-token holder, and returns the same role errors and
human-only handoffs that any other agent client receives. See
[MCP server](mcp.md) for the sibling LLM transports and
[agent parity](../architecture/agent-parity.md) for the capability contract, and
[personal access tokens](../architecture/personal-access-tokens.md) for how the
credential is minted and attributed.

## Where it sits

```mermaid
sequenceDiagram
    participant User as Token holder shell
    participant CLI as prr.py (requests)
    participant API as Staff REST API
    participant Svc as Domain services
    User->>CLI: requests transition PRR-... denied
    CLI->>API: POST lifecycle transition (personal token)
    API->>API: human_only_handoff for token callers, before any state change
    API-->>CLI: human_approval_required payload
    CLI-->>User: capability id, action, required role, staff UI route (exit 2)
    User->>CLI: time log / tasks update / correspondence draft
    CLI->>API: attributed direct or human_confirmation call
    API->>Svc: domain service validates and audits
    Svc-->>CLI: JSON result (or refusal, exit 1)
```

Caption: the CLI forwards every operation to the server; the server decides whether
an action is allowed, and the CLI only prints the result or the structured handoff.

The client is a PEP 723 script. It is run as `uv run integrations/cli/prr.py …`,
and `uv` installs its only dependency, `requests`, in an isolated environment. It
imports nothing from the Django project at runtime; the test suite is the only
place that imports it.

The repository's root `manage.py` is a different entry point and is not a client.
It sets `DJANGO_SETTINGS_MODULE` to `config.settings` when the variable is unset and
hands the arguments to Django's `execute_from_command_line`. Operators use it for
server-side management commands on the deployed application, such as
`provision_mcp_readonly` (see the [development guide](../../docs/development.md)
and [operator commands](../operations/operator-commands.md)). Those commands run
inside the Django project, while `prr.py` only calls the HTTP API. Use `prr.py` from
a shell that has the staff API origin and a personal token; use `manage.py` only
where the application code and its settings are present.

## Commands and capability mapping

`COMMAND_CAPABILITIES` in `integrations/cli/prr.py` is the authoritative table from
command path to registered capability id. It covers:

- Reads: `capabilities`, `requests list|get`, `tasks list`, `systems list`,
  `exemptions list`, `audit search`, and `me`. `me` is not in the table; it calls
  `/api/staff/auth/me`, the catalog's documented auth exception.
- Attributed writes: `tasks update` (`collection_tasks.update`), `time log`
  (`time_entries.create`), and `requests transition` (`requests.transition`). The
  transition row is `human_confirmation`, and the request still passes through
  Django's lifecycle service. `tasks update` needs at least one of `--state`,
  `--due-date`, `--instructions`, `--assignee-id`, or `--unassign`; with none of them
  the client fails locally with exit status 1. `--assignee-id` and `--unassign` are
  mutually exclusive. `time log` takes the internal request UUID returned by
  `requests get` or `list` in `--request-id`, not the public PRR number.
- Correspondence drafts: `correspondence draft general|acknowledgment|clarification|estimate-revision|installment|responsive-records|closure|denial`.
  Each maps to its `correspondence.draft_*` row. The installment row is
  `human_confirmation` and Records-Officer-only; the server enforces that role.
  Drafts can be created but never approved, queued, or sent; those human-only
  operations have no command.

`requests transition … denied` cannot deny a request. For a personal-token caller,
the server returns the handoff before the closed-status check or any state change,
and the CLI exits with status 2. The check applies only to token authentication;
a staff session is not handed off by it and performs the denial in the staff
application under its own role. Other expected failures raise `CLIError` and exit
with status 1.

## Handoffs and exit status

Exit status carries the outcome class:

| Status | Meaning |
|---|---|
| `0` | The server answered; the result is printed (table or `--json`). |
| `1` | An expected, user-actionable failure: missing or unsafe configuration, an unreachable API, a redirect, an HTTP error, or a rejected token. |
| `2` | A human-only server action. The accountable staff member must complete it in the staff application. |

Status `2` is also what argparse returns for a usage error, such as the obsolete
`audit search --page` option. Those are rejected before any request is sent, so a
`2` does not by itself mean a human-only action; the handoff output names the
capability.

Handoffs are recognized only on error responses. For a personal-token caller the
server answers a human-only action with HTTP 403 and a body carrying
`code: human_approval_required`. The client checks that code after a non-2xx
response and before its 401 and generic error mapping. `HumanApprovalRequired`, a subclass of `CLIError`, prints
the capability id, the action, the required role, and a staff UI route. The route
is resolved live: the client reads `/api/staff/capabilities/`, takes the first
`ui_routes` entry for the handoff's capability id, and substitutes route values
such as the request number. If the catalog cannot be read, the route falls back to
the Agent Access page. The client never masks the handoff with a raw 403.

## Configuration and transport rules

- Settings come from `PRR_BASE_URL` and `PRR_API_TOKEN`, or from the global
  `--base-url` and `--api-token` flags. Environment variables are preferred because
  command-line arguments may appear in process listings. Both are required; a
  missing value fails locally with exit status 1 before any network call.
- The token must be one value without whitespace. The base URL must not carry
  credentials, a query, or a fragment. A path prefix is kept, so a deployment
  mounted below an origin still works.
- The token must be a personal, attributed token created on the staff application's
  Agent Access page (`/agent-access`). A shared service or non-login identity
  must not be used.
- HTTPS is required except for `localhost` and numeric loopback addresses, and HTTP
  redirects are refused: every request disables redirect following, and any 3xx
  response is an error.
- The CLI never writes the token to disk. It keeps the credential in a single
  `requests` session header for the life of one process.
- `--timeout` (default 30 seconds) must be greater than zero.
- Expired, revoked, and invalid credentials produce different messages, each
  pointing to the Agent Access page: a `token_expired` response asks for a new
  token, `token_revoked` asks for a new or rotated token, and `invalid_token` asks
  the operator to check `PRR_API_TOKEN`.

## Output and pagination

- Output is a human table by default. Every leaf command accepts `--json`, which
  emits one parseable value on stdout. With `--json`, error payloads go to stderr
  as JSON; without it, errors are printed as `ERROR:` lines on stderr.
- Request and task lists use numbered pages (`--page`). The audit feed does not:
  `audit search` takes an opaque keyset `--cursor` copied from the previous
  response's `next` URL. The client percent-decodes the value once before sending it
  as the `cursor` query parameter, so copy it as it appears in the URL and do not
  edit it. The legacy `--page` option is rejected by argparse rather than silently
  replaying page one; the audit API also refuses a legacy page number.

## Change guidance

To add or change a CLI command:

1. Confirm the capability row exists in `apps/api/capabilities.py` and is not
   `human_only`. If it is human-only, do not add a command; the handoff path already
   prints the route.
2. Add the command to the argparse tree and to `COMMAND_CAPABILITIES` in
   `integrations/cli/prr.py`, keeping the mapping in sync with the capability id.
3. Add a case to `apps/api/tests/test_cli_client.py`. Two invariants are already
   asserted there: `test_each_command_maps_to_a_non_human_only_capability` and
   `test_human_only_response_prints_complete_handoff_and_exits_nonzero`.
4. Update the command table in `integrations/cli/README.md` when the command surface
   changes.

Non-goals: do not add client-side authorization, deadline arithmetic, or statutory
checks to the CLI. Those belong in the domain services the server calls.

## Testing

The CLI is tested against a live Django test server from the Django suite, so its
`requests` dependency and the real REST contract are exercised together.

- `CLIConfigurationTests` (`apps/api/tests/test_cli_client.py`): help output, command
  mapping against the catalog, rejection of the obsolete audit `--page` option,
  missing configuration, and plain-HTTP refusal, all without a network call.
- `PRRCLILiveServerTests`: JSON output for reads, the attributed write commands,
  cursor following, the human-only handoff, and expired or revoked token messages.

Focused command (quiet on success, full diagnostics on failure):

```bash
PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_cli_client --settings=config.test_settings
```

Related: the server-side capability rules are checked by
`apps/api/tests/test_agent_capabilities.py`, and the handoff machinery by
`apps/api/tests/test_human_only_handoffs.py`. Run those when a CLI change depends on a
new or altered capability row.
