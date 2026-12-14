---
type: Architecture
title: Integration Identities and Least Privilege
description: Map of the service identities each integration uses (the delegated intake mailbox, the Vault service identity, the Aware service identity, and the shared read-only MCP identity), the least-privilege scope each holds, and how each one fails closed. Covers exact-scope Django principals, reserved Gmail transport accounts, token rotation, and the tests that guard them.
tags: [architecture, security, identity, service-accounts, mcp, gmail, vault, aware, rbac, least-privilege]
openwiki:
  roles: [architecture, operations]
  change_kinds: [identity, permission-scope, provisioning, token-rotation]
  source_paths: [apps/records/service_identities.py, apps/api/resources/integration_identities.py, apps/records/management/commands/provision_mcp_readonly.py, apps/api/permissions.py, apps/correspondence/transport.py, apps/correspondence/gmail_sync.py, apps/correspondence/receiving.py, apps/correspondence/services.py, apps/integrations/gmail/client.py, apps/integrations/vault/client.py, apps/integrations/avigilon/client.py, apps/configuration/verification.py, integrations/mcp/server.py, integrations/mcp/hosted.py, integrations/mcp/client.py, integrations/mcp/tools.py]
  symbols: [INTEGRATION_IDENTITY_DEFINITIONS, provision_integration_identity, is_exact_service_identity_row, is_exact_mcp_identity, is_exact_outbound_identity, is_exact_inbound_identity, require_exact_outbound_identity, require_exact_inbound_identity, system_transport_principal, system_inbound_principal, IntegrationIdentityProvisionError, verify_configuration, vault_credentials, _config, _session_cookie, StaffTokenAuthenticationMiddleware, PRRClient]
  test_paths: [apps/api/tests/test_integration_identities.py, apps/api/tests/test_mcp_write_tools.py, apps/api/tests/test_legacy_transport_removal.py, apps/api/tests/test_security_boundaries.py, apps/correspondence/tests/test_internal_gmail_sender.py, apps/correspondence/tests/test_internal_gmail_poller.py, apps/integrations/avigilon/tests/test_session.py, apps/integrations/avigilon/tests/test_client_security.py, apps/integrations/avigilon/tests/test_bookmarks.py]
  invariants:
    - "A Django-stored integration principal has no staff or superuser flag, no usable password, no group membership, and exactly one direct permission."
    - "The Gmail transport accounts are reserved: they are provisioned by migrations, carry no API token, and cannot receive one through the provisioning path."
    - "A token-backed integration request is honored only while its presented token is still current."
    - "Provisioning never repurposes an account that has interactive or extra access."
    - "Every integration fails closed; the anonymous public request POST is the sole anonymous business operation."
    - "The shared stdio and shared hosted MCP identity holds only records.read_staff_api; the hosted MCP exposes exactly five gated draft or proposal tools, and only attributed personal tokens may call them."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_integration_identities apps.correspondence.tests.test_internal_gmail_sender --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-07T08:18:29.136Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-a85bceea45fffe15ec230f0b
    resource: repo://apps/api/handoffs.py
  - id: openwiki-source-30681c2b5e980e313434f901
    resource: repo://apps/api/permissions.py
  - id: openwiki-source-220547d1b732a50b4bc680dd
    resource: repo://apps/api/tests/test_security_boundaries.py
  - id: openwiki-source-cf8cc268984b6123d74bc89c
    resource: repo://apps/configuration/verification.py
  - id: openwiki-source-be72b5a8c365c726d9de0f0e
    resource: repo://apps/correspondence/gmail_sync.py
  - id: openwiki-source-a41b64e4a785088dfcf64942
    resource: repo://apps/correspondence/receiving.py
  - id: openwiki-source-682f11d617421566e93c2aa0
    resource: repo://apps/correspondence/services.py
  - id: openwiki-source-7917d9cfae75a4e95c2b3375
    resource: repo://apps/correspondence/transport.py
  - id: openwiki-source-1c7f4058dc06b793fdd2a251
    resource: repo://apps/integrations/avigilon/client.py
  - id: openwiki-source-e7330dec6f8ae693a0e02064
    resource: repo://apps/integrations/avigilon/tests/test_client_security.py
  - id: openwiki-source-621206b723c1d261dcc15e43
    resource: repo://apps/integrations/avigilon/tests/test_session.py
  - id: openwiki-source-bb507027372bbc44aa4d1acd
    resource: repo://apps/integrations/gmail/client.py
  - id: openwiki-source-a9b519e6225fa6a8b75ec5fb
    resource: repo://apps/integrations/vault/client.py
  - id: openwiki-source-ab81fa5784f18c3bc6afc20a
    resource: repo://apps/records/management/commands/provision_mcp_readonly.py
  - id: openwiki-source-4a32d55d851a78c30f32bffc
    resource: repo://apps/records/service_identities.py
  - id: openwiki-source-2ec205c58941db7b43afb1f9
    resource: repo://apps/records/triage.py
  - id: openwiki-source-6cccc7f79693d07e3f3f67b7
    resource: repo://docs/gmail-transport.md
  - id: openwiki-source-7501e61db97f4591cd581692
    resource: repo://docs/security.md
  - id: openwiki-source-4dfffceb48cab543949ebbd4
    resource: repo://integrations/mcp/client.py
  - id: openwiki-source-a66ef17a20ad1f89bfa9db10
    resource: repo://integrations/mcp/hosted.py
  - id: openwiki-source-46739b00d1843a9bb8ce055d
    resource: repo://integrations/mcp/server.py
  - id: openwiki-source-ff1924affe0fcfa99a5aae4b
    resource: repo://integrations/mcp/tools.py
