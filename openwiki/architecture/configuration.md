---
type: Architecture
title: Runtime Configuration and Settings Store
description: Explains the split between bootstrap settings in config/ and district-tunable values in apps/configuration/ (typed registry, runtime.get reads, services.set_value writes, encrypted write-only secrets, sign-in lockout guard, one-time environment import, deploy gates). Read before adding, reading, or changing any configuration value.
tags: [architecture, configuration, settings, secrets, sign-in, runtime]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-6c33fa160702f79b0a327022
    resource: repo://apps/api/auth_backends.py
  - id: openwiki-source-b7f1218e66b48e24c266e10b
    resource: repo://apps/api/auth.py
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-5e4c2110884f4b324e1ea1e0
    resource: repo://apps/api/checks.py
  - id: openwiki-source-a85bceea45fffe15ec230f0b
    resource: repo://apps/api/handoffs.py
  - id: openwiki-source-77663be65e1e457fd90cc966
    resource: repo://apps/api/resources/app_settings.py
  - id: openwiki-source-5dc3617a59a4b63fab49c789
    resource: repo://apps/api/tests/test_runtime_secrets.py
  - id: openwiki-source-b8281912f974a5b10096a56c
    resource: repo://apps/configuration/management/commands/import_environment_settings.py
  - id: openwiki-source-509b78a99c04892a0b53fdee
    resource: repo://apps/configuration/management/commands/recover_sign_in_setting.py
  - id: openwiki-source-5998baeb9c6d10c495be9d0d
    resource: repo://apps/configuration/management/commands/verify_settings_secrets.py
  - id: openwiki-source-65d40133f58e31da49bbd714
    resource: repo://apps/configuration/migrations/0003_reseal_secrets_aes_gcm.py
  - id: openwiki-source-a8ccd2948155386224358976
    resource: repo://apps/configuration/migrations/0004_retire_break_glass_switches.py
  - id: openwiki-source-6fb7ae5b83489553cc20e4b7
    resource: repo://apps/configuration/models.py
  - id: openwiki-source-5fb28963aaa2392d30c0277f
    resource: repo://apps/configuration/prerequisites.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-81ec69d3e1e6ed250a3faddf
    resource: repo://apps/configuration/runtime.py
  - id: openwiki-source-46698ffbee5e81af9edb8522
    resource: repo://apps/configuration/secrets.py
  - id: openwiki-source-61576f862b5b74c070832d02
    resource: repo://apps/configuration/services.py
  - id: openwiki-source-285b068f9a0b0da471e35a9c
    resource: repo://apps/configuration/signin.py
  - id: openwiki-source-f0548ea5f42787f737111af2
    resource: repo://apps/configuration/tests/test_phase_b_settings.py
  - id: openwiki-source-1130cd119e48eb7c4a978dcc
    resource: repo://apps/configuration/tests/test_verify_settings_secrets.py
  - id: openwiki-source-cf8cc268984b6123d74bc89c
    resource: repo://apps/configuration/verification.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-c38ab1fc09ade61eba672fca
    resource: repo://config/runtime_secrets.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Runtime Configuration and Settings Store

The `AGENTS.md` layout notes set the principle: configuration a district can
legitimately change belongs in the application, where a named Application Admin
is accountable for it, not in an operator-held environment file. `config/`
keeps what the application must read before it can read a stored setting.
`apps/configuration/` implements the district-tunable side. The operator's view
of settings and the one-time import is in [AWS deployment](../operations/aws-deployment.md);
this page covers the code shape and its invariants.

## Two homes for configuration

**`config/` (bootstrap).** Holds what the process needs before the store can be
read:

