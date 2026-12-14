---
type: Architecture
title: Personal Access Tokens
description: Named, expiring personal API tokens that let an attributed staff member's agent, script, or CLI act under their own name - the prr_pat format and hash-at-rest storage, session-only lifecycle, rotation and revocation, per-person and lifetime limits, token authentication failure codes, how a token stops working when its owner loses staff role, and why the shared read-only MCP identity never serves gated tools. Read before changing any token lifecycle, authentication path, hosted MCP gating, or token limit.
tags: [architecture, authentication, api-tokens, agent, mcp, security]
openwiki:
  roles: [architecture, integration]
  change_kinds: [authentication, token-lifecycle, public-api]
  source_paths: [apps/api/access_tokens.py, apps/api/authentication.py, apps/api/models.py, apps/api/throttles.py, apps/api/urls.py, apps/configuration/registry.py, frontend/src/pages/AgentAccess.tsx]
  symbols: [PersonalAccessTokenAuthentication, PersonalAccessTokenCollectionView, PersonalAccessTokenRotateView, PersonalAccessTokenDetailView, PersonalAccessTokenPermission, _create_token, _ensure_active_capacity, PersonalAccessToken, PersonalAccessTokenCreateThrottle]
  test_paths: [apps/api/tests/test_personal_api_tokens.py, apps/api/tests/test_personal_api_tokens_concurrency.py, apps/api/tests/test_agent_capabilities.py]
  invariants:
    - "A token secret is shown once, on create or rotate; the database stores only a SHA-256 hash of the presented string."
    - "Only a session-authenticated, role-mapped staff member can create, list, rotate, or revoke tokens; a token caller receives a human-approval handoff instead."
    - "A token authenticates only while it is unrevoked, unexpired, and its owner is active; the failure codes are invalid_token, token_revoked, and token_expired."
    - "Rotation revokes the old token and issues a new one whose lifetime is the smaller of the original lifetime and the current maximum."
    - "The number of live tokens per person cannot exceed PRR_PERSONAL_TOKEN_MAX_ACTIVE, including under concurrent creates."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_personal_api_tokens --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-14T08:21:12.744Z
sources:
  - id: openwiki-source-d70b2ac3979735196960ddf9
    resource: repo://apps/api/access_tokens.py
  - id: openwiki-source-77a8429b816c0dbad76aba0f
    resource: repo://apps/api/authentication.py
  - id: openwiki-source-ecd5d4d68eaad61a0402b5b8
    resource: repo://apps/api/models.py
  - id: openwiki-source-2ddae24ba68c6cd832ec9eba
    resource: repo://apps/api/tests/test_cli_client.py
  - id: openwiki-source-8b1ac56b51a52ff96459d415
    resource: repo://apps/api/tests/test_mcp_write_tools.py
  - id: openwiki-source-0960f6302df14b54acaa5c58
    resource: repo://apps/api/tests/test_personal_api_tokens_concurrency.py
  - id: openwiki-source-9c14b099163e64ab80ac4826
    resource: repo://apps/api/tests/test_personal_api_tokens.py
  - id: openwiki-source-76d4c681484d9de90ef06d84
    resource: repo://apps/api/throttles.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-4a32d55d851a78c30f32bffc
    resource: repo://apps/records/service_identities.py
  - id: openwiki-source-7501e61db97f4591cd581692
    resource: repo://docs/security.md
  - id: openwiki-source-a1eff6990d3ab7678eb960d0
    resource: repo://integrations/cli/prr.py
  - id: openwiki-source-7e605b79e48da9e7d7c5f467
    resource: repo://integrations/cli/README.md
  - id: openwiki-source-4dfffceb48cab543949ebbd4
    resource: repo://integrations/mcp/client.py
  - id: openwiki-source-a66ef17a20ad1f89bfa9db10
    resource: repo://integrations/mcp/hosted.py