generated: { by: "openwiki/0.9.0", at: "2026-12-07T08:18:29.136Z" }
---

# Integration Identities and Least Privilege

Four named integrations act without a person at the keyboard: the delegated intake
mailbox, the Vault service identity, the Aware service identity, and the shared read-only
MCP identity. Each holds the narrowest scope its job needs, and each fails closed: when an
identity cannot be verified or its scope is not exact, the integration stops or degrades to
human work rather than proceeding. The only anonymous business operation in the system is
the public request intake POST, which is write-only, rate-limited, and echoes no personal
data.

The identities are not all held the same way. The shared MCP identity and the two Gmail
transport accounts are Django user rows whose scope is checked in the application. The
intake mailbox and Vault identities are keyless Google delegations, and the Aware identity
is a sign-in to a third-party system. Each of those is described below by role only; this
page does not record account addresses, account IDs, or where credentials are stored.

## Identity map

| Identity (role) | How it is held | Scope it holds | Enforced by |
|---|---|---|---|
| Delegated intake mailbox | Keyless Google delegation to the one configured staff mailbox; no private key in deployment | Gmail send and modify, on that mailbox only | [`apps/integrations/gmail/client.py`](../../apps/integrations/gmail/client.py), `verify_configuration()` |
| Gmail outbound and inbound transport principals | Non-login Django user rows provisioned by migrations `0013` and `0014` | Exactly one permission each: deliver outbound correspondence, or submit inbound correspondence; no token | [`apps/records/service_identities.py`](../../apps/records/service_identities.py) |
| Vault service identity | Keyless impersonation of a dedicated service identity that acts as a configured Vault administrator account | Vault e-discovery plus read-only Cloud Storage; Vault privileges limited to matters, holds, searches, and exports | [`apps/integrations/vault/client.py`](../../apps/integrations/vault/client.py) |
| Aware service identity | A dedicated Aware service account that signs in with a password held in application secrets | Only the adapter's operations: sign-in, device and group reads, timeline reads, and bookmark create, read, and delete | [`apps/integrations/avigilon/client.py`](../../apps/integrations/avigilon/client.py) |
| Shared read-only MCP identity | A non-staff Django user provisioned by `provision_mcp_readonly` | Exactly `records.read_staff_api` | `is_exact_mcp_identity` in [`apps/api/permissions.py`](../../apps/api/permissions.py) |

Vault and Aware permissions are not defined in this repository. The repository defines what
each adapter is allowed to call, and it limits how each identity may be used.

