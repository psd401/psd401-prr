---
type: "Reference"
title: "Deployment and Compose Overlays"
description: "How the PSD401 PRR system is built into one release image, which Compose files describe local development, the production base stack, and the AWS and MinIO overlays, how runtime configuration reaches the app containers, and where the boundary between local development and production sits."
tags: [deployment, docker-compose, container-image, aws, caddy, release, production, operations]
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T08:16:58.523Z
sources:
  - id: openwiki-source-164e2da859b5277df81c7d94
    resource: repo://.github/workflows/ci.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-5e4c2110884f4b324e1ea1e0
    resource: repo://apps/api/checks.py
  - id: openwiki-source-220547d1b732a50b4bc680dd
    resource: repo://apps/api/tests/test_security_boundaries.py
  - id: openwiki-source-7fe3f481f62153e0e38f80ce
    resource: repo://apps/api/tests/test_security_hardening.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
  - id: openwiki-source-690ec5460510dac28caa1b35
    resource: repo://docker-compose.aws.yml
  - id: openwiki-source-4366f4c245a7441a053392c4
    resource: repo://docker-compose.deploy.yml
  - id: openwiki-source-ae64f62c7d6c0748a465f0e3
    resource: repo://docker-compose.minio.yml
  - id: openwiki-source-b79fbbd921df689b4bbdc82f
    resource: repo://docker-compose.yml
  - id: openwiki-source-fa2e837a5477ab72cfdd8bf3
    resource: repo://docker/Caddyfile
  - id: openwiki-source-4e0aae95aff9f6a8a57595dc
    resource: repo://docker/converter/server.py
  - id: openwiki-source-b39c2a237ec6484b934d931f
    resource: repo://docker/entrypoint.sh
  - id: openwiki-source-bb1ebe868e35e9e500714501
    resource: repo://Dockerfile
  - id: openwiki-source-d77a9b418e99ecc4c3e8e73f
    resource: repo://docs/aws-deploy.md
  - id: openwiki-source-99979295602078ea128e65ed
    resource: repo://infra/aws/prr-compose.sh
  - id: openwiki-source-ecdf6298a0cb124ebc44967d
    resource: repo://infra/cdk/lib/prr-hosting-stack.ts
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---


# Deployment and Compose Overlays

This page describes how the system is built into an image, which Compose files
describe each environment, how runtime configuration reaches the app containers, and
how a merged change reaches production. Production is `prr.psd401.net`, and it is the
only deployed target. Local development is not a deployment target.

## Deployment model at a glance

- **One image.** The [`Dockerfile`](../../Dockerfile) builds a single release image
  that every application service runs: `web`, `worker`, `beat`, the one-shot
  `migrate` service, and the `converter` sandbox, which runs the same image with a
  different entrypoint.
- **Two Compose files form the production stack.** `docker-compose.deploy.yml` is the
  base stack and `docker-compose.aws.yml` is its AWS overlay. The other two root
  Compose files are for local development and CI validation only.
