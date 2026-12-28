---
type: "Reference"
title: "Deployment"
description: "How the PSD401 PRR system is built into one release image, which Compose files describe local development and the production stack, how a merged change reaches production through the Deploy workflow and deploy/release.sh, the container entrypoint, and the deployment checks that gate startup and release."
tags: [deployment, docker-compose, container-image, aws, caddy, release, production, operations]
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-164e2da859b5277df81c7d94
    resource: repo://.github/workflows/ci.yml
  - id: openwiki-source-6766b7a0c14857435d2077c9
    resource: repo://.github/workflows/deploy.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-5e4c2110884f4b324e1ea1e0
    resource: repo://apps/api/checks.py
  - id: openwiki-source-220547d1b732a50b4bc680dd
    resource: repo://apps/api/tests/test_security_boundaries.py
  - id: openwiki-source-7fe3f481f62153e0e38f80ce
    resource: repo://apps/api/tests/test_security_hardening.py
  - id: openwiki-source-c684cd750c73fd40f711d69d
    resource: repo://apps/api/tests/test_terraform_deploy.py
  - id: openwiki-source-be72b5a8c365c726d9de0f0e
    resource: repo://apps/correspondence/gmail_sync.py
  - id: openwiki-source-9c5fc04f7e107f028c450dc9
    resource: repo://config/settings.py
  - id: openwiki-source-98221cf371eb3ccb21532739
    resource: repo://deploy/rehearsal/README.md
  - id: openwiki-source-0cc34ebe943ac9e998cc6348
    resource: repo://deploy/rehearsal/run.sh
  - id: openwiki-source-ee35d60fd303c45ef9d1e8ca
    resource: repo://deploy/release.sh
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
  - id: openwiki-source-7aaea89ff31dff5373ba4d4c
    resource: repo://infra/terraform/prod/alarms.tf
  - id: openwiki-source-80aca1933e9cd486078dd670
    resource: repo://infra/terraform/prod/ssm.tf
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---


# Deployment

This page describes how the system is built into an image, which Compose files
describe each environment, how a merged change reaches production, how runtime
configuration reaches the app containers, and which checks gate startup and
release. Production is `prr.psd401.net`, and it is the only deployed target. Local
development is not a deployment target.

## Deployment model at a glance

- **One image.** The [`Dockerfile`](../../Dockerfile) builds a single release image
  that every application service runs: `web`, `worker`, `beat`, the one-shot
  `migrate` service, and the `converter` and `renderer` sandboxes, which run the same
  image with a different entrypoint.
- **Two Compose files form the production stack.** `docker-compose.deploy.yml` is the
  base stack and `docker-compose.aws.yml` is its AWS overlay. The other two root
  Compose files are for local development and CI validation only.
- **One release path.** A merge to `main` runs the `Deploy` workflow. The workflow
  uploads the commit's source archive and sends the production host a Run Command
  that runs `deploy/release.sh` from that archive. Nothing runs between the merge and
  the workflow.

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
  services and `converter` (uid 10002) for the sandboxes, whose `/work` scratch directory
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
a deployment stack, and the release script runs the containers it describes.

| File | Role |
|---|---|
| `docker-compose.yml` | Local developer dependency stack: Postgres, Redis, MinIO, ClamAV, and `web`, `worker`, and `beat` built from the repo with bind mounts of the source tree. Its header says not to deploy it. Backing-service ports bind to loopback. |
| `docker-compose.deploy.yml` | Base production stack: `db`, `redis`, `db-role-init`, `clamav`, `converter`, `renderer`, `migrate`, `web`, `worker`, and `beat`, all from the one `PRR_RELEASE_IMAGE`. Database and Redis publish no host ports, and the web port binds to loopback behind a TLS proxy. It carries no object-store variable. |
| `docker-compose.aws.yml` | Overlay for the production host. It points object storage at the environment's S3 bucket through the instance role, adds the `caddy` TLS front end, and adds restart policy, log caps, and the secrets mount. |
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
  web -->|"renderer network only"| renderer["renderer: PDF and image sandbox, no egress"]
  worker -->|"renderer network only"| renderer
  web -->|"AWS overlay: instance role"| s3["S3 records bucket"]
  worker -->|"AWS overlay: instance role"| s3