## Django-stored principals: exact scope

`is_exact_service_identity_row()` in [`service_identities.py`](../../apps/records/service_identities.py)
is the one shared check. It rejects an inactive user, a staff or superuser account, a user
with a usable password, a user in any group, and any user whose direct permissions are not
exactly the one permission it expects. The three permission constants it checks are:

- `records.read_staff_api` (`MCP_PERMISSION`) for the MCP identity.
- `correspondence.deliver_outbound_correspondence` (`OUTBOUND_PERMISSION`) for the outbound
  Gmail principal.
- `correspondence.submit_inbound_correspondence` (`INBOUND_PERMISSION`) for the inbound Gmail
  principal.

`apps/api/permissions.py` calls `is_exact_mcp_identity()` for non-staff callers. The exact
MCP identity may make safe-method reads on views that allow read-only agents. For a
human-only action, it reaches the view and receives a 403 `human_approval_required` handoff
from `apps/api/handoffs.py` instead of performing the action.

### Provisioning

`provision_integration_identity()` is the only sanctioned path that creates or rotates a
token for a named integration. It runs in a transaction and accepts only an identity ID from
`INTEGRATION_IDENTITY_DEFINITIONS`. The one registered definition today is the read-only
MCP identity.

- A new account is created active, non-staff, non-superuser, with an unusable password.
- An existing account is reused only if it has no staff or superuser flag, no password, no
  group, and no permission other than the target. Otherwise the call raises
  `IntegrationIdentityProvisionError` with `unsafe_existing_account`, and the operator must
  choose a new integration-specific name.
- Creating a token when one already exists fails with `token_exists`. Rotation deletes the
  old token and issues a new one. `require_existing_token` makes rotation fail with
  `token_missing` when there is nothing to rotate.
- The two reserved Gmail transport usernames can never receive a token through this path.

The management command `provision_mcp_readonly` calls this function. The staff API resource
in [`apps/api/resources/integration_identities.py`](../../apps/api/resources/integration_identities.py)
reports each definition's status through `integration_identity_statuses()`. That status
view reports whether each account's scope is valid and never loads token key values.

```mermaid
flowchart TD
    A[provision_integration_identity] --> B{Existing account?}
    B -- no --> C[Create non-staff user with unusable password]
    B -- yes --> D{Only target permission, no password, staff, or groups?}
    D -- no --> E[unsafe_existing_account]
    D -- yes --> F[Grant target permission]
    C --> F
    F --> G{Token exists?}
    G -- yes, not rotating --> H[token_exists]
    G -- yes, rotating --> I[Delete old token, create new token]
    G -- no --> J{Rotating with require_existing_token?}
    J -- yes --> K[token_missing]
    J -- no --> L[Create token]
```

Caption: the provisioning decision path. Reserved transport usernames are refused before
this path starts.

### Gmail transport principals

The outbound and inbound Gmail workers run under named, scoped Django principals, not a
shared admin account. Migrations provision both rows
(`apps/correspondence/migrations/0013_system_outbound_transport.py` and
`0014_gmail_inbound_poller.py`).

- `system_transport_principal()` in [`transport.py`](../../apps/correspondence/transport.py)
  and `system_inbound_principal()` in [`gmail_sync.py`](../../apps/correspondence/gmail_sync.py)
  load the row and refuse it when its scope is not exact.
- `require_exact_outbound_identity()` and `require_exact_inbound_identity()` are called at
  send, poll, and receipt time in `apps/correspondence/services.py`,
  `apps/correspondence/receiving.py`, and `apps/records/email_intake.py`. With no credential,
  they accept only the reserved system row. With a credential, the credential must be a
  current token for that same user (`_current_presented_token`), so a revoked token fails even
  when the account still has its permission.