generated: { by: "openwiki/0.9.0", at: "2026-12-14T08:21:12.744Z" }
---

# Personal Access Tokens

A personal access token (PAT) is the credential an attributed staff member gives an
agent, script, hosted MCP client, or command-line session, so that its calls carry that
person's name in the audit trail. [GUI and agent parity](agent-parity.md) decides which
operations a token may reach. This page covers the token itself: how it is issued,
stored, checked, retired, and kept out of the shared identity path. The hosted MCP server
is an attributed token holder ([MCP](../integrations/mcp.md)), and the
[staff command-line client](../integrations/cli.md) authenticates with the same tokens.
Scoped service principals are a separate identity class, described in
[integration identities](integration-identities.md), and the staff login that a token is
ultimately tied to is described in [Google identity](google-identity.md).

## Format and storage

A presented token is `prr_pat_<prefix>_<secret>`. The prefix is 12 hex characters from
`secrets.token_hex(6)`, and the secret is `secrets.token_urlsafe(32)`. The model
`PersonalAccessToken` in [`apps/api/models.py`](../../apps/api/models.py) stores the
owner, the name, a unique `prefix`, a unique `token_hash` (SHA-256 of the whole presented
string), `expires_at`, `created_at`, `last_used_at`, and `revoked_at`. The raw secret is
never stored, so a database read does not reveal a usable credential. Creation retries up
to five times when a generated prefix collides.

The format is a fail-closed parse contract. Authentication accepts only the `prr_pat_`
marker, exactly twelve prefix characters, and a non-empty secret; anything else is
`invalid_token`.

## Lifecycle

