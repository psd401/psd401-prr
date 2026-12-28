---
type: Architecture
title: Google Workspace Staff Identity
description: Direct Google Workspace OIDC sign-in for staff, group-derived and directly granted application roles, per-request role revalidation, the last-admin guard, the keyless read-only group and directory readers, and the local-only password path.
tags: [architecture, authentication, sso, google, rbac, security, authorization]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-6c33fa160702f79b0a327022
    resource: repo://apps/api/auth_backends.py
  - id: openwiki-source-d5814ad4a444eed6cd1a97d1
    resource: repo://apps/api/case_scope.py
  - id: openwiki-source-8ef220876f3ec8cf55cee065
    resource: repo://apps/api/identity.py
  - id: openwiki-source-4af2df86040577c7e3723ead
    resource: repo://apps/api/middleware.py
  - id: openwiki-source-ecd5d4d68eaad61a0402b5b8
    resource: repo://apps/api/models.py
  - id: openwiki-source-238165e1a15886b431d887d1
    resource: repo://apps/api/oidc.py
  - id: openwiki-source-30681c2b5e980e313434f901
    resource: repo://apps/api/permissions.py
  - id: openwiki-source-dc383aa72429cd7f97d9e046
    resource: repo://apps/api/resources/identity_config.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-3ee89888f7432ffbb162d2df
    resource: repo://apps/api/tests/test_google_identity_infrastructure.py
  - id: openwiki-source-8a02985d0b209b90c3b742ce
    resource: repo://apps/api/tests/test_no_password_sign_in_outside_local.py
  - id: openwiki-source-509b78a99c04892a0b53fdee
    resource: repo://apps/configuration/management/commands/recover_sign_in_setting.py
  - id: openwiki-source-a8ccd2948155386224358976
    resource: repo://apps/configuration/migrations/0004_retire_break_glass_switches.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-81ec69d3e1e6ed250a3faddf
    resource: repo://apps/configuration/runtime.py
  - id: openwiki-source-61576f862b5b74c070832d02
    resource: repo://apps/configuration/services.py
  - id: openwiki-source-285b068f9a0b0da471e35a9c
    resource: repo://apps/configuration/signin.py
  - id: openwiki-source-cf8cc268984b6123d74bc89c
    resource: repo://apps/configuration/verification.py
  - id: openwiki-source-b7e1cdd78dea32cba23fbcfb
    resource: repo://apps/correspondence/authorization.py
  - id: openwiki-source-adc0903d23427593b8028f67
    resource: repo://apps/records/directory.py
  - id: openwiki-source-c282c057e49b69e6eb0913a4
    resource: repo://apps/work_queue/authorization.py
  - id: openwiki-source-0ccdc588ce5513c8041de2be
    resource: repo://apps/work_queue/services.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
  - id: openwiki-source-dcaf88e74f4edde4b525f0b9
    resource: repo://docs/compliance-rules.md
  - id: openwiki-source-7501e61db97f4591cd581692
    resource: repo://docs/security.md
  - id: openwiki-source-ae5bde1a24904b39d3c8761d
    resource: repo://infra/terraform/google-identity/main.tf
  - id: openwiki-source-1630363a87708fe2a476fe0c
    resource: repo://infra/terraform/google-identity/versions.tf
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Google Workspace Staff Identity

Staff sign in with their district Google Workspace account through direct OIDC.
In Google mode there are no passwords: the password backend answers only on a
developer's machine in local mode. Authorization stays inside the application.
Administrators map Workspace groups, and in narrow cases named addresses, to five
stable application roles. Those roles are re-derived from Google while sessions
are live. The only Google access used for authorization is a keyless, read-only
lookup of whether a named user is a direct member of a configured group (compliance
rule 12). A separate keyless, read-only directory reader supplies names and
addresses for lookup only and never grants a role.

## Architecture Decision

The system uses **direct Google Workspace OIDC** for staff authentication and
keeps authorization in the application. There is no separate identity broker:
the district has one identity provider, every account already uses Google
two-factor sign-in, and a second control plane would add complexity without
capability. See [ADR 0001](../../docs/decisions/0001-google-workspace-identity.md)
for the full rationale, including its 2026-12-18 note that removed the
incident-only break-glass password backend.