- Readiness checks call these loaders, so an unsafe transport principal makes correspondence
  readiness report `not_ready` ([correspondence operations](../domain/correspondence.md#operations-and-readiness)).

## Delegated intake mailbox

The intake mailbox is the Gmail staff mailbox that requester correspondence is sent from and
polled from. [`docs/gmail-transport.md`](../../docs/gmail-transport.md) and the Gmail client
describe the same keyless model.

- Production exchanges the container's AWS runtime identity for a Google Workload Identity
  federated credential, impersonates a dedicated service account, and delegates only as the one
  configured mailbox. `_credentials()` refuses a private-key file whenever Django `DEBUG` is off.
- The granted scopes are exactly Gmail send and Gmail modify. Modify is needed to apply the
  processed label after durable receipt.
- `verify_configuration()` checks the credential, the pinned delegated subject, the two scopes,
  and the mailbox profile. It never calls send. The settings save path runs the same check and
  marks the identity unverified on failure, without refusing the save
  (`apps/configuration/verification.py`).
- The inbound poller reads only messages added to the Inbox from a durable history checkpoint,
  or from a bounded lookback when the checkpoint is missing. Non-production polling is limited
  to the environment's own label, so an isolated test cannot consume a production reply.
- Messages from configured blocked sender domains are retained and reviewed, but they cannot
  match or create a request automatically.

## Vault service identity

The Vault client is the automated collection engine. Its identity is a keyless delegation with
the e-discovery and read-only Cloud Storage scopes, acting as a configured Vault administrator
account (see [Collection and Vault](../domain/collection-and-vault.md)).

- `vault_credentials()` impersonates the configured target identity when one is set. Outside
  debug, a local key file is forbidden, and a missing target fails with `VaultUnavailable`. The
  same credential serves Vault and Cloud Storage downloads.
- The administrator account should hold only the Vault privileges the flow needs: manage
  matters, holds, searches, and exports. The client's docstring states this as the intended
  grant.
- Unattended Vault use is limited to two actions: the automatic intent counts of Gmail, Drive,
  and Chat, and, only in automatic trust-scope mode, the export of a finished scoping session's
  count. Counts never hold, collect, change status, or reach a requester. Drive and Chat are
  counted with a count-only export that is never downloaded and is deleted once read. Do not
  widen either action ([`AGENTS.md`](../../AGENTS.md) rule 11).
- Vault refusals are classified. A 429 is treated as a wait, not as a failure of the work.

## Aware service identity

Aware (Avigilon Alta Video) is the camera system. The Aware identity places preservation holds,
which are one bookmark per camera with no expiry ([Footage](../domain/footage.md)).

- The adapter signs in with the service account's credential. The resulting session cookie is
  sealed and shared through the Django cache, so web, worker, and beat processes reuse one
  session. Sign-in is serialized by a cache lock. A 401 causes one fresh sign-in and one retry.
  A 403 is never retried.
- Failures raise `AltaError`. Neither the password nor the session cookie is written to a log
  record or an exception message, and an unusable cache fails closed rather than signing in
  per process.
- The bookmark operations are the only writes. Bookmark deletion is reached only from the
  footage release and exclusion paths in `apps/records/triage.py`, which run after their
  evidence commits.
- When Aware is unconfigured, unreachable, or refuses the identity, holds degrade to urgent
  manual instructions for facilities. They never become silent and never become expired
  ([`AGENTS.md`](../../AGENTS.md) rule 7).

## Shared MCP identity and hosted reads

The MCP layer is documented in [MCP server](../integrations/mcp.md). Its identity rules are:

- **Standalone stdio** (`integrations/mcp/server.py`) requires `PRR_BASE_URL` and
  `PRR_API_TOKEN` and registers only the shared read tools. Its client sends only GET
  requests (`PRRClient._get`) and the write-tool allowlist is off.
- **Hosted `/mcp`** (`integrations/mcp/hosted.py`) first requires an `Authorization: Token`
  header. `StaffTokenAuthenticationMiddleware` then calls the capabilities read through the
  Django stack. An invalid or revoked token returns 401 before the MCP handshake. An unavailable
  authentication service returns 503. Each request uses a per-request client that forwards the
  caller's own credential, so Django remains the only authority.
- The five gated draft and proposal tools are `psd_prr_acknowledgment_draft`,
  `psd_prr_clarification_letter_draft`, `psd_prr_collection_task_notes_propose`,
  `psd_prr_exemption_citations_suggest`, and `psd_prr_decision_batch_propose`. They are
  registered only when `include_write_tools` is set. Each calls `_require_attributed_personal_token()`,
  so the shared MCP identity is refused before any REST call. None of the five can approve,
  send, decide, or change legal state. The `propose_decision_batch` tool stores a proposal that a
  person approves in the staff UI ([decision batches](../domain/decision-batches.md)).
- The shared MCP identity may use the eight shared reads on hosted `/mcp`. Role-gated record
  and decision-batch reads require a personal token.

## Anonymous boundary and fail-closed rules

- The only anonymous API routes are the public intake route and the staff login route
  (`apps/api/tests/test_security_boundaries.py`). Public intake is the one anonymous business
  operation. It accepts a single write-only POST, is rate-limited, and returns only the new
  request number ([Security model](../../docs/security.md)).
- Every integration path fails closed. An unverified Google identity, an unset Vault or Aware
  setting, a non-exact principal, or a stale or revoked token stops the call or moves the work to
  human handling. No path substitutes a broader identity.
- Tokens never appear in source, `.env.example`, logs, or query strings. The MCP credential
  must travel over HTTPS, and it must not be reused for a human staff account.

## Invariants and change guidance

- **Adding a new integration identity.** Add an `IntegrationIdentityDefinition` to
  `INTEGRATION_IDENTITY_DEFINITIONS`. Its permission must already exist, and the check must go
  through `is_exact_service_identity_row`. Do not write a looser check in a caller. Put the caller
  test beside the MCP tests in `apps/api/tests/test_mcp_write_tools.py`.
- **Changing a transport principal.** The usernames, permissions, and migration rows form one
  contract. Changing one without the others breaks `require_exact_*` at send or poll time, and
  readiness reports it. Pair the change with a migration and the transport tests.
- **Changing token behavior.** `provision_integration_identity` is the only sanctioned way to
  create or rotate a token. Do not create `Token` rows elsewhere.
- **Changing the Google, Vault, or Aware identity.** Change the configured value in the
  application, not in source or deployment files. Run the verification check for that identity
  and keep the scope at the minimum the adapter uses.
- **Scope boundary.** This page covers the principal rules. The MCP tools are in
  [MCP server](../integrations/mcp.md), the capability catalog is in [agent parity](agent-parity.md),
  and human staff identities are in [Google identity and RBAC](google-identity.md) and
  [personal access tokens](personal-access-tokens.md).

## Focused tests

- `apps/api/tests/test_integration_identities.py`: provisioning, rotation, unsafe accounts, and status.
- `apps/api/tests/test_legacy_transport_removal.py`: identity definitions and removed transport paths.
- `apps/api/tests/test_mcp_write_tools.py`: the gated MCP write tools and the personal-token requirement.
- `apps/api/tests/test_security_boundaries.py`: the anonymous-route allowlist.
- `apps/correspondence/tests/test_internal_gmail_sender.py`: the outbound principal's exact-scope,
  tokenized-row, and reserved-username checks.
- `apps/correspondence/tests/test_internal_gmail_poller.py`: the same checks for the inbound principal.
- `apps/integrations/avigilon/tests/test_session.py` and `test_client_security.py`: shared sign-in,
  retry, lock, and no-secret-in-logs behavior.

Minimal validation:
`PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_integration_identities apps.correspondence.tests.test_internal_gmail_sender --settings=config.test_settings`.

## Related concepts

- [Agent parity](agent-parity.md): the capability rules the MCP identity is subject to.
- [MCP server](../integrations/mcp.md): the read-only and hosted clients that use the MCP identity.
- [Requester correspondence](../domain/correspondence.md): the outbound and inbound transports that depend on the reserved principals.
- [Collection and Vault](../domain/collection-and-vault.md) and [Footage](../domain/footage.md): the Vault and Aware workflows these identities serve.
- [Google identity and RBAC](google-identity.md): how human staff identities are authenticated, which these non-human principals deliberately bypass.
- [Personal access tokens](personal-access-tokens.md): the attributed staff tokens that the gated MCP tools require.