- **One release path.** After a change merges to `main`, the CDK deploy command in
  [Production release](#production-release) is the entire path. Nothing runs between
  merge and that command.

## Local development

Run backing services locally:

```bash
docker compose up -d db redis minio
```

Run Django from the host using the development instructions in
[docs/development.md](../../docs/development.md). Local development is not a
deployment target.

## Image

The image is built from the [`Dockerfile`](../../Dockerfile) in two stages:

- A `frontend-build` stage on `oven/bun:1` installs the frontend from its lockfile
  and builds `frontend/dist`.
- The runtime stage on `python:3.12-slim-trixie` installs the document, OCR, and media
  tools the record pipeline needs: `ghostscript`, `qpdf`, `tesseract-ocr`,
  `libreoffice-core`, `libreoffice-writer`, `libreoffice-calc`,
  `libreoffice-impress`, `fonts-liberation`, and `ffmpeg`. The LibreOffice components
  are limited to the writer, calc, and impress filters on purpose. Office conversion
  runs on untrusted input, so the image carries only the filters the record formats
  require. Redaction re-encodes audio and video, so `ffmpeg` is in the image.
- Python dependencies install with `uv sync --locked --no-dev` from the committed
  `uv.lock`, so production runs the versions CI tested. The `uv` binary is pinned by
  digest, and `UV_PYTHON_DOWNLOADS=never` makes a base-image Python change fail the
  build rather than silently fetching another interpreter. The virtual environment
  lives at `/opt/venv`, outside the `COPY . .` layer.
- The image creates two unprivileged identities: `prr` (uid 10001) for the application
  services and `converter` (uid 10002) for the sandbox, whose `/work` scratch directory
  only that uid owns. Production runs each service under its user with every capability
  dropped. The base image is Debian 13 (trixie), which ships OpenSSL 3.5 or later and
  so the hybrid post-quantum key exchange on outbound TLS; the `post_quantum_tls_checks`
  warning (`api.W021`) fires in production if a base-image change drops it.
- The build requires `PRR_RELEASE_SHA` to be a 40-character lowercase hexadecimal
  commit identifier, and it writes that value to the
  `org.opencontainers.image.revision` label. A build without a valid SHA exits with
  status 64.
- `collectstatic` runs during the build with a placeholder secret key and
  `DJANGO_DEBUG=false`. The placeholder is build-only and is not present at runtime.
- The image `ENTRYPOINT` is `docker/entrypoint.sh`. Its default `CMD` runs Gunicorn
  with the `UvicornWorker` class on `config.asgi:application`, four workers, and a
  300-second timeout. The Celery services override `command`.

## Compose files

The repository root has four Compose files with different jobs. Only the AWS pair is
a deployment stack, and CDK still owns the release.

| File | Role |
|---|---|
| `docker-compose.yml` | Local developer dependency stack: Postgres, Redis, MinIO, ClamAV, and `web`, `worker`, and `beat` built from the repo with bind mounts of the source tree. Its header says not to deploy it. Backing-service ports bind to loopback. |
| `docker-compose.deploy.yml` | Base production stack: `db`, `redis`, `db-role-init`, `clamav`, `converter`, `migrate`, `web`, `worker`, and `beat`, all from the one `PRR_RELEASE_IMAGE`. Database and Redis publish no host ports, and the web port binds to loopback behind a TLS proxy. It carries no object-store variable. |
| `docker-compose.aws.yml` | Overlay for the CDK-provisioned host. It points object storage at the environment's S3 bucket through the instance role, adds the `caddy` TLS front end, and adds restart policy, log caps, and the secrets mount. |
| `docker-compose.minio.yml` | Object-store overlay for CI configuration validation and storage-policy tests. Its header says it is not a runnable local stack or a deployment destination. |

Compose interpolates every file it is given before merging overlays. The base file
therefore carries no required object-store variable, and each deployment layers
exactly one store on top. The object-store contract is described in
[object storage and scanning](../architecture/object-storage-and-scanning.md).

```mermaid
flowchart LR
  client["Browser or agent"] -->|"HTTPS 443"| caddy["caddy: AWS overlay, TLS and ACME"]
  caddy -->|"reverse_proxy to web:8000"| web["web: Gunicorn on port 8000"]
  dbinit["db-role-init: one-shot role bootstrap"] --> db[("db: Postgres 16")]
  migrate["migrate: one-shot, owner role"] --> db
  web -->|"prr_app role"| db
  worker["worker: Celery worker"] -->|"prr_app role"| db
  beat["beat: Celery scheduler"] -->|"prr_app role"| db
  web --> redis["redis: Redis 8"]
  worker --> redis
  beat --> redis
  worker --> clamav["clamav: scanner on TCP 3310"]
  web -->|"converter network only"| converter["converter: sandbox, no egress"]
  worker -->|"converter network only"| converter
  web -->|"AWS overlay: instance role"| s3["S3 records bucket"]
  worker -->|"AWS overlay: instance role"| s3
```

Caption: the production service topology with the AWS overlay. The base file defines
`db`, `redis`, `clamav`, the `converter` sandbox, the one-shot `db-role-init` and `migrate`,
and `web`, `worker`, and `beat`. The overlay adds `caddy` and the S3 object store.

Several details of the base file matter when changing it:

- The application services (`web`, `worker`, `beat`, `migrate`) mount no source tree.
  The only bind mount in the base file is the read-only `docker/postgres-init`
  directory used by `db` and `db-role-init`.
- `PRR_RELEASE_IMAGE` is required, so Compose refuses to render without an exact
  release tag. The base file also sets `PRR_DEPLOYMENT_MODE` to `production` and
  `DJANGO_DEBUG` to `false` on `migrate`, `web`, `worker`, and `beat`, and it defaults
  `RUN_MIGRATIONS` and `AUTO_SEED` to `false` through the `PRR_RUN_MIGRATIONS` and
  `PRR_AUTO_SEED` variables.
- The `converter` service runs the Office, media, and OCR tools on untrusted uploaded
  files, so it is isolated from the application. It joins only the `converter` network,
  which is `internal: true` and has no route out, no metadata service, and no AWS or
  Google identity. It has no env file or secrets mount, a read-only root filesystem,
  every capability dropped, a 3 GiB memory limit, and 256 processes at most. The sandbox
  server allows one job at a time (`CONVERTER_MAX_JOBS: "1"`) because every job runs as
  the same uid. `web`, `worker`, and `beat` join both networks and receive
  `PRR_CONVERTER_SANDBOX_URL=http://converter:8100`. The server and its protocol are in
  [`docker/converter/server.py`](../../docker/converter/server.py); the client is
  `apps/records/converter_sandbox.py`. The focused tests are
  `ConverterSandboxDeploymentTests` and `ConverterRunsOneJobAtATimeTests` in
  `apps/api/tests/test_security_hardening.py`.
- Role separation is part of the stack. `db-role-init` is a one-shot that re-runs the
  idempotent role and grant bootstrap for both new and existing database volumes. The
  owner and application passwords are used only in that one-shot and in the connection
  URLs for `migrate`, and the long-running services connect as the scoped `prr_app`
  role. `migrate` starts only after `db-role-init` completes successfully.
- Startup is gated. `web` reports healthy through a TCP probe on `127.0.0.1:8000`, which
  avoids the intentional HTTP-to-HTTPS redirect. `worker` and `beat` start only after
  `web` is healthy, and `web` starts only after `migrate` completes successfully.
- The base file's comment on `migrate` describes recurring releases as running only a
  nonmutating `migrate --check`. That comment is stale. The release script runs
  `migrate --noinput` in that service (see [Production release](#production-release)),
  so treat the script as the authority on what a release applies.

**CI validation.** The `deployment-compose` job in
[`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) runs
`docker compose -f docker-compose.deploy.yml -f <overlay> config -q` for both the
MinIO and AWS overlays, with placeholder values for the variables each one requires.
A second step parses the base and AWS overlay with no MinIO values set, which keeps a
required MinIO variable from creeping into the base file. The same job runs
`shellcheck` on the casework acceptance runner and the backup scripts under
`infra/aws/`. Run the narrow `config -q` form after editing any compose file. Changes
to `infra/cdk/` or the release path belong to [AWS production release](aws-deployment.md).

The AWS overlay also refuses to render unless `OBJECT_STORE_BUCKET`, `PRR_HOSTNAME`,
and `ACME_EMAIL` are set. It sets `OBJECT_STORE_ENDPOINT` and both object-store keys to
empty values so boto3 uses the instance role, and it names its Secrets Manager secret through `PRR_RUNTIME_SECRET_ID`. That secret supplies
`DJANGO_SECRET_KEY` and `PRR_SETTINGS_ENCRYPTION_KEY` to each Django process, and a
value for either set in `.env.app` stops the process.

## TLS front end

On the AWS host, the only public listener is the `caddy` service that
`docker-compose.aws.yml` adds, on ports 80 and 443. [`docker/Caddyfile`](../../docker/Caddyfile)
defines one site for the environment's public hostname, obtains its certificate
automatically, and reverse-proxies to `web:8000`. Port 80 exists so the ACME HTTP-01
challenge can complete and plain HTTP can redirect; it carries no application traffic.

The Caddyfile also hardens the edge. It accepts TLS 1.3 only, prefers the hybrid
`x25519mlkem768` group and then classical `x25519` and `secp256r1`, and speaks HTTP/1.1
and HTTP/2 only. Clients get 15 seconds for request headers and two minutes of idle
keep-alive, and headers are capped at 32 KB. Request bodies have no whole-body deadline,
so large uploads can finish over slow links, but they are size-capped before reaching
`web`: 60 MB on the public intake paths (`/api/public/requests`) and 2200 MB elsewhere.

Caddy overwrites `X-Forwarded-Proto` rather than forwarding the client's value. Django
honors that header only when `DJANGO_TRUST_X_FORWARDED_PROTO` is `true`, which the AWS
overlay sets on the `web` service alone. `config/settings.py` attaches
`SECURE_PROXY_SSL_HEADER` only under that switch. The trust is safe only because Caddy is
the single route into `web`; the base file binds the web port to loopback. The `caddydata`
volume holds certificates and account keys, and losing it forces re-issuance against
Let's Encrypt rate limits. `CaddyEdgeTests` in `apps/api/tests/test_security_hardening.py`
asserts the Caddyfile's TLS, timeout, body-size, and `header_up X-Forwarded-Proto https`
settings as text. No test ties the `DJANGO_TRUST_X_FORWARDED_PROTO` switch to that header,
so the narrow check is the overlay parse in [Compose files](#compose-files) (`config -q`),
plus a review of `docker/Caddyfile` and the `web` environment in `docker-compose.aws.yml`
together.

## Container startup

Every container started from the image runs `docker/entrypoint.sh` before it `exec`s its
command. The entrypoint's mutating steps are opt-in. In production the release
deployment sets `RUN_MIGRATIONS` and `AUTO_SEED` to `false` for the long-running services,
and it runs the schema and settings work through explicit one-shot commands instead.

1. Wait for the database. `DB_WAIT_ATTEMPTS` (default 30) and `DB_WAIT_DELAY` (default 2
   seconds) bound the wait, and an unreachable database stops startup.
2. Run `manage.py check --deploy --fail-level ERROR`. Django's built-in deploy checks run,
   and so does the project's `production_security_checks()` in
   [`apps/api/checks.py`](../../apps/api/checks.py). That project check runs only when
   `PRR_DEPLOYMENT_MODE` is `production`. It refuses `DEBUG`, a placeholder or short
   `SECRET_KEY`, and any missing `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, or
   `CSRF_COOKIE_SECURE`, and it refuses a `*` entry in `ALLOWED_HOSTS`. It also refuses
   production without `PRR_CONVERTER_SANDBOX_URL` (`api.E020`). It checks static
   settings only. Sign-in and other saved switches are enforced on the save path, as
   described in the [configuration write path](../architecture/configuration.md#write-path).
   The focused test is `ProductionSecurityCheckTests` in
   `apps/api/tests/test_security_boundaries.py`.
3. When `RUN_MIGRATIONS=true`, run `migrate` and then `import_environment_settings`. The import
   writes each application-managed switch's deployed value to the settings store once. It
   never overwrites a value the district already stored ([configuration](../architecture/configuration.md)).
4. When `AUTO_SEED=true`, run `seed_exemptions` and `seed_systems`. The exemption taxonomy is
   described in [compliance](../domain/compliance.md#exemption-taxonomy), and the system
   registry in [collection and Vault](../domain/collection-and-vault.md).
5. When all three `DJANGO_SUPERUSER_*` variables are set, run `createsuperuser --noinput`.
   An "already taken" result is tolerated so restarts and redeploys do not fail.

```mermaid
flowchart TD
    A[Container starts] --> B{Database reachable within attempts?}
    B -->|no| X[Exit 1]
    B -->|yes| C[check --deploy --fail-level ERROR]
    C -->|fails| X
    C --> D{RUN_MIGRATIONS = true?}
    D -->|yes| E[migrate, then import_environment_settings]
    D -->|no| F{AUTO_SEED = true?}
    E --> F
    F -->|yes| G[seed_exemptions, seed_systems]
    F -->|no| H{Superuser variables set?}
    G --> H
    H -->|yes| I[createsuperuser, tolerate already taken]
    H -->|no| J[exec the container command]
    I --> J
```

Caption: the entrypoint's branching order. Migrations and seeding run before the superuser step,
and the deploy check runs before either.

In production, the CDK deployment does not use the entrypoint's migration branch.
It runs `migrate`, the settings import, and `verify_settings_secrets` as separate
commands in the `migrate` and `worker` services, with `--entrypoint /usr/bin/env` and
`RUN_MIGRATIONS=false`, `AUTO_SEED=false`. The `worker` run is there so the import sees
the Gmail activation overlay, as the entrypoint's own comment states. The CDK stack that
owns this is `infra/cdk/lib/prr-hosting-stack.ts`. The focused tests for the Compose
readiness wiring are in `apps/api/tests/test_deployment_settings.py`
(`DeploymentReadinessTests`). No test in the suite exercises `docker/entrypoint.sh`
directly, so review a change to the script against the sequence above.

## Production release

The release is one CDK command, run from a checkout of merged `main`:

```bash
cd infra/cdk && bunx cdk deploy psd401-prr-prod --require-approval never --profile psd401-prr-prod
```

Nothing runs between merge and this command, and no dev environment exists. CDK packages
the repository as an immutable asset and the host deploy script unpacks it into
`/srv/prr/cdk-releases/<hash>/`. Inside that deploy the script:

- takes a deployment lock, then builds `psd401-prr:cdk-<hash>` from the release with
  `PRR_RELEASE_SHA` set to the asset hash;
- takes an application backup before any schema change. A warm deploy, with all of `web`,
  `worker`, and `beat` running, takes it before `migrate`. A cold start brings `db`,
  `redis`, and `clamav` up first, starts `web`, `worker`, and `beat` in the disabled Gmail
  mode, and then takes it;
- runs `migrate --noinput` in the `migrate` service, then `import_environment_settings`
  in the `worker` service, then `verify_settings_secrets`, all with first-start behavior
  off;
- replaces `clamav` only when its configuration changed, starts `converter` and waits
  for it to report healthy, then replaces `web` and waits for it to be healthy or
  running. It then recreates `beat`, `worker`, and `caddy`; in the Gmail-enabled path
  `beat` is recreated first, and `worker` and `caddy` follow the scheduled-poll proof;
  `verify_runtime_switches` then checks each replacement's Gmail mode. A Gmail poll continuity proof runs only when the
  settings store has both `PRR_GMAIL_ENABLED` and `PRR_GMAIL_INBOUND_POLL_ENABLED`
  enabled, and it fails the deploy if the poll does not advance;
- probes the public `/request` form over HTTPS, requires its signed-form bootstrap cookies,
  and fetches the built JavaScript asset it references, without submitting anything; then
  points `/srv/prr/cdk-current` at the new release;
- installs `prr-compose` and the backup and disk-usage units on the host;
- runs an `ERR` and signal rollback trap that restores the previous image and runtime
  when a warm deploy fails after mutation.

CDK provisions the stack and owns this path. The step list above is the implementation
inside that one command, not operator gates. The release steps are detailed in
[AWS production release](aws-deployment.md#what-one-release-does), and the recovery
layers it relies on are in [backups](backups.md).

Do not use the base Compose file as a manual production deployment procedure. The
retired development environment is not a deployment target.

## Host Compose wrapper

On the AWS host, operators run Compose through `prr-compose`, not `docker compose`.
The script is [`infra/aws/prr-compose.sh`](../../infra/aws/prr-compose.sh). The CDK stack
installs it as `/usr/local/sbin/prr-compose` (`infra/cdk/lib/prr-hosting-stack.ts`). Its
test is in `infra/cdk/test/prr-hosting-stack.test.ts`. On every call the wrapper:

- resolves the live release from the `/srv/prr/cdk-current` symlink and requires
  `docker-compose.deploy.yml` and `docker-compose.aws.yml` in that release;
- takes the release image from the running `web` container, or from the version file,
  so a recreate cannot move a service onto a different build;
- adds the private Gmail activation overlay (`/srv/prr/.gmail-inbound-activation.compose.yml`)
  whenever that file exists, and prints `gmail=enabled` or `gmail=disabled` to stderr
  unless `PRR_COMPOSE_QUIET=1` is set.

The reason for the wrapper is the failure mode in its header: a Compose call that omits
the overlay changes inbound mail without any error. The CloudWatch Gmail-inbound alarm for the environment is the signal for that failure
([AWS production release](aws-deployment.md#what-one-release-does)). The operator
commands are in [`docs/aws-deploy.md`](../../docs/aws-deploy.md#running-compose-on-the-host).

**Source conflict, unresolved.** The wrapper header and the alarm description treat the
overlay's presence as the enabled state for Gmail inbound polling, and `prr-compose`
includes the overlay whenever the file exists. The release script's continuity proof
reads the settings store for `PRR_GMAIL_ENABLED` and `PRR_GMAIL_INBOUND_POLL_ENABLED`,
and its comments say the store now decides whether polling is on. The release script
also derives its `gmail_inbound_mode` from overlay presence to choose the Compose files
it passes, so the script itself uses both signals. `docs/aws-deploy.md`
agrees with the store and says the overlay no longer decides anything. The overlay file
still selects which Compose files a container is started with. The application switch
that gates polling is `PRR_GMAIL_INBOUND_POLL_ENABLED`
([correspondence](../domain/correspondence.md#gmail-transport)). Confirm with the release
owner which description is current, and whether the wrapper header and alarm text should
be corrected, before relying on either. A change to the wrapper needs the
`prr-hosting-stack.test.ts` check below, because the wrapper's install and the
release-pin logic are both asserted there.

Narrow checks: `bash -n infra/aws/prr-compose.sh` for syntax, and
`cd infra/cdk && bun test test/prr-hosting-stack.test.ts` for the stack wiring.

## Operational notes

- **Restart and logs.** The AWS overlay gives every stateful and application service
  `restart: unless-stopped` and a `json-file` log cap of 10 MB across three files,
  because the host reboots for maintenance and the root volume is 50 GiB.
- **Records bucket.** The AWS overlay must not be layered with `docker-compose.minio.yml`.
  Records belong in the versioned bucket the stack created, not in a container volume.
- **Retired environments.** The repository no longer contains an on-prem deployment tree
  (`infra/onprem/` is absent) or a `psd401-prr-dev-identity` stack. `infra/cdk/bin/prr.ts`
  defines the production target only. Do not look for or recreate them when changing
  deployment code.