## Roles

Five stable roles are defined by the `StaffRole` enum in
[`apps/api/models.py`](../../apps/api/models.py). Each one is a capability bundle,
not a job title, and administrators attach them to people only through the
mechanisms described below.

| Role | Permissions |
|------|-------------|
| **Records Officer** | Transition requests and make the other statutory determinations. Holds legal authority. |
| **Intake Clerk** | Submit staff intake through the `intake` action on the request resource, shared with the Records Officer. Not in `WORKFLOW_STAFF_ROLES` (`apps/api/identity.py`), so it is not a general workflow role and cannot browse request PII after submission. |
| **Department Liaison** | Work assigned cases: collection tasks, correspondence drafts, and work items assigned to them (see [liaison case scope](#liaison-case-scope)). |
| **Reviewer** | Review and redact records and apply exemption citations. |
| **Application Admin** | Configure group mappings and direct grants, district settings, and the identity configuration. Controls configuration but cannot perform statutory actions. |

Roles are mutually independent. An Application Admin cannot approve, queue, or
transition legal correspondence, and holding Application Admin never implies
Records Officer authority.

Roles are checked in two places: a per-view role matrix (`role_permissions` or
`allowed_roles`) enforced by `IsStaffOrReadOnlyAgent` in
[`apps/api/permissions.py`](../../apps/api/permissions.py), and, for human-only
actions, a locked re-check in the service layer described under
[Locked authority checks](#locked-authority-checks). Matrices are allowlists, so
an action added without an explicit role entry is not reachable by default.

### Group mappings and shared role groups

A `GoogleGroupRoleMapping` row (`apps/api/models.py`) ties one existing Workspace
group to one role. Its group address must use a domain in the
`PRR_GOOGLE_GROUP_ALLOWED_DOMAINS` setting. The table is unique per (role, group)
pair, so one group may be mapped to several roles. Group separation is an
operational governance choice rather than an application constraint. Each role
still needs its own audited mapping row, so Application Admin authority never
implicitly grants Records Officer authority. The application enforces the audit
trail and role independence however many groups hold each role.

### Direct role grants

A `DirectStaffRoleGrant` (`apps/api/models.py`) gives one exact Workspace address
one role when that person belongs to no syncable group. It is the exception to
group-based governance and is held to a higher bar:

- The address must be in the district's Workspace sign-in domain, and the
  reason must be at least 20 characters. The reason is stored for access reviews.
- A grant is additive. It is unioned with group-derived roles and can never
  subtract one.
- Deactivating a grant removes its role at the holder's next refresh, the same as
  losing group membership.
- Grants are application records about a named person, not Google facts, so they
  do not call any Google API (`direct_roles_for_email` in `apps/api/identity.py`).

### Last-admin guard

Application Admin can arrive through a group mapping or a direct grant, so the
lockout guard in [`apps/api/resources/identity_config.py`](../../apps/api/resources/identity_config.py)
counts both. Deactivating, retyping, or deleting the last active Application Admin
mapping is refused, and so is the same change to the last active Application Admin
grant. The guard is evaluated under row locks. Direct grants are additive, so they
never subtract an Application Admin role, and no grant bypasses this guard.

Creating or changing a mapping or grant that hands out the Records Officer role
additionally requires that the acting user already holds Records Officer authority.

### Liaison case scope

A Department Liaison is limited to cases represented by their own work.
`scope_case_queryset()` in [`apps/api/case_scope.py`](../../apps/api/case_scope.py)
filters a case queryset to requests that have either a `collection_tasks__assigned_to`
row for the user, or a `WorkItem` assigned to the user with a work kind in
`LIAISON_CASE_WORK_KINDS` (`collection` and `correspondence_draft`). Users who also
hold the Records Officer role are not narrowed. The request, correspondence, and
work-item resources in `apps/api/resources/` apply the scope when they build their
querysets. Work-item assignment is further limited in
[`apps/work_queue/services.py`](../../apps/work_queue/services.py); see the
[work queue](../domain/work-queue.md#mutations-and-idempotency).

Focused checks:

- A liaison sees only assigned requests and correspondence:
  `apps/api/tests/test_correspondence.py::test_liaison_sees_only_assigned_request_correspondence`.
- A liaison reads and writes notes only on assigned cases:
  `apps/api/tests/test_case_notes_api.py`.
- Assigned draft work opens its case workspace:
  `apps/api/tests/test_case_workspace.py::test_liaison_with_assigned_draft_work_can_open_its_case_workspace`.
- Task and request visibility is role-scoped:
  `apps/api/tests/test_staff_roles.py::test_liaison_only_sees_tasks_and_requests_assigned_to_them`.

## Sign-in and provisioning

### Authentication flow

Sign-in is an OIDC authorization-code exchange. `StaffOIDCBackend` validates the
ID token, then resolves roles from the directory and the grant table, and only
then provisions or updates the local user.

```mermaid
sequenceDiagram
    participant B as Staff browser
    participant G as Google sign-in
    participant O as OIDC backend
    participant I as Identity module
    participant D as Cloud Identity groups API
    participant A as Application database
    B->>G: Authorization request
    G-->>B: Redirect to callback with code
    B->>O: Callback with code
    O->>G: Exchange code for ID token
    O->>O: Check issuer, audience, and azp
    O->>I: Validate sub, email, hd, and email_verified
    I->>A: Read direct grants for the address
    I->>D: Direct membership lookup for each active mapping
    D-->>I: Member or not found
    I->>A: Provision user and replace managed role groups
    O-->>B: Session carrying the resolved roles
```

Caption: the sign-in callback validates the token, resolves roles from both
sources, and provisions the user only if at least one role resolves. A sign-in
that began on an upload invitation page is the one exception: it verifies only
the invitation and grants no role.

The backend in [`apps/api/oidc.py`](../../apps/api/oidc.py) checks, in order:

- **Issuer, audience, and presenter.** The issuer must be a Google accounts issuer,
  the configured client ID must be in the audience, and the authorized presenter
  (`azp`), when the token carries one, must equal the client ID. This prevents
  token reuse from another client.
- **Verified email, immutable subject, and hosted domain.** `validate_google_claims`
  in [`apps/api/identity.py`](../../apps/api/identity.py) requires a `sub`, a
  verified email, and a hosted-domain (`hd`) claim equal to the configured
  Workspace sign-in domain. Otherwise the sign-in is refused.

The OIDC callback is wired through an early gate that rejects any token without a
`sub`, `email`, and `hd` before the base library can match a user by email.

### Identity key and account linking

The `sub` claim is the identity key. `StaffIdentity.google_subject` is unique and
documented as immutable, and the lookup for returning users is by subject alone.
Email is a mutable attribute. It is used for one purpose only: to find an existing
local account for a first-time Google link. That match happens only when an
administrator has set the one-use `allow_next_google_link` approval on that
account. The approval is consumed on use. Two or more email matches, or any match
without an approval, is refused until an administrator resolves it.

### Just-in-time provisioning

`provision_google_user` creates the local user on first sign-in. The user is
staff-flagged with an unusable password, so no password login exists for them.
Provisioning is refused when the resolved role set is empty, and it is refused for
disabled accounts. On success the user's managed role groups are replaced with the
resolved set, `last_group_check_at` is stamped, and an `identity.google_login`
audit row is written.

## Role resolution and refresh

### Keyless directory lookup

`GoogleGroupDirectory` in `apps/api/identity.py` answers only one question: is this
named user a direct member of this configured group. For each active mapping it
calls the Cloud Identity `groups.lookup` method to find the group, then
`memberships.lookup` for the member's address. A 404 means "not a member". Any other
HTTP, auth, or credential error raises `GoogleDirectoryUnavailable`. The directory
never enumerates group members and never reads groups that are not configured.
Its credential uses only the Cloud Identity read-only scope; the credential
mechanics are under [Keyless group-reader model](#keyless-group-reader-model).

`resolved_roles_for_email` unions the group-derived roles with the direct grants.
Grants are additive, so this can only widen what the directory reports.

### Revalidation during sessions

The application does not trust a session's cached roles for long:

- `StaffIdentityRevalidationMiddleware` in
  [`apps/api/middleware.py`](../../apps/api/middleware.py) re-resolves a Google
  user's roles when the last check is older than `PRR_GOOGLE_GROUP_RECHECK_SECONDS`
  (default 900). If the refreshed set is empty, it revokes the user's sessions and
  returns 403.
- `IsStaffOrReadOnlyAgent` in [`apps/api/permissions.py`](../../apps/api/permissions.py)
  applies the same due-check to API requests and to token-authenticated staff
  calls, so a personal token cannot outlive a group removal.
- `refresh_google_roles` replaces the managed role groups with the freshly resolved
  set, stamps the check time, and writes a `identity.roles_changed` audit row when
  the set changes. Managed role groups are therefore derived state, not something
  edited by hand.

```mermaid
flowchart TD
    R["Authenticated Google user request"] --> C{"Last check older than recheck interval"}
    C -->|No| P["Use stored roles"]
    C -->|Yes| L["Re-resolve roles from groups and grants"]
    L --> U{"Directory reachable"}
    U -->|Yes| N{"Any roles resolved"}
    N -->|No| X["End sessions and deny with 403"]
    N -->|Yes| Y["Apply roles and continue"]
    U -->|No| S{"Last good check older than max stale"}
    S -->|Yes| Z["Middleware ends session and returns 503"]
    S -->|No| K["Continue on stored roles"]
```

Caption: revalidation runs on each due request. A directory outage ends the
session only after the maximum staleness window has passed. The permission layer
behaves differently: past that window it returns 503 for the call but does not end
the session.

### Outage behavior

`PRR_GOOGLE_GROUP_MAX_STALE_SECONDS` (default 1800) bounds how old a membership
answer may be before it is no longer trusted. Once a directory outage outlasts that
window, the revalidation middleware ends the session with a 503, and the permission
layer refuses the call with a 503. Either way, group-dependent staff are not kept
on stale roles. The registry relation that staleness may not be shorter than the
recheck interval is checked on save, from either side.

The exception is a holder of a direct grant. When the directory is unreachable,
`resolved_roles_for_email` lets that person continue on their grants alone. Their
authority was never Google's to answer for, so an outage does not lock them out. The
trade-off is that roles can narrow during an outage, never widen.

### Change propagation

Every mapping or grant change runs `expire_google_authorizations()` in
`apps/api/identity.py`. It clears `last_group_check_at` for every Google identity,
so the next request recomputes roles, and it deletes the sessions of every other
Google principal. The administrator who made the change keeps their own session,
so a multi-row save is not cut off midway. Each write is audited with actor, target,
and the before and after values.

### Locked authority checks

Human-only actions do not trust the role data in the request session alone. The
service layer reloads the actor and checks current roles under row locks, in the
same transaction as the write.

- `lock_authorized_staff()` in [`apps/work_queue/authorization.py`](../../apps/work_queue/authorization.py)
  locks each actor's user row and their group-membership rows, then checks every
  required role. The work-queue mutation services in
  [`apps/work_queue/services.py`](../../apps/work_queue/services.py) call it, so a role
  removed mid-request cannot complete an assignment or disposition.
- `require_current_human_staff()` in
  [`apps/correspondence/authorization.py`](../../apps/correspondence/authorization.py)
  does the same for correspondence, inbound, held-message, and email-intake actions.
  Its `roles=` argument narrows a check to one role, for example Records Officer
  approval.

A session that was valid earlier does not authorize a write after the group
membership has been removed. Focused checks include
`apps/work_queue/tests/test_concurrency.py`,
`apps/api/tests/test_security_remediations.py::test_nonterminal_transition_rechecks_current_officer_authority`,
and `apps/api/tests/test_staff_identity.py::test_attributed_staff_token_cannot_outlive_google_group_removal`.
Run `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.work_queue.tests.test_concurrency apps.api.tests.test_security_remediations --settings=config.test_settings`.

## Configuration

### Settings store

Sign-in and group-lookup values are application-managed settings in
[`apps/configuration/registry.py`](../../apps/configuration/registry.py), not
environment variables. Administrators change them in **Configuration > District
settings** (the "Staff sign-in", "Google identities", "Access", and "Domains"
categories). Group-to-role mappings and direct grants live on **Configuration >
Identity** (`/configuration/identity`). Code reads these values through
`runtime.get()`, so changes take effect without a redeploy (see
[configuration.md](configuration.md)).

| Setting | Purpose |
|---------|---------|
| `PRR_AUTH_MODE` | `google` (default, deployed) or `local` (developer machines only; production refuses it) |
| `PRR_GOOGLE_OIDC_CLIENT_ID` | OAuth client presented to Google |
| `PRR_GOOGLE_OIDC_CLIENT_SECRET` | Write-only and encrypted at rest; never read back |
| `PRR_GOOGLE_HOSTED_DOMAIN` | The only Workspace sign-in domain whose accounts may sign in |
| `PRR_GOOGLE_OIDC_TIMEOUT_SECONDS` | Sign-in request timeout (1 to 30 seconds) |
| `PRR_GOOGLE_GROUP_CREDENTIALS_FILE` | Credential configuration for the group reader; blank uses the container's own identity |
| `PRR_GOOGLE_GROUP_ALLOWED_DOMAINS` | Workspace domains whose groups may be mapped to a role |
| `PRR_GOOGLE_GROUP_RECHECK_SECONDS` | Revalidation interval (default 900, minimum 60) |
| `PRR_GOOGLE_GROUP_MAX_STALE_SECONDS` | Maximum age of a membership answer (default 1800); may not be shorter than the recheck interval |
| `PRR_DIRECTORY_IMPERSONATION_TARGET` | The directory-reader service account the application impersonates for name lookup; blank means lookup knows only people the system has already seen |

Operator-held bootstrap values seed these settings on first import through
`manage.py import_environment_settings`; after that the stored value wins and the
environment is ignored. The import also refuses local sign-in mode on a production
deployment. The sign-in client secret is write-only: it can be replaced or cleared,
never displayed.

The two break-glass switches of the previous design, `PRR_ENABLE_ADMIN` and
`PRR_BREAK_GLASS_PASSWORD_AUTH`, are retired. Migration
`configuration.0004_retire_break_glass_switches` deletes their stored rows (their
change history stays), and on a production deployment it moves a stored `local`
sign-in mode to `google`, recording that change with a reason.

### Lockout guard

Every change to a sign-in key, in either direction, is checked by
[`apps/configuration/signin.py`](../../apps/configuration/signin.py) before it is
saved. The sign-in keys are the sign-in mode, the client ID, the client secret, the
Workspace sign-in domain, and the sign-in timeout. The change is refused if it would
leave no Application Admin able to sign in through either of two doors:

- **Local mode**, on a developer's machine only, where at least one Application
  Admin has a usable password.
- **Google mode**, where a client ID, a client secret, and a sign-in domain are all
  set, and an Application Admin's address is in that domain. The admin count includes
  a direct grant even before its holder has signed in, because provisioning is
  just-in-time.

A production deployment refuses a switch to local mode before the lockout rule is
even consulted, and that refusal is never waived. The refusal names the door it is
counting on, because the check cannot see whether Google will honour the client or
whether the admin is still in the mapped group.

### Break-glass paths

There is no password sign-in on production, and no break-glass password door.

- `DevelopmentAdminRouteMiddleware` in
  [`apps/api/middleware.py`](../../apps/api/middleware.py) returns 404 for the whole
  `/admin/` prefix unless `password_sign_in_allowed()` is true.
- `GatedPasswordBackend` in [`apps/api/auth_backends.py`](../../apps/api/auth_backends.py)
  exchanges a password for a session only under the same test.
- That test is true only when the deployment is `development` and the stored
  `PRR_AUTH_MODE` is `local`. A production deployment refuses a password even if the
  store says local, and an unreadable store refuses too. The gate is read per request,
  so a developer switching modes needs no restart.

When Google sign-in itself is broken, the recovery path is the operator command
`manage.py recover_sign_in_setting` in
[`apps/configuration/management/commands/recover_sign_in_setting.py`](../../apps/configuration/management/commands/recover_sign_in_setting.py).
An operator holding the AWS break-glass role runs it on the host. It changes exactly
one sign-in key through the same save path as the Settings page (history, audit, and
the lockout rule). The change is attributed to a named active Application Admin, and a
secret is read from stdin.

### Local development

Developers run without Google or AWS access by setting the sign-in mode to `local`.
Local mode creates ordinary Django users with the stable roles. When a user has no
managed group roles, `staff_roles()` falls back to `PRR_LOCAL_IMPLICIT_STAFF_ROLES`
(`config/settings.py` reads it from an environment variable, and defaults to all five
roles only under `DEBUG`). Production refuses local mode in the password backend, in
the admin route, and in the settings save and import paths; see
[`docs/security.md`](../../docs/security.md).

## Components

### Backend

| File | Purpose |
|------|---------|
| [`apps/api/oidc.py`](../../apps/api/oidc.py) | OIDC backend: issuer, audience, and presenter checks; runtime-read client settings |
| [`apps/api/identity.py`](../../apps/api/identity.py) | Claim validation, direct-membership lookup, role resolution and sync, provisioning, session revocation |
| [`apps/api/models.py`](../../apps/api/models.py) | `StaffRole`, `StaffIdentity`, `GoogleGroupRoleMapping`, `DirectStaffRoleGrant` |
| [`apps/api/resources/identity_config.py`](../../apps/api/resources/identity_config.py) | Admin CRUD for mappings and grants, last-admin guard, Records Officer authority checks |
| [`apps/api/middleware.py`](../../apps/api/middleware.py) | Per-request revalidation, fail-closed staleness, and the local-only admin route gate |
| [`apps/api/permissions.py`](../../apps/api/permissions.py) | Role matrix enforcement and due-check for API and token callers |
| [`apps/api/case_scope.py`](../../apps/api/case_scope.py) | Liaison case scoping |
| [`apps/api/auth_backends.py`](../../apps/api/auth_backends.py) | Password backend, answering only in local mode on a development deployment |
| [`apps/configuration/signin.py`](../../apps/configuration/signin.py) | Refuses a sign-in change that would leave no Application Admin able to sign in |
| [`apps/configuration/verification.py`](../../apps/configuration/verification.py) | Live check of the group-reader credential when its setting is saved |
| [`apps/configuration/management/commands/recover_sign_in_setting.py`](../../apps/configuration/management/commands/recover_sign_in_setting.py) | Host-side repair of one sign-in setting, attributed to an Application Admin |
| [`apps/configuration/migrations/0004_retire_break_glass_switches.py`](../../apps/configuration/migrations/0004_retire_break_glass_switches.py) | Drops the retired break-glass switch rows |
| [`apps/records/directory.py`](../../apps/records/directory.py) | Staff name lookup from the keyless directory reader; never used for roles |

### Frontend

| File | Purpose |
|------|---------|
| [`frontend/src/pages/IdentitySettings.tsx`](../../frontend/src/pages/IdentitySettings.tsx) | Admin UI for group-role mappings and direct grants |
| [`frontend/src/pages/Login.tsx`](../../frontend/src/pages/Login.tsx) | Staff sign-in entry point |

### Infrastructure

| Path | Purpose |
|------|---------|
| [`infra/terraform/google-identity/`](../../infra/terraform/google-identity/) | Terraform root (Terraform 1.17, Google Cloud Storage remote state) for the Google project, APIs, the group-reader, directory-reader, Gmail, and Vault service accounts, the production workload-identity federation, and an empty client-secret container |

## Keyless group-reader model

Google access for authorization is deliberately narrow. Rule 12 in
[`AGENTS.md`](../../AGENTS.md) and [`docs/compliance-rules.md`](../../docs/compliance-rules.md)
sets the boundary, and the Terraform root enforces part of it.

- **One dedicated identity.** A group-reader service account is the only identity
  that performs group lookups. It is not the Vault identity, the Gmail identity, the
  directory reader, or any role group member.
- **Keyless federation only.** Production's AWS runtime role is federated to the
  service account through Workload Identity; no Google private key is created for it.
  The Terraform root creates no key for it, and its comments tie domain-wide
  delegation only to the separate Gmail and Vault identities.
- **No token-creation or admin privileges.** The service-account token-creator
  binding is granted only to the Gmail, Vault, and directory-reader identities, never
  to the group reader. Groups Editor, Groups Administrator, and domain-wide delegation
  are not granted.
- **Read-only scope, configured groups only.** The application requests only the
  Cloud Identity groups read-only scope and calls the lookup methods only for
  configured mapping groups, per member, as described above.
- **Reader role granted once.** Per [`docs/security.md`](../../docs/security.md), the
  Workspace Groups Reader role is granted to the reader once, so new mappings do not
  require per-group Google Admin work. That role can read directory-wide group
  membership, so its compensating controls are the exact workload-identity trust, no
  key, the read-only scope, configured-group-only calls, and fail-closed sessions.

Credential handling is in `GoogleGroupDirectory._api()`. When the credential file
setting is set, the reader loads that file with the read-only scope. When it is blank,
it uses the container's default identity. A malformed credential or an
unavailable directory raises `GoogleDirectoryUnavailable`, which ends sessions rather
than granting roles. Saving the credential setting runs `_google_group_reader` in
`apps/configuration/verification.py`, which records whether the directory answered.

The Terraform root is held to this boundary by a static contract test,
`apps/api/tests/test_google_identity_infrastructure.py`. It asserts that the
root federates only the production runtime, that no Secret Manager secret version or
`roles/owner` binding appears in it, that the root keeps its state in a Google Cloud
Storage bucket rather than S3, and that the root pins Terraform 1.17 rather than
OpenTofu.

## Keyless directory reader

The staff directory is a separate identity from the group reader. It answers a
different question: what name and address belong to a staff member, for lookup in the
Vault scope and the upload-invitation form. It is not an authorization input.

- **Dedicated, keyless, read-only account.** The Terraform root creates a
  `prr-directory-reader` service account. It holds no private key and no domain-wide
  delegation. A Workspace administrator grants it a custom admin role with only
  "Users > Read". The production runtime may mint its token through Token Creator on
  this one account.
- **Impersonation, read-only scope.** `apps/records/directory.py` builds the credential
  by impersonating the account named in `PRR_DIRECTORY_IMPERSONATION_TARGET`, with the
  Admin SDK directory read-only scope. A blank target means no Google call is made.
- **District-only rows.** The listing is restricted to the district's domain and skips
  suspended or archived accounts. Only addresses in `PRR_GOOGLE_HOSTED_DOMAIN` are
  stored.
- **Lookup only.** A directory row never grants a role. Google-sourced rows are marked
  inactive when Google no longer lists the account, but their history rows stay.
- **Failure leaves the table alone.** A Google error is logged and reported as a
  fixed sentence, and the existing rows are left as they were. An empty directory
  never results from an outage.

## Security properties

- **Passwordless in Google mode.** Google-provisioned users have unusable passwords.
  The password backend answers only in local mode on a development deployment, and
  the Django admin route is 404 everywhere else.
- **Identity by subject.** The immutable `sub` is the key. Email never identifies a
  person on its own, and an email match links an existing account only after a one-use
  approval.
- **Direct membership only.** Only a named user's direct membership in a configured
  group counts. Groups are not enumerated, and membership is never inferred from
  nesting.
- **Additive grants.** Direct grants and group roles can only add authority, and the
  last active Application Admin cannot be removed from either source.
- **Immediate effect of changes.** Mapping and grant changes end every other Google
  session and force a fresh role check. The administrator's own session survives.
- **Audit trail.** Mapping and grant creates, changes, and deletes, role changes, and
  Google logins are written to the audit log with actor and timestamp.
- **Fail closed.** Directory errors deny group-dependent access, and the session ends
  once the staleness window passes. Grant holders keep their grants alone.
- **Two-factor boundary.** Existing district Google two-factor policy is the MFA
  boundary; the application does not add a second factor.

Related: [Security Model](../../docs/security.md), [ADR 0001](../../docs/decisions/0001-google-workspace-identity.md),
[Integration Identities](integration-identities.md), [Personal Access Tokens](personal-access-tokens.md),
and [Compliance](../domain/compliance.md). For the production deployment of these
settings and identities, see [AWS deployment](../operations/aws-deployment.md).