The routes are in [`apps/api/urls.py`](../../apps/api/urls.py) under
`/api/staff/auth/api-tokens/`, and [`apps/api/access_tokens.py`](../../apps/api/access_tokens.py)
implements them. The Agent access screen (`frontend/src/pages/AgentAccess.tsx`, served at
`/configuration/agent-access`) is a view over these routes: it lists metadata, performs the
lifecycle calls, and shows a newly presented secret once. It also reads the capability
catalog from `/api/staff/capabilities/` to show which operations are direct, need human
confirmation, or are human-only ([agent parity](agent-parity.md#execution-policies)). The
server enforces the limits, the role rules, and the audit rows; the screen does not.

| Operation | Route | Capability id | Effect |
|---|---|---|---|
| List metadata | `GET /api/staff/auth/api-tokens/` | `api_tokens.list` | Returns metadata only, never a secret |
| Create | `POST /api/staff/auth/api-tokens/` | `api_tokens.create` | Returns the presented token once |
| Rotate | `POST .../api-tokens/<id>/rotate` | `api_tokens.rotate` | Revokes the old token and returns a replacement once |
| Revoke | `DELETE .../api-tokens/<id>` | `api_tokens.revoke` | Sets `revoked_at` once; repeat calls return 204 |

```mermaid
stateDiagram-v2
    [*] --> Active: create or rotate issues a token
    Active --> Revoked: revoke, or rotate replaces it
    Active --> Expired: expires_at passes
    Revoked --> [*]
    Expired --> [*]
```

Caption: each row is one token. Rotation moves the old row to revoked and starts a new row.
Revoked and expired rows are kept as audit history rather than deleted.

Rules enforced by `access_tokens.py`:

- **Limits.** Lifetime is bounded by `PRR_PERSONAL_TOKEN_MAX_LIFETIME_DAYS` (default 90),
  and the live-token count by `PRR_PERSONAL_TOKEN_MAX_ACTIVE` (default 5). Both are
  registry entries in [`registry.py`](../../apps/configuration/registry.py), read with
  `runtime.get`. Lowering the active limit does not revoke tokens already issued. Creation
  rate is limited by `PersonalAccessTokenCreateThrottle` in
  [`throttles.py`](../../apps/api/throttles.py), using `PRR_PERSONAL_TOKEN_CREATE_RATE` (default `10/hour`).
- **Locking.** Create and rotate lock the owner row before counting live tokens, so
  concurrent creates cannot exceed the limit. The PostgreSQL race test covers this.
- **Duplicate names.** A second live token with the same case-insensitive name for one
  person is a field error, enforced both in application code and by the partial unique
  constraint `api_unique_live_pat_name_per_user`.
- **Rotation.** A revoked token cannot be rotated. The replacement's lifetime is the smaller
  of the old token's lifetime (rounded up to whole days) and the current maximum. The old
  token is revoked before the replacement is created, and the capacity check excludes the
  token being replaced, so rotating an expired token cannot bypass the limit.
- **Revocation.** Revoke marks the row and writes an audit entry only on the first call;
  an already revoked row returns 204 without a second audit row.
- **Audit.** `identity.personal_api_token_created`, `..._rotated` (with `replaced_prefix`),
  and `..._revoked` record the name and prefix. The secret does not appear in the audit row
  or in any list response.

Token callers are not refused silently. `PersonalAccessTokenPermission` admits them so that
each lifecycle operation can call `human_only_handoff(...)` with
`required_role="role_mapped_staff"` and return the explicit handoff. Session callers must
pass the staff permission. Browser session writes are CSRF-protected, which
`test_session_mutations_require_csrf` covers.

## Authentication

`PersonalAccessTokenAuthentication` in [`apps/api/authentication.py`](../../apps/api/authentication.py)
handles the `Authorization: Token prr_pat_...` header. A header that does not carry the
marker is left to other authenticators. For a marked token, the code looks up the row by
prefix and compares the hash with `hmac.compare_digest`. Then it checks, in order:

1. The row exists and the hash matches. Otherwise the code is `invalid_token`.
2. The token is not revoked. Otherwise the code is `token_revoked`.
3. The token has not expired. Otherwise the code is `token_expired`.
4. The owner is active. Otherwise the code is `invalid_token`.

The three distinct codes let a client tell an expired or revoked credential apart from a
wrong one; the CLI maps them to a message that points the holder back to the Agent access
screen. `last_used_at` is written only when it is older than
`PRR_PERSONAL_TOKEN_LAST_USED_WINDOW_SECONDS` (default 60, bounded to 0 through 3600 seconds
in the registry), through a conditional update, so a busy agent does not write on every call.

A token does not outlive its owner's staff role. Authorization is re-derived on each use:
`test_personal_token_cannot_outlive_google_group_removal` shows that a token request
triggers the owner's Google group lookup, and that a removed group membership returns 403.
The group recheck itself lives in the identity layer ([Google identity](google-identity.md)).

Migration history: the upgrade that retired the legacy staff tokens revokes them and keeps
scoped service tokens, and the old plaintext self-service route is removed
(`test_upgrade_revokes_legacy_staff_tokens_but_keeps_service_tokens`,
`test_legacy_plaintext_self_service_route_is_removed`).

## Hosted MCP and shared identities

Rule 11 of the compliance rules divides MCP access in two. Hosted `/mcp` accepts either an
attributed personal token or the separately provisioned read-only nonstaff identity. Only
the attributed personal token may call the gated draft and proposal tools. The shared
identity can read; it cannot take a gated action. This keeps every gated write tied to a
named person.

```mermaid
sequenceDiagram
    participant Client as MCP client
    participant Edge as Hosted MCP middleware
    participant API as Staff API (Django)
    participant Tool as MCP tool
    Client->>Edge: HTTP request with Authorization: Token
    Edge->>API: list_capabilities preflight, same credential
    alt credential accepted
        API-->>Edge: 200
        Edge->>Tool: MCP handshake and tool call
        Tool->>API: staff REST primitive, same credential
    else rejected or unreachable
        API-->>Edge: 401, 403, or 5xx
        Edge-->>Client: 401 Authentication required, or 503
    end
```

Caption: the credential is validated by Django before any MCP handshake or tool runs, and
the same credential is forwarded to each REST call so attribution and role checks stay
with the caller.

- **Preflight.** `StaffTokenAuthenticationMiddleware` in
  [`integrations/mcp/hosted.py`](../../integrations/mcp/hosted.py) rejects requests whose
  `Authorization` header is not a `Token` scheme with 401 before any Django work. It then
  calls a safe read through the in-process Django stack. A staff-API rejection becomes 401,
  and an authentication-service fault becomes 503. Both responses are `no-store`.
- **Gated tools.** `PRRClient` in [`integrations/mcp/client.py`](../../integrations/mcp/client.py)
  records whether the presented credential carries the `prr_pat_` marker. Each gated write
  method first calls `_require_attributed_personal_token`, which raises a `PermissionError`
  for any other credential. The stdio server registers only read methods, so the shared
  identity has no write path there either.
- **Shared identity.** The read-only MCP principal is provisioned by
  [`apps/records/service_identities.py`](../../apps/records/service_identities.py) with the
  single direct permission `records.read_staff_api`. Its row must be an exact match: not
  staff, not superuser, no usable password, no groups, and no other direct permission.
  Provisioning refuses to repurpose an account that does not meet that shape. Rotation
  replaces only its DRF token.
- **Human-only operations.** Approving, queueing, sending, and similar actions remain
  human-only handoffs for both credential kinds ([MCP](../integrations/mcp.md)).

Tests pin the boundary: `test_shared_readonly_identity_is_rejected_by_every_write_tool`
calls each gated tool with the shared token and asserts every call errors without writing
a correspondence or task note, and `test_missing_invalid_expired_and_revoked_tokens_fail_before_a_tool_runs`
asserts the preflight rejects bad credentials before any tool executes.

Secrets are kept out of the repository. Credential values are created at runtime and
shown once; source, `.env` templates, logs, and query strings carry only placeholder forms
such as `prr_pat_…` in documentation. `test_rejected_token_is_never_written_to_mcp_or_application_logs`
guards the logging side.

## Change guidance

- **Do not change the presented format or the hash function casually.** Authentication
  parses the prefix as exactly 12 characters and compares a SHA-256 of the full string.
  Changing either invalidates every stored token.
- **New limit or policy knob.** Add a `SettingSpec` in `registry.py` and read it with
  `runtime.get`. Do not read a `settings.PRR_*` value.
- **Operation reachable by token callers.** Its capability row is part of the
  [agent parity](agent-parity.md) catalog. The scope check that matters is the permission
  class: a token caller is admitted only to reach `human_only_handoff`, so a human-only
  operation must call that handoff before any effect.
- **Gated MCP write tool.** The gate is `_require_attributed_personal_token` in the client,
  which keeps the tool off the stdio registry. Extend the shared-identity rejection test
  rather than relying on the client check alone.
- **Focused tests.** `test_personal_api_tokens` covers lifecycle, authorization, and role
  revalidation. `test_personal_api_tokens_concurrency` covers the active limit under races.
  Run the concurrency lane only when you change the locking or the count. Use
  `test_agent_capabilities` when you change the capability rows, and `test_hosted_mcp` and
  `test_mcp_write_tools` when you change the hosted gate.
- **Screen confirmations.** `frontend/src/pages/CredentialConfirmations.test.tsx` holds the
  regression checks for destructive credential actions, including confirmation before
  rotating a personal token in the Agent access screen. The screen does not enforce the
  rule, so a change that drops the confirmation is a UI regression only; the API still
  authorizes the call. Run `cd frontend && bun run test -- src/pages/CredentialConfirmations.test.tsx`.
- **Minimal validation.** `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_personal_api_tokens --settings=config.test_settings`.
  The concurrency label is `apps.api.tests.test_personal_api_tokens_concurrency`.