```

Caption: the production service topology with the AWS overlay. The base file defines
`db`, `redis`, `clamav`, the `converter` and `renderer` sandboxes, the one-shot
`db-role-init` and `migrate`, and `web`, `worker`, and `beat`. The overlay adds
`caddy` and the S3 object store.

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
  `PRR_CONVERTER_SANDBOX_URL=http://converter:8100`. The `renderer` service is the same
  pattern for PDFs and images (MuPDF through `pdf_tool`), on its own internal network
  so neither sandbox reaches the other, with `PRR_RENDERER_SANDBOX_URL` set alongside.
  The server and its protocol are in
  [`docker/converter/server.py`](../../docker/converter/server.py); the client is
  `apps/records/converter_sandbox.py`. The focused tests are
  `ConverterSandboxDeploymentTests`, `RendererSandboxDeploymentTests`, and
  `ConverterRunsOneJobAtATimeTests` in `apps/api/tests/test_security_hardening.py`.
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
`shellcheck` on the casework acceptance runner, the backup scripts under `infra/aws/`,
and `deploy/release.sh` with the rehearsal harness. Run the narrow `config -q` form
after editing any compose file, with the variables CI sets for the overlay you
changed. Changes to the release path belong to the [AWS production release](aws-deployment.md).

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

Every container started from the image with its default entrypoint runs
`docker/entrypoint.sh` before it `exec`s its command. The entrypoint's mutating steps
are opt-in. In production the release deployment sets `RUN_MIGRATIONS` and `AUTO_SEED`
to `false` for the long-running services, and it runs the schema and settings work
through explicit one-shot commands instead. Those one-shot commands bypass the
entrypoint altogether (see [Production release](#production-release)).

1. Wait for the database. `DB_WAIT_ATTEMPTS` (default 30) and `DB_WAIT_DELAY` (default 2
   seconds) bound the wait, and an unreachable database stops startup.
2. Run `manage.py check --deploy --fail-level ERROR`. Django's built-in deploy checks run,
   and so does the project's `production_security_checks()` in
   [`apps/api/checks.py`](../../apps/api/checks.py). That project check runs only when
   `PRR_DEPLOYMENT_MODE` is `production`. It refuses `DEBUG`, a placeholder or short
   `SECRET_KEY`, and any missing `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, or
   `CSRF_COOKIE_SECURE`, and it refuses a `*` entry in `ALLOWED_HOSTS`. It also refuses
   production without `PRR_CONVERTER_SANDBOX_URL` (`api.E020`) or
   `PRR_RENDERER_SANDBOX_URL` (`api.E021`). It checks static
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
5. When all three `DJANGO_SUPERUSER_*` variables are set and `PRR_DEPLOYMENT_MODE` is not
   `production`, run `createsuperuser --noinput`. In production those variables are ignored,
   because staff sign in with Google. An "already taken" result is tolerated so restarts and
   redeploys do not fail.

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
    F -->|no| H{Superuser variables set outside production?}
    G --> H
    H -->|yes| I[createsuperuser, tolerate already taken]
    H -->|no| J[exec the container command]
    I --> J
```

Caption: the entrypoint's branching order. Migrations and seeding run before the superuser
step, and the deploy check runs before either.

The production release does not use the entrypoint's migration branch. The release
script runs the one-shot commands with `--entrypoint /usr/bin/env` and
`RUN_MIGRATIONS=false` and `AUTO_SEED=false` in the `migrate` and `worker` services.
Because the entrypoint is bypassed for those commands, the database wait and
`check --deploy` do not run there; the long-running `web`, `worker`, and `beat`
containers started by the same release do run the entrypoint. The `worker` run is there
so the settings import sees the Gmail activation overlay, as the entrypoint's own
comment states. The focused tests for the Compose readiness wiring are in
`apps/api/tests/test_deployment_settings.py` (`DeploymentReadinessTests`). No test in
the suite exercises `docker/entrypoint.sh` directly, so review a change to the script
against the sequence above.

## Production release

Production is released by merging to `main`. The [`Deploy` workflow](../../.github/workflows/deploy.yml)
has three jobs that matter here:

1. **Infrastructure plan and apply.** On a push to `main`, the `prod` job plans
   `infra/terraform/prod`. It carries out the saved plan only when the push changed
   that root or `exceptions.yml`, and only after a reviewer approves the `prod`
   environment. Pull requests that touch the root show the plan as a comment.
2. **Archive upload.** The `release` job, also in the `prod` environment, builds
   `git archive` of the merged commit, which contains tracked files only, names it by
   its SHA-256, and uploads it to the release bucket under that name.
3. **Host release.** The same job finds the one running production host and sends it the
   Run Command document `psd401-prr-prod-release` with the archive SHA-256 and the commit
   SHA. It waits for the command and fails the workflow unless the command reports
   success. The host's output stays in Systems Manager, because the repository is public.

The Run Command document is defined in
[`infra/terraform/prod/ssm.tf`](../../infra/terraform/prod/ssm.tf). It accepts only hex
parameters, downloads the archive, checks its SHA-256 before unpacking it into
`/srv/prr/cdk-releases/<sha256>`, and runs that release's `deploy/release.sh` with
`PRR_RELEASE_DIR` and `PRR_RELEASE_VERSION` set to the commit SHA. The script refuses to
run unless those two values are well formed and name the release it sits in (exit 64).

```mermaid
flowchart TD
  merge["Merge to main"] --> plan["Deploy workflow plans infra/terraform/prod"]
  plan --> infra{"Infra changed?"}
  infra -->|yes| apply["prod environment approval, apply saved plan"]
  infra -->|no| release["Release job uploads archive by SHA-256"]
  apply --> release
  release --> ssm["SSM Run Command psd401-prr-prod-release"]
  ssm --> unpack["Host checks SHA-256 and unpacks the release"]
  unpack --> lock["release.sh takes deployment lock"]
  lock --> mode{"web, worker, and beat running?"}
  mode -->|all running| warm["Warm: backup before migrate"]
  mode -->|none running| cold["Cold: start db, redis, clamav, web, worker, beat, then backup"]
  mode -->|some running| refuse["Refused: partial runtime"]
  warm --> migrate["migrate --noinput, import settings, verify secrets"]
  cold --> migrate
  migrate --> replace["Replace clamav, converter, renderer, web"]
  replace --> beat["Replace beat, worker, caddy with Gmail proof when enabled"]
  beat --> probe["Probe public /request over HTTPS"]
  probe --> current["Point cdk-current at the release"]
```

Caption: the release path from merge to the live pointer, as implemented by the
`Deploy` workflow, the SSM document, and `deploy/release.sh`. A failure after the
first container change in a warm deployment restores the previous runtime; a
cold-start failure is reported without a rollback.

What the host script does, in order, inside that one command:

- **Lock and mode.** The script re-executes itself under an exclusive lock on
  `/srv/prr/deployment.lock` and exits 75 if another deployment holds it. It then
  classifies the host. A warm start has `web`, `worker`, and `beat` all running. A cold
  start has none of them running. Any other combination exits with
  `application_partial_runtime_detected`.
- **Image.** It installs the release's host files (the backup, disk-usage, audit-ship
  and `prr-compose` scripts and their systemd units) and builds `psd401-prr:cdk-<sha>`
  from the release with `PRR_RELEASE_SHA` set to the commit SHA. The `cdk-` tag prefix is
  historical; the name is still what `prr-compose` falls back to.
- **Backup.** A warm start takes the application backup through the
  `prr-app-backup@prod` unit before any schema change. A cold start first brings `db`,
  `redis`, and `clamav` healthy and starts `web`, `worker`, and `beat` with the Gmail
  transport disabled, then takes the backup. Backups are described in [backups](backups.md).
- **Migrate and settings.** It runs `migrate --noinput` in the `migrate` service, then
  `import_environment_settings` in the `worker` service, then `verify_settings_secrets`,
  all with `RUN_MIGRATIONS=false` and `AUTO_SEED=false`.
- **Replacement.** It starts or recreates `clamav` and waits for it to report healthy,
  then `converter` and `renderer`, each required to report healthy. It then recreates
  `web` and waits, up to 60 probes five seconds apart, for healthy or running. In a warm
  start it stops the previous `beat` container, then waits up to 600 seconds for the
  previous `worker` to finish its running tasks.
- **Gmail and the rest.** When the settings store has both `PRR_GMAIL_ENABLED` and
  `PRR_GMAIL_INBOUND_POLL_ENABLED` enabled, the script runs `verify_gmail`, replays the
  Gmail checkpoint, recreates `beat`, waits for a new scheduled `poll_inbound_gmail`
  task, and recreates `worker` and `caddy` only after that task advances the checkpoint.
  A poll that does not complete with status `ok` and advance the checkpoint fails the
  deployment. When the store has the switches disabled, `worker`, `beat`, and `caddy`
  are recreated together. In both paths `verify_runtime_switches` then checks that each
  replacement runs the release image from the release directory with the expected
  Compose file set and Gmail mode.
- **Public probe and pointer.** It requests `https://prr.psd401.net/request` up to six
  times and requires the `csrftoken` and `prr_public_intake` cookies with the expected
  domain and attributes, and it fetches the one module script the page references. It
  submits nothing. Only after that does it point `/srv/prr/cdk-current` at the release
  and write `/srv/prr/cdk-current-version`.
- **Housekeeping.** It removes superseded image tags that `/srv/prr/deployed-release.json`
  does not pin, and it prunes release directories, keeping the live one, any directory a
  container or record references, and the three most recent. If the inventory cannot be
  read, nothing is pruned and the output says `release prune skipped`.

**Rollback.** The script traps `ERR`, `TERM`, `INT`, and `HUP`. After the first container
change, a warm deployment re-tags the previous image as `psd401-prr:rollback-<sha>`,
recreates `clamav`, then `web`, `worker`, `beat`, and `caddy` on the previous release
directory, and verifies the previous runtime. A cold start has no previous runtime, so the
trap reports `application_cold_start_rollback_unavailable` and the deployment fails.
The restored runtime is started with the Compose file set and Gmail mode recorded before
the deployment, so an enabled previous runtime comes back with its activation overlay.

Do not use the base Compose file as a manual production deployment procedure. The
release script is the only path that replaces production containers, and operators run
the host's Compose wrapper described below for everything else.

## Host Compose wrapper

On the production host, operators run Compose through `prr-compose`, not `docker compose`.
The script is [`infra/aws/prr-compose.sh`](../../infra/aws/prr-compose.sh). `deploy/release.sh`
installs it as `/usr/local/sbin/prr-compose`. On every call the wrapper:

- resolves the live release from the `/srv/prr/cdk-current` symlink and requires
  `docker-compose.deploy.yml` and `docker-compose.aws.yml` in that release;
- takes the release image from the running `web` container, or from the version file,
  so a recreate cannot move a service onto a different build;
- adds the private Gmail activation overlay (`/srv/prr/.gmail-inbound-activation.compose.yml`)
  whenever that file exists, and prints `gmail=enabled` or `gmail=disabled` to stderr
  unless `PRR_COMPOSE_QUIET=1` is set.

The reason for the wrapper is the failure mode in its header: a Compose call that omits
the overlay changes the set of Compose files, and the container environment with it,
without any error. The CloudWatch Gmail-inbound alarm for the environment is the signal
for that failure ([AWS production release](aws-deployment.md)). The operator commands
are in [`docs/aws-deploy.md`](../../docs/aws-deploy.md#running-compose-on-the-host).

**Gmail polling authority.** The application's inbound poll gate reads
`PRR_GMAIL_INBOUND_POLL_ENABLED` from the settings store through `runtime.get`
(`apps/correspondence/gmail_sync.py`), so the store decides whether polling runs. The
overlay's presence selects which Compose files a container starts with and sets the
container environment that `verify_runtime_switches` compares against; it does not turn
polling on by itself. [`docs/aws-deploy.md`](../../docs/aws-deploy.md) says the same.
The wrapper's header comment and the Gmail-inbound alarm description in
`infra/terraform/prod/alarms.tf` still say the overlay's presence is the enabled state.
Those two texts are stale and should be corrected by the release owner. The application
switch is documented in [correspondence](../domain/correspondence.md#gmail-transport).

Narrow checks: `bash -n infra/aws/prr-compose.sh` for syntax, and
`bash -n deploy/release.sh` for the release script.

## Verification

- **Release script tests.** `apps/api/tests/test_terraform_deploy.py` asserts the
  Run Command document (`ReleaseCommandTests`: hex-only parameters, the POSIX `sh`
  commands, the archive checksum before unpacking) and the script itself
  (`ReleaseScriptTests`: `bash -n`, the 64 exit for unnamed releases, and the rule that
  rollback uses a local tag and pruning never forces). Run the module with the
  repository's test command, for example
  `PYTHON_DOTENV_DISABLED=1 uv run python manage.py test apps.api.tests.test_terraform_deploy --settings=config.test_settings`.
- **Release rehearsal.** `deploy/rehearsal/rehearse.sh` runs the unmodified
  `deploy/release.sh` inside an `ubuntu:24.04` container against warm, cold, and partial
  stacks. The harness stubs `docker`, `systemctl`, `curl`, `aws`, and `sleep`, and models
  the container and settings-store state the script inspects. It needs a running Docker
  daemon and runs as the `release-rehearsal` job in CI. Its scenarios cover the Gmail
  modes, the cold-start runtime evidence, the partial-stack refusal, and the rollback
  behavior in [`deploy/rehearsal/README.md`](../../deploy/rehearsal/README.md). The
  harness is the only check that exercises what the script does rather than what its text
  says. Run it with `deploy/rehearsal/rehearse.sh`.
- **Infrastructure.** Before a change to `infra/terraform/prod`, run the local check from
  [AWS production deployment](../../docs/aws-deploy.md): `cd infra/terraform/prod && terraform init -backend=false && terraform validate`.
  Production infrastructure is only ever applied by the `Deploy` workflow.

## Operational notes

- **Restart and logs.** The AWS overlay gives `db`, `redis`, `clamav`, `web`, `worker`,
  `beat`, and `caddy` `restart: unless-stopped` and a `json-file` log cap of 10 MB across
  three files, because the host reboots for maintenance and the root volume is limited.
- **Records bucket.** The AWS overlay must not be layered with `docker-compose.minio.yml`.
  Records belong in the versioned bucket the stack created, not in a container volume.
- **Retired environments.** The repository has no on-prem deployment tree
  (`infra/onprem/` is absent), no CDK tree, and no development environment stack.
  `infra/terraform/prod/` is the only production provisioning root. Do not look for or
  recreate the retired environments when changing deployment code.