- the two process-start keys, the Django signing key and the settings-store
  encryption key, loaded at process start (see
  [Process-start and bootstrap secrets](#process-start-and-bootstrap-secrets));
- identity: the container's own keyless identity and the Google OIDC endpoints;
- infrastructure addresses: database, cache, object store, hostnames, and the
  converter and renderer sandbox addresses;
- deployment mode and environment name, which select development or production behavior;
- the eleven Phase A on/off switches, kept in `config/settings.py` only as the
  bootstrap seed for their stored values;
- a few code constants that are deliberately not district decisions, such as the
  accepted upload content types and Django's own from address.

**`apps/configuration/` (district-tunable).** Holds every other value a district
tunes: switches, limits, rates, timeouts, domain and address lists, the advisory
model, the Google service identities the application acts as, staff sign-in, and
write-only secrets. The registry in [`registry.py`](../../apps/configuration/registry.py)
lists 156 settings in 14 categories.

The rule for district-tunable values is absolute:

- read a registered key with `runtime.get(key)`;
- write it with `services.set_value()`;
- never read `settings.PRR_*` or a module constant for a registered key.

Two tests enforce this. An AST scan in
[`test_phase_b_settings.py`](../../apps/configuration/tests/test_phase_b_settings.py)
fails when a module under `apps/`, `config/`, or `integrations/` (outside
`apps/configuration/` and the test files) resolves a managed key at import time
or in a class body or default argument. A second check asserts that the only
registered keys still assigned in `config/settings.py` are the eleven Phase A
switches and one development-only sign-in seed.

The development-only seed, for the staff sign-in mode (`PRR_AUTH_MODE`), is
assigned only inside `if DEBUG:`. A deployed instance runs with `DEBUG` false,
never gains it, and resolves that key from the store alone.

## Components

| Piece | Responsibility | Entry points |
|---|---|---|
| Registry | The typed list of every managed setting: type, safe default, bounds, unit, category, dependencies, and the consequence text the admin reads | `SettingSpec` entries and `RELATIONS` in [`registry.py`](../../apps/configuration/registry.py) |
| Values | The one place a value is parsed, validated, and normalized for saves, reads, and the import | `coerce()`, `to_json()` in [`values.py`](../../apps/configuration/values.py) |
| Runtime reads | Cached, restart-free reads with fail-closed defaults | `runtime.get()`, `runtime.get_secret()`, `runtime.invalidate()` in [`runtime.py`](../../apps/configuration/runtime.py) |
| Writes | The only write path. Requires a named admin, a reason, dependency and relation checks, the sign-in rules, history, and audit | `set_value()`, `set_secret()` in [`services.py`](../../apps/configuration/services.py) |
| Storage | Current value, append-only change history, encrypted secrets, and verification state | `AppSetting`, `AppSettingChange`, `AppSecret`, `SettingVerification` in [`models.py`](../../apps/configuration/models.py) |
| Prerequisites | Checks that span more than one value before a switch may be turned on, such as Gmail transport needing its mailbox and identity | `PREREQUISITES` in [`prerequisites.py`](../../apps/configuration/prerequisites.py) |
| Sign-in guard | Refuses a sign-in change that would leave no Application Admin able to sign in, and refuses local password sign-in on production | `lockout_blocker()`, `production_mode_blocker()` in [`signin.py`](../../apps/configuration/signin.py) |
| Secrets | Encryption for write-only values, and an HMAC fingerprint that identifies a value without revealing it | [`secrets.py`](../../apps/configuration/secrets.py) |
| Process-start secrets | Loads the Django signing key and the settings-store key from one deployment-managed runtime secret before settings are read | `read_runtime_secret()`, `load_runtime_environment()` in [`runtime_secrets.py`](../../config/runtime_secrets.py) |
| Verification | A live check run after a credential is saved. A failed check records "saved, unverified" with a reason | `verify()`, `CHECKS` in [`verification.py`](../../apps/configuration/verification.py) |
| Staff API | Admin-only read and reasoned write surface, with full change history | `AppSettingViewSet` in [`app_settings.py`](../../apps/api/resources/app_settings.py), routed at `/api/staff/settings/` |
| Import | One-time move of the deployed values into the store | `manage.py import_environment_settings`, `import_environment_value()` |
| Host-side repair | Changes one sign-in key when no staff member can sign in to the Settings page | `manage.py recover_sign_in_setting` |
| Deploy gates | Startup refuses unsafe static Django security settings and missing sandbox addresses; a separate command proves stored secrets decrypt under the running key | `production_security_checks()` in [`checks.py`](../../apps/api/checks.py); `manage.py verify_settings_secrets` |

## Read path

```mermaid
flowchart TD
    A[Caller asks runtime.get key] --> B{Cache hit within 5 seconds}
    B -->|yes| G[Coerce and return]
    B -->|no| C[Read AppSetting row]
    C -->|database error| D{raise_on_store_error}
    D -->|yes| E[Raise to caller]
    D -->|no| F[Return registry safe default]
    C -->|no row yet| H[bootstrap_value from Django setting or environment]
    C -->|row found| I[Cache and coerce]
```

Caption: the read path. A switch whose failure mode reaches a requester defaults
off. A caller whose work must not silently skip on a store failure passes
`raise_on_store_error`, so an unreadable switch fails loudly instead of looking
off. The statutory safety-net acknowledgment does this.

- **Cache.** `CACHE_TTL_SECONDS` is 5. The cache lives in the shared Django
  cache, so web, worker, and beat converge without a restart. A saved change
  reaches a Celery task within that window. Overrides also drop the cache.
- **Stored value that is no longer valid.** A row that the current registry
  refuses (for example, an old value above a bound that has since tightened)
  resolves to the safe default and is logged. A read never raises for this.
- **Bootstrap.** A key with no row yet resolves, in order, from its Django
  setting, its environment variable, the variable it used to inherit its default
  from (`bootstrap_from`), and finally the registry default. That path is not
  cached, so an override cannot outlive its source. Once a row exists it wins
  outright and the environment is ignored.
- **Whole-store reads.** The Settings page uses `runtime.all_values()`, which
  resolves every non-secret key in one query. The write path uses
  `get_uncached()`, because deciding whether a change is an enable must not
  depend on a cached copy.
- **No module-level copies.** Module constants and default arguments are
  evaluated once per process, which is the restart-bound behavior this store
  replaces. Consumers read the value where they use it.

## Write path

```mermaid
flowchart TD
    A[Call set_value with actor reason and value] --> B[Coerce value and check reason length]
    B --> C[Re-verify Application Admin role]
    C --> D[Lock sign-in rows and read current row]
    D --> E{Turning a switch on}
    E -->|yes| F[Check requires and prerequisite rules]
    E -->|no| G[Check ordering relations and reply address]
    F --> G
    G --> H[Check sign-in lockout before and after]
    H -->|refused| R[Refuse with ValidationError]
    H -->|allowed| I[Save AppSetting row]
    I --> J[Append AppSettingChange and audit row]
    J --> K[Invalidate cache now and on commit]
    K --> L[Run credential check after commit]
```

Caption: the single write door. Every refusal is raised before anything is
stored, and the live credential check runs only after the transaction commits.

`set_value()` in [`services.py`](../../apps/configuration/services.py) is the only
write path for ordinary values. It requires:

- a named Application Admin, re-verified inside the write rather than trusted from
  the API layer, so a shell or future caller cannot change a switch on the
  caller's word alone;
- a reason of 10 to 2000 characters (`REASON_MIN_LENGTH`, `REASON_MAX_LENGTH`);
- the value parsed through the registry type and bounds, strictly;
- enable-time checks: switches listed in `requires` must already be on, and the
  spec's prerequisite rule must pass. A refusal names the first unmet requirement;
- ordering relations between two settings, checked on every save from either
  side, so a combined ceiling cannot fall below its per-item ceiling;
- the reply-address pairing: the local part and the domain of the requester reply
  address must each name the district mailbox, judged on every save of either
  part, so a wrong pair can still be repaired one part at a time;
- the sign-in checks described below.

Two asymmetries matter. Prerequisites and `requires` run only when a switch is
turned **on**. Turning a parent switch off is never blocked by a dependent,
because several switches are kill switches. The dependent simply goes inert,
since every consumer requires both its own switch and its parent.

Every successful change appends an `AppSettingChange` row, which is append-only
and records the actor, reason, old value, and new value. It also writes an audit
row that lists which dependent switches a change just made inert. The first change
to a key records a null old value, because the history records what the store
held. The deployment's pre-import value is recorded by the system-import row.

The API surface is `AppSettingViewSet`, routed at `/api/staff/settings/`. It is
Admin-only and does not allow read-only agents. Writes take a `value` and a
`reason` and go through `set_value()` or `set_secret()`; there is no bulk write.
When a token caller attempts a write, `human_only_handoff()` returns a 403 with
`human_approval_required`, so the change is made by a person in the staff
application. The history endpoint returns the same change rows the write path
appends.

## Write-only secrets

`set_secret()` uses the same door: named admin, reason, append-only history, and
audit. It differs in one respect. Nothing it writes records the value. The history
row says that a secret was replaced and what its fingerprint became. Only two
settings are registered as write-only secrets: the Google sign-in client secret
and the Alta service-account password.

- **Encryption.** The ciphertext is stored in `AppSecret`, a table separate from
  `AppSetting` so that the Settings page, the API, and the history never touch it.
  The key is `PRR_SETTINGS_ENCRYPTION_KEY` when set. Otherwise it is derived from
  `SECRET_KEY` with HKDF. Ciphertext is sealed with AES-256-GCM and carries a
  `v2:` prefix. Rows sealed before that were Fernet tokens; they still open, and
  migration 0003 re-seals them. Rotating `SECRET_KEY` without an explicit settings
  key makes every stored secret unreadable, and each one must be entered again.
  The key is never written to the database, returned by the API, or logged.
- **Fingerprint.** The fingerprint is a 12-character truncation of an HMAC under the
  same key. An administrator can compare it with the value they hold, but holding
  only the database does not let anyone test a guess. The staff API describes a
  secret by whether it is set, its fingerprint, who installed it, and when, and
  never returns its value.
- **Clearing.** Clearing a secret empties its row instead of deleting it. A deleted
  row would look like one that never existed, and the read path would then fall back
  to the deployment's bootstrap value, which may still hold the credential being
  cleared.
- **Reading.** `runtime.get_secret()` is never cached. A missing row falls back to
  the deployment's bootstrap value (see below). An unreadable ciphertext, or a store
  error, resolves to the empty string, which every consumer already treats as "not
  configured". `runtime.get()` raises `ValueError` for a secret key, so a secret
  cannot reach the ordinary cached read.
- **Deploy gate.** `manage.py verify_settings_secrets` exits nonzero unless every
  stored secret decrypts under the running key. It prints only counts and key
  names. Because `get_secret()` logs an unreadable secret instead of failing,
  this command is the only place a key mismatch becomes a failed deploy.

## Sign-in guard

The sign-in keys are the `SIGN_IN_KEYS` set in [`signin.py`](../../apps/configuration/signin.py):
the staff sign-in mode, the Google sign-in client ID and client secret, the
Workspace sign-in domain, and the sign-in request timeout. Changing any of them
is checked in both directions, including turning a value off. The sign-in mode
defaults to `google`. The break-glass password switches are retired: migration
0004 deletes their stored rows and moves a production site stored in local mode
to `google`.

Two checks run on every save of a sign-in key:

- **Production refusal.** `production_mode_blocker()` refuses local password
  sign-in on a production deployment. It runs first and is never waived by the
  lockout rule. The one-time import applies the same refusal.
- **Lockout.** `lockout_blocker()` asks whether some Application Admin could still
  sign in under the mode the save would leave in place. In local mode the door is
  a usable password on an Application Admin; password sign-in is answered only on
  a development deployment. In Google mode the door needs a client ID, a client
  secret, a Workspace sign-in domain, and an Application Admin whose address is in
  that domain. Admins are counted from the role grants and group records the
  application holds, so the check still answers during a Google outage.

The guard compares before with after. It refuses only a change that closes the
last open door, so a deployment whose sign-in is already broken can still be
repaired in several saves. The check cannot see whether Google will honor a
client ID or whether the named administrator still holds the mapped group, which
is why each refusal names the door it relies on.

Writes to sign-in keys serialize behind one PostgreSQL transaction-scoped advisory
lock, so two administrators saving two sign-in keys cannot each be judged against
the other's pre-commit value. Other databases take row locks instead.

`manage.py recover_sign_in_setting` exists for the case this guard cannot help
with: Google sign-in is broken and no staff member can reach the Settings page to
repair it. It changes one sign-in key from the host. The change goes through the
same write door, so the Application Admin authority check, the reason, the
history, the audit row, and the lockout rule all still apply. The named operator
must be an active staff user, and the write door then re-verifies that user's
Application Admin authority.

## Verification of credentials

`verify(key, value)` in [`verification.py`](../../apps/configuration/verification.py)
runs after the commit that saved a credential. `CHECKS` covers the Gmail
impersonation target, the Vault identity and administrator account, the Google
group reader credentials, the malware scanner, and the Alta API identity.
Each check is best-effort and swallows its own failures. A failed check does not
reject the save. It writes a `SettingVerification` row marked unverified, with a
sanitized reason, so the Settings page can say the value is installed but not
proven. The staff API reads that row only to display it. No consumer uses it to
decide whether to act; each consumer already fails closed on a credential it
cannot use.

## One-time import of deployed values

`manage.py import_environment_settings` is run by the production deployment right
after it migrates, and by the container entrypoint wherever the entrypoint
migrates. It is idempotent:

- A key that already has a row is left exactly as it is. A redeploy never writes
  an environment value over an administrator's decision.
- Every deployed value is parsed strictly before anything is written. If any value
  is out of bounds or malformed, the command fails and names each refused key, and
  nothing is imported. The reason is that a stored default would be permanent,
  because the environment is never read again once a row exists. A production
  deployment in local sign-in mode is refused the same way.
- An imported value is kept even when the Settings page would refuse it, for
  example a dependent switch whose parent is off, or a reply address that does not
  name the district mailbox. Each such value is logged as a warning.
- A blank deployed secret imports nothing. Writing an empty row would make the
  first real rotation look like a replacement.
- After the import, a sign-in configuration that would leave nobody able to sign
  in is logged as an error. The command does not fail on it, because a refused
  deploy could not be repaired by redeploying.
- Imported rows are recorded with the `SYSTEM_IMPORT` source and no actor.

## Process-start and bootstrap secrets

Two values are not stored in the database and are not read from a host environment
file on the deployed instance: the Django signing key and the settings-store
encryption key. They are loaded in two places, both in `config/`.

- **Process start.** `config/settings.py` calls `read_runtime_secret(os.environ)`
  before it reads any other setting. When the deployment does not name a runtime
  secret, it returns nothing, so local, CI, and test runs use the environment
  unchanged. When it does, the secret must be a JSON object with exactly the two
  runtime keys, string values, and a non-empty signing key. Setting either key in
  the environment as well is refused at startup, and the error names only the key.
  The values go to Django settings and are never written into `os.environ`, so
  child processes inherit no secret. A blank settings key means "derive from the
  signing key". Nothing generates one.
- **Bootstrap of a write-only secret.** Before a secret has a stored row,
  `runtime._bootstrap_secret()` resolves the deployment's own value through the
  same resolver used at process start. That keeps sign-in working between a deploy
  and the import. A failed resolution is logged and treated as unset. The Google
  sign-in client secret is the case this serves.

## Startup deploy checks

`production_security_checks()` in [`checks.py`](../../apps/api/checks.py) runs under
`manage.py check --deploy`. It refuses a production start when static Django security
settings are unsafe, such as an insecure signing key or redirects that are disabled.
It also refuses a production start without the converter and renderer sandbox
addresses, because untrusted files must never be opened next to the application's
credentials. Saved switches are not checked there. The save path checks them,
because a value that changes without a restart cannot be judged at startup.

## Change guidance

- **Add a tunable value.** Add a `SettingSpec` in `registry.py` with a safe default,
  bounds, a category, and a consequence sentence in the district's terms. Add a
  type in `values.py` only when the type is new. Read it with `runtime.get(key)`.
- **Make a switch depend on another.** Use the `requires` field. For a check that
  reads several values, add a rule to `prerequisites.py`. Either runs on enable only.
- **Declare an ordering constraint.** Use a `RELATIONS` entry. It is checked on
  every save from either side.
- **Add a secret.** Route it through `set_secret()` and `runtime.get_secret()`. It
  must never reach a log, a serializer, or an export. A secret spec may not carry a
  default value.
- **Do not put a tunable value in an environment file.** It would do nothing once
  the import has run. Keep environment files to the bootstrap keys listed above.
- **Focused tests.** `test_settings_store` covers the write and read contract.
  `test_settings_concurrency` covers races. `test_phase_b_settings` holds the AST
  guards against `settings.PRR_*` reads and the bootstrap-seed check.
  `test_phase_c_settings` covers sign-in and secret behavior.
  `test_verify_settings_secrets` covers the deploy gate.
  `apps/api/tests/test_app_settings.py` covers the staff API, and
  `apps/api/tests/test_runtime_secrets.py` covers process-start secrets.

Validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.configuration --settings=config.test_settings`.

Related: [Google Workspace identity](google-identity.md) (sign-in and group recheck
settings), [Overview](overview.md) (where configuration sits in the system),
[Personal access tokens](personal-access-tokens.md) (the token callers the staff
API refuses to write for),
[Deployment](../operations/deployment.md) (startup and the deploy gates),
[Operator commands](../operations/operator-commands.md), and
[Advisory AI](../domain/advisory-ai.md) (the advisory switches).
