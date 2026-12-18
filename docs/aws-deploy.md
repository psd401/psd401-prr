# AWS production deployment

> Values in angle brackets (`<dev-host>`) stand in for internal names and addresses
> (standards/22 Part E). This repo is not private, so it keeps no `docs/restricted/`;
> the values are with each system's owner.

Production is `prr.psd401.net`. Its AWS resources are Terraform
(`infra/terraform/envs/prod`, adopted from the retired CDK stack; "Moving
production to Terraform" below), and every release goes through one workflow.

## Deploy

Merge to `main`. `.github/workflows/terraform-prod.yml` then plans the merge
commit, shows the plan in the run summary, and waits for the `prod`
environment's required reviewer. Once approved, it applies exactly that saved
plan as psd-aws-infra's deploy role. Nothing runs between the merge and that apply,
and nobody deploys from a laptop (psd-dev-standards standard 08).

The apply publishes the release, and the host deploys it. CI zips the merged
commit (`git archive`, without `infra/cdk` and `infra/terraform`). Terraform
uploads it to `psd401-prr-releases-prod` and points `current.json` at it. The
host's release pull ("The release pull" below) then fetches it, checks its
SHA-256, and runs the release's own `infra/aws/prr-release.sh`. That script
builds the application image, creates an application backup, applies Django
migrations, replaces the web, worker, beat, and Caddy containers, and keeps
the previous image for automatic rollback when replacement fails. The
workflow waits for the host's result for that run and fails unless it
succeeded. These are steps inside the merge's workflow, not external gates or
operator decisions. Releases stay under `/srv/prr/cdk-releases/<commit>` on
the host, the directory CDK used, so a rollback finds the earlier ones.

The release transaction also preserves an already-approved inbound Gmail
activation only from the exact private activation overlay. It validates the
existing web, worker, and beat as one consistent runtime, first converts stored
eligible unmatched receipts for the exact Gmail mailbox and inbound identity,
then replays the durable Gmail checkpoint. It reports only aggregate reconciled
and remaining counts and requires a later minute-scheduled worker poll to
advance that checkpoint before deployment succeeds. A failed or missing
post-deploy poll rolls the containers back instead of leaving intake silently
disabled. The same transaction performs a non-submitting HTTPS check of
`/request`, requires both signed-form bootstrap cookies, and fetches the built
JavaScript asset. This proves the public form bootstrap is served; it does not
submit to the API or create a synthetic legal request.

CloudWatch alarm
`psd401-prr-prod-gmail-inbound-missing-or-failed` treats either two consecutive
failed health values or two minutes of missing poll telemetry as a breach.
Every alarm emails `techalerts@psd401.net` through the
`psd401-prr-prod-alarms` SNS topic when it fires and when it clears
(`infra/terraform/modules/prr-host/alarms.tf`).

## District settings are not a deployment

Everything a district can legitimately change is managed in the application,
at **Configuration > District settings**. Only an Application Admin may change
one, every change needs a written reason, and the change takes effect within
seconds across web, worker, and beat without a redeploy. Each setting shows
its current value, what changing it means for a requester or for staff, and
the full history of who changed it, when, and why.

That now covers three kinds of setting:

* the on/off switches - outbound correspondence, the day-5 acknowledgment
  safety net, Gmail transport and inbound polling, staff alerts, advisory AI,
  CloudWatch metrics;
* every limit, rate, timeout, domain, address list, and the advisory model;
* the Google service identities the application acts as, staff sign-in
  including the OAuth client and its secret, and the two operational paths
  (the CloudWatch region and the Office converter).

### Credentials and sign-in

**Rotating a Google identity** means changing which service account the
application impersonates. Deployed Gmail and Vault access is keyless - the
container authenticates as itself through workload identity federation and
impersonates a named service account - so there is no private key to rotate,
and a deployed key file is refused outright. Change the identity on the
Settings page with a reason; the application checks it against Google
immediately and marks the row "Unverified" with the reason if it cannot
authenticate. The value is still saved: the one already in place is the one
that does not work, so refusing the save would help nobody.

**The Google sign-in client secret is write-only.** It can be replaced or
cleared from the Settings page and never read back - not by the page, not by
the API, and not by the Application Admin who set it. The row shows only
whether a value is installed, a fingerprint to compare against the value in
hand, and who installed it when. It is stored encrypted under a key the
database does not hold: `PRR_SETTINGS_ENCRYPTION_KEY` from `.env.app` when an
operator sets one, otherwise derived from `DJANGO_SECRET_KEY`. **Rotating
`DJANGO_SECRET_KEY` without an explicit `PRR_SETTINGS_ENCRYPTION_KEY` makes
every stored secret unreadable**; the application treats them as unset and
they must be entered again. Set `PRR_SETTINGS_ENCRYPTION_KEY` (a Fernet key:
32 random bytes, url-safe base64) if that rotation is foreseeable.

**A sign-in change that would leave no Application Admin able to sign in is
refused**, naming what is missing. Production has one door, Google (a client
ID, a client secret, and an administrator whose address is in the accepted
Workspace domain); local password sign-in is refused on production outright.
To make a change the rule refuses (pointing the hosted domain at a new
district, for instance), grant an Application Admin at the new domain first.
If Google sign-in is already broken and nobody can reach the Settings page,
follow **When nobody can sign in** in
[google-identity-bootstrap.md](google-identity-bootstrap.md).

Nothing about those switches belongs in `.env.app` any more. The first deploy
after they moved imports each currently deployed value once
(`manage.py import_environment_settings`, run by the deployment immediately
after `migrate` and before the services are replaced), attributes it to a system import, and never overwrites a
stored decision on a later deploy - so that deploy changes no behaviour. After
it, an `.env.app` line for one of those keys is ignored, and the deployment no
longer requires any of them to be present.

If a deployed value for a key that has not been imported yet is one the
application would refuse (out of bounds or malformed), the import fails before
writing anything and names each such key, so the deploy fails and rolls back.
Storing the default in its place would have been permanent. Fix the named
value in `.env.app` and redeploy. A key the district has left unset still
inherits from the variable it used to default from (for example, records-officer
alerts from `PRA_OFFICER_EMAIL`, the advisory region from `AWS_DEFAULT_REGION`).

The fixed `psd401-prr-prod-enable-gmail-inbound` Systems Manager document is
retired for the same reason. It existed to flip two runtime switches safely in
an operator-held file; that is now a page in the application with an
accountable name on every change.

The deployment reuses the production host's existing private `.env` and
`.env.app` files. Never copy an example environment file over either one.

### What `.env.app` still holds

Only the bootstrap set. The application has to read these before it can read
a single stored setting, or Django's own middleware reads them as process
settings before any application code runs, so they are a physical limit
rather than a decision:

| Variable | Why it cannot move |
| --- | --- |
| `DATABASE_URL` (and the Compose-injected Postgres credentials) | the settings store *is* the database |
| `REDIS_URL` | the cache the store propagates through |
| `OBJECT_STORE_ENDPOINT`, `OBJECT_STORE_BUCKET`, `OBJECT_STORE_REGION` (and the Compose-injected object-store credentials) | records storage, reached before any request is served |
| `DJANGO_SECRET_KEY` | signs sessions, and derives the settings-secret key |
| `PRR_SETTINGS_ENCRYPTION_KEY` | opens the stored secrets; a key inside them would be circular |
| `PRR_ENVIRONMENT`, `PRR_DEPLOYMENT_MODE` | decide which safety checks run at startup |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_TRUST_X_FORWARDED_PROTO` | evaluated per request by middleware that runs before any view |
| `GOOGLE_APPLICATION_CREDENTIALS` | the container's own keyless identity, which everything else is impersonated *from* |
| `RUN_MIGRATIONS`, `AUTO_SEED` | read by the entrypoint, before Django starts |
| `DJANGO_DEBUG`, `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SECURE_HSTS_SECONDS`, `DJANGO_SESSION_COOKIE_AGE` | read by Django's security and session middleware from process settings; production leaves them unset and takes the secure defaults |

The malware scanner (`CLAMAV_HOST`, `CLAMAV_PORT`,
`CLAMAV_TIMEOUT_SECONDS`), the Alta camera API (`ALTA_API_BASE`,
`ALTA_API_USERNAME`, and the write-only `ALTA_API_PASSWORD`),
`PORTAL_BASE_URL`, `PRA_SUPERVISOR_EMAIL`,
`PRA_OFFICER_EMAIL`, `FACILITIES_EMAIL`, `DISTRICT_HOLIDAYS`,
`DEFAULT_ESTIMATE_BUSINESS_DAYS`, and `STALL_THRESHOLD_DAYS` moved into the
application in the last part of Phase C, and are imported once like every
other key. Saving a scanner address pings the scanner and marks the row
"Unverified" if it does not answer; saving any of the three Alta keys signs
in and reads the device groups once, and records the verdict under
`ALTA_API_BASE`. Aware has no API tokens: the client signs in as a service
account and shares one 24-hour session through the cache, because Aware keeps
only three sessions per account. `ALTA_API_TOKEN` is retired; nothing reads a
leftover line or stored row for it, and `verify_settings_secrets` names such
a row as retired without failing on it. `DEFAULT_FROM_EMAIL` is no longer read at
all: no application mail uses it, and production refuses every generic Django
send.

Anything not in that table is ignored. A line in `.env.app` for a key the
application manages does nothing once the deployment has imported its values.

**Before the first deploy that carries this move**, check the live `.env.app`
for values the application would refuse, because a refused value fails the
import and rolls the deploy back: `PORTAL_BASE_URL` must be a bare HTTPS
origin with no path or trailing slash, `ALTA_API_BASE` must be the tenant's
HTTPS origin with no path or trailing slash (the client adds `/api/v1`), and
`DISTRICT_HOLIDAYS` must be comma-separated `YYYY-MM-DD` dates.

The Google sign-in client secret lives only in the application. Production's
import carried it out of AWS Secrets Manager on 2026-09-24, and the AWS copy
(`psd401-prr/prod/google-oidc-client-secret`) was then deleted through the
stack. Rotate the secret at Configuration > District settings. The runtime
role's only Secrets Manager permission is reading the runtime secret below.

## Runtime secret

`DJANGO_SECRET_KEY` and `PRR_SETTINGS_ENCRYPTION_KEY` move out of `.env.app`
into the AWS Secrets Manager secret `psd401-prr-prod-runtime`. Until step 5
below, the secret was `psd401-prr/prod/runtime`
(psd-dev-standards standards/04 rule 15a). Every Django process reads it at
start through the instance role (`config/runtime_secrets.py`) once
`PRR_RUNTIME_SECRET_ID` is set; without that variable nothing changes. A
missing, unreadable, or malformed secret stops the process instead of starting
with a blank key, and a deploy that cannot start rolls back.

**Production's `PRR_SETTINGS_ENCRYPTION_KEY` is blank** (checked 2026-10-13),
so the settings store is encrypted under a key derived from
`DJANGO_SECRET_KEY`. Copy `DJANGO_SECRET_KEY` exactly and store the settings
key as an explicit `""`. Never generate either value: a new one makes every
stored secret unreadable. The stack creates the secret empty and never writes
it, and keeps it if the stack is deleted.

Every deploy also runs `manage.py verify_settings_secrets`, which fails unless
every stored settings secret decrypts under the release's key. It prints
counts and key names, never values.

The Postgres passwords in `/srv/prr/runtime-config/.env` stay on the host by
decision (the CIO, 2026-10-13). They authenticate only on the private Compose
network; anyone who can read that file can already run `docker exec db psql`.

### 1. Seed the secret (operator, once)

Done on 2026-10-14. Repeat only to re-seed, for example after a deliberate key
change.

1. Sign in, then print short-lived credentials. The second command prints four
   `export AWS_...=...` lines; leave them on screen for step 4.

   ```bash
   aws sso login --profile psd401-prr-prod
   aws configure export-credentials --profile psd401-prr-prod --format env
   ```

2. Open a session on the host:

   ```bash
   aws ssm start-session --target i-016ee26e06547aa82 --profile psd401-prr-prod --region us-west-2
   ```

3. In the session, become root and turn off shell history, so the
   credentials you paste next are never written to `/root/.bash_history`:

   ```bash
   sudo -i
   set +o history
   ```

4. Paste the four `export AWS_...` lines from step 1 exactly as printed, then
   run `export AWS_DEFAULT_REGION=us-west-2`.

5. Paste this block. It copies the two keys from the live release's
   `.env.app` into the secret and prints only the new version id; anything
   else means stop:

   ```bash
   web_id="$(docker ps -q --filter label=com.docker.compose.project=app --filter label=com.docker.compose.service=web)"
   live_dir="$(docker inspect -f '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' "$web_id")"
   python3 - "$live_dir/.env.app" <<'PY' | aws secretsmanager put-secret-value --secret-id psd401-prr/prod/runtime --secret-string file:///dev/stdin --query VersionId --output text
   import json, sys
   values = {}
   for line in open(sys.argv[1], encoding="utf-8"):
       name, sep, value = line.rstrip("\n").partition("=")
       if sep and name in ("DJANGO_SECRET_KEY", "PRR_SETTINGS_ENCRYPTION_KEY"):
           if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
               value = value[1:-1]  # Compose strips one pair of quotes
           values[name] = value
   if len(values.get("DJANGO_SECRET_KEY", "")) < 50:
       sys.exit("DJANGO_SECRET_KEY missing or short; nothing written")
   values.setdefault("PRR_SETTINGS_ENCRYPTION_KEY", "")
   sys.stdout.write(json.dumps(values))
   PY
   ```

6. Clean up, then clear your workstation's terminal scrollback (it showed real
   credentials). The `grep` must print `0`; anything else means a credential
   reached root's history file, so remove those lines before you leave:

   ```bash
   unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_CREDENTIAL_EXPIRATION
   grep -c 'AWS_SECRET_ACCESS_KEY=\|AWS_SESSION_TOKEN=' /root/.bash_history || true
   exit
   exit
   ```

Confirm a current version exists without reading it:

```bash
aws secretsmanager describe-secret --secret-id psd401-prr/prod/runtime --query VersionIdsToStages --profile psd401-prr-prod --region us-west-2
```

Keep a break-glass copy of the secret in the district Bitwarden vault, copied
from the AWS console's **Retrieve secret value**. Never paste it into a
terminal, ticket, or chat.

### 2. Turn it on (code change, then deploy)

This step ran in October 2026 against the first secret,
`psd401-prr/prod/runtime`; step 5 moved it to `psd401-prr-prod-runtime`.
`PRR_RUNTIME_SECRET_ID` is set in the `x-app-runtime`
block of `docker-compose.aws.yml`; the deploy that carries it switches every
Django process over. Before that deploy, this dry run in the live web
container printed `match` on 2026-10-14. It read the secret through the
instance role and compared it with the running keys, printing no value. With
the current code the same command (below) checks that the secret is readable
and well formed, and that the container's environment holds neither key; it
prints `match` only then.

```bash
web_id="$(docker ps -q --filter label=com.docker.compose.project=app --filter label=com.docker.compose.service=web)"
docker exec -e PRR_RUNTIME_SECRET_ID=psd401-prr-prod-runtime "$web_id" python -c 'import os; from config.runtime_secrets import read_runtime_secret; read_runtime_secret(os.environ); print("match")'
```

During that deploy `.env.app` still held the keys, and a process refused to
start if the file and the secret differed, so the successful deploy proved the
copy exact.

### 3. Remove the keys from the host (operator)

Done on 2026-10-14 over SSM: the `DJANGO_SECRET_KEY` line was removed from
77 files (`/srv/prr/runtime-config/.env.app` and every
`/srv/prr/cdk-releases/*/.env.app`; no file had a `PRR_SETTINGS_ENCRYPTION_KEY`
line), keeping each file's mode and owner. After
`prr-compose up -d --no-deps --force-recreate web worker beat`, no container's
configuration held `DJANGO_SECRET_KEY` and `verify_settings_secrets` reported
1 of 1. Copies in the daily EBS snapshots age out after 14 days. The blank
`PRR_GOOGLE_OIDC_CLIENT_SECRET` and `ALTA_API_TOKEN` lines held no value and
were left alone (`ALTA_API_TOKEN` has since been retired and is ignored).

### 4. Refuse an inline copy

With `PRR_RUNTIME_SECRET_ID` set, a process refuses to start if either key is
also set in its environment, equal to the secret or not, naming the key only.
`.env.app.example` no longer carries either line.

**Emergency fallback** (Secrets Manager unreachable, so nothing can start):
remove `PRR_RUNTIME_SECRET_ID` from `docker-compose.aws.yml` in a change and
deploy it, after writing `DJANGO_SECRET_KEY` back into the live `.env.app` from
the secret through a pipe, never through the terminal. Both are needed:
either one alone still refuses to start.

### 5. Move the secret to its `psd401-prr-*` name

PRR's deploys are moving to psd-aws-infra's CI roles (the CIO, 2026-12-18).
The boundary psd-aws-infra puts on PRR's runtime role reads only secrets named
`psd401-prr-*` (`modules/app-bootstrap`, `ServiceSecretsmanager`), and Secrets
Manager can't rename a secret. So the stack now holds a second, empty,
retained container, `psd401-prr-prod-runtime`, which the runtime role can
already read. Nothing uses it until the value is copied and a later change
points `PRR_RUNTIME_SECRET_ID` at it.

**Copy the value (an AWS account admin, once, after the deploy that creates
the container).** The value goes from one secret to the other through a pipe
and is never shown. Only the new version id is printed. Anything else, any
error on stderr included, means stop: `pipefail` makes a failed read fail the
whole command, so it never counts as a write:

```bash
set -o pipefail
aws sso login --profile psd401-prr-prod
aws secretsmanager get-secret-value --profile psd401-prr-prod --region us-west-2 \
  --secret-id psd401-prr/prod/runtime --query SecretString --output text \
  | aws secretsmanager put-secret-value --profile psd401-prr-prod --region us-west-2 \
      --secret-id psd401-prr-prod-runtime --secret-string file:///dev/stdin \
      --query VersionId --output text
```

**Then merge the switch, and deploy it as usual.** The change that sets
`PRR_RUNTIME_SECRET_ID` in `docker-compose.aws.yml` to
`psd401-prr-prod-runtime` merges only after the copy above has printed its
version id, so the order is held by the merge, not by a step between merge
and deploy. That deploy is the check that the copy is exact:
`verify_settings_secrets` fails it, and it rolls back, unless every stored
setting decrypts under the copied key. The runtime role keeps reading the old
name until production has run on the new one, so a rollback to the previous
release still starts. The old secret's grant and the secret itself go after
the move to Terraform: a Terraform change drops the grant, and an AWS account
admin deletes `psd401-prr/prod/runtime` by hand.

## Moving production to Terraform

psd-dev-standards standard 08 moves every CDK repository to Terraform by
2027-04-13. For PRR that means deleting the `psd401-prr-prod` stack and
importing each resource into `infra/terraform/`, so nothing is recreated.

Every resource in the stack except `CDKMetadata` carries `DeletionPolicy` and
`UpdateReplacePolicy` `Retain` (`RemovalPolicies.of(this).retain()` at the end
of `PrrHostingStack`, pinned by `stateful-logical-ids.test.ts`). Deleting the
stack, or dropping a resource from it, then ends only CloudFormation's
management of it. The change set for that deploy must show policy changes,
plus the two that move with every commit (the `ApplicationAssetHash` output
and the asset path inside `ApplicationDeployment`) and the release command's
new lines that install the release pull timer (below). Any other change means
the deploy is not the retain step; stop.

### The release pull

After the move, no Systems Manager association reaches the host: an
association targeted by tag could run as root on any managed instance, and
IAM can't limit its targets (CIO decision, 2026-12-18). The host pulls each
release instead. `prr-release-pull@prod.timer` runs
`/usr/local/sbin/prr-run-release-pull` (`infra/aws/run-release-pull.sh`) every
minute. It reads `current.json` in `psd401-prr-releases-prod`, which names
the release (commit SHA), its zip and SHA-256, a request id, and the advisory
profile map. For a request it hasn't handled, it fetches the zip, checks its
SHA-256, unpacks it under `/srv/prr/cdk-releases/<sha>`, and runs that
release's own `infra/aws/prr-release.sh`, which backs up, migrates, swaps
containers and rolls back on failure. It writes `status/<request id>.json`
with the result, and handles each request once: a failed release is not
retried until a new merge or a re-run publishes a new request.

Whoever can write a release or the pointer gets root on the host, so the
releases bucket's policy (`infra/terraform/modules/prr-host/release.tf`)
denies writes and deletes on `releases/*` and `current.json` to every
principal but the deploy role `psd-deploy-psd401-prr-prod`, which only the
`prod` environment's approved apply can assume, and on `status/*` to every
principal but the host's runtime role. Versioning keeps every earlier object.
Until the host has read its first pointer, a missing bucket or pointer is
quiet and any other read error is logged without failing the unit; after
that, any failure to read the pointer fails the unit.

`infra/aws/prr-release.sh` is CDK's release command with its inputs read from
the environment; `infra/cdk/test/host-release-script.test.ts` fails if the two
differ. Every release installs the timer, so the last CDK deploy puts it on
the host. Until the bucket and pointer exist, each run finds nothing and
exits quietly. `journalctl -u prr-release-pull@prod` shows each release.

`infra/terraform/envs/prod` adopts every resource with `import` blocks
(`imports.tf`); the resources themselves are in `infra/terraform/modules/prr-host`.
`.github/workflows/terraform-prod.yml` plans each PR as psd-aws-infra's
read-only plan role and, on the merge, applies the saved plan as the deploy
role in the `prod` environment. Four things are left out of the import:

- the secret's first name `psd401-prr/prod/runtime`, deleted by hand;
- the DLM snapshot policy with its role (an app repo writes no DLM;
  `psd:backup` replaces it), deleted by hand;
- the release association `psd401-prr-prod-application`. The host pulls each
  release itself (CIO, 2026-12-18), so the deploy role has no Systems Manager
  rights: an association targeted by tag could run as root on any managed
  instance. An AWS account admin deletes it once the stack is gone;
- the email diagnostics document `psd401-prr-prod-email-diagnostics`, for the
  same reason. It stays as CDK built it until the host carries the
  diagnostic itself, then an AWS account admin deletes it.

The cutover, in order. Each step is a person's; nothing here runs from a
laptop except the AWS account admin's console or CLI steps.

1. **Break-glass window (the CIO):** deploy the merged retain, profile and
   secret changes with CDK, run the secret copy (Runtime secret, step 5), then
   deploy the switch to `psd401-prr-prod-runtime`.
2. **psd-aws-infra:** merge and apply the `psd401-prr` app-bootstrap entry.
3. **AWS account admin:** attach `psd-boundary-instance-psd401-prr` to
   `psd401-prr-prod-runtime` (psd-aws-infra `RUNBOOK.md` §5 step 5), and set
   `psd:repo = psd401-prr` and `psd:managed-by = terraform` on every resource
   the stack built, the root volume and network interface included. The key
   pair and instance profile get all six `psd:*` tags; the key pair's old
   `Application`, `Environment` and `ManagedBy` tags go. The deploy role
   can't change `psd:repo` itself.
4. **Done 2026-12-18:** the stack's resource list
   (`aws cloudformation describe-stack-resources --stack-name psd401-prr-prod`)
   gave the import IDs in `psd.auto.tfvars` that no lookup can find.
5. **The CIO:** set `AWS_PLAN_ROLE_ARN` (repository variable) and
   `AWS_APPLY_ROLE_ARN_PROD` (on the `prod` environment, required reviewer,
   `main` only). Make the `prod` environment's age key pair (PSD401/.github
   `templates/terraform-app/README.md`, "Plan encryption keys"): the public
   key goes in the repository variable `PSD_PLAN_RECIPIENT_PROD`, the secret
   key in the `prod` environment secret `PSD_PLAN_KEY`. Without them the
   merge's plan can't be sealed and nothing applies.
6. **AWS account admin:** turn off the stack's termination protection and
   delete it. Every resource stays. Then delete the release association
   `psd401-prr-prod-application`, so nothing the deploy role can't see can
   change the host.
7. **The import PR:** its plan must show the imports and no other change.
   Merge it. The merge's plan run shows its plan in the run summary before
   the `prod` approval is asked for; approve only if that plan, too, is the
   imports and nothing else. The apply applies exactly that plan.
8. **The release PR:** its plan creates the releases bucket, uploads the
   merged commit and writes `current.json`, and changes the runtime role's
   policy to read them and report `status/`. Merge and approve it. Within a
   minute the host's timer deploys that commit, and the workflow passes once
   the host reports success. From then on every merge is a release.

## Post-deploy housekeeping

The 48 GB root volume has filled before, so the deployment ends by reclaiming
what it superseded. Both steps run only after the new containers are verified
healthy and the rollback trap is disarmed, and both are non-fatal: housekeeping
can never undo a deployment that already succeeded.

- **Images.** Every image no longer pinned by `/srv/prr/deployed-release.json`
  (the live release and its rollback target) is removed with a plain
  `docker rmi`, and the build cache is pruned. Not `docker image prune -a`,
  which judges an image only by whether a container references it and so
  deletes the rollback target.
- **Release directories.** Each deploy unpacks a full copy of the source asset
  into `/srv/prr/cdk-releases/<hash>/`, each with its own `.env.app`; 78 had
  accumulated by 2026-10-14. The deploy now keeps the live release
  (`cdk-current`, which `prr-compose` resolves), every release
  `deployed-release.json` names, the release directory of every container --
  running or stopped -- by its `com.docker.compose.project.working_dir` label
  (which the deploy script's own rollback path reads to restore the previous
  runtime) or by any bind mount pointing into a release, and the three most
  recent directories as a margin -- and deletes the rest. Anything that is not
  a release-hash directory, including a half-unpacked `<hash>.stage`, is left
  alone. If the containers cannot be enumerated, or `deployed-release.json` is
  present but unreadable, nothing is deleted at all and the output says
  `release prune skipped:` rather than reporting a count as if the prune had
  run.

Both report into the deployment output: `root filesystem after prune:` and
`release directories after prune:`.

Two caveats worth knowing before an out-of-band rollback. Nothing in a CDK
deploy writes `/srv/prr/deployed-release.json` today -- it belongs to the
superseded legacy layout described in
[`gmail-transport.md`](gmail-transport.md) -- so in practice both prunes read
it if it happens to exist and pin nothing when it does not. And the release
directories kept as a margin are source, not images: the image prune has no
matching margin, so redeploying an older kept release rebuilds its image from
that source rather than swapping to a retained one.

## Running compose on the host

Use `prr-compose`, never `docker compose` directly:

```bash
sudo prr-compose ps
sudo prr-compose up -d --no-deps --force-recreate web worker beat
sudo prr-compose logs --tail 50 beat
```

Whether inbound polling is on is an application setting, not a property of
the Compose invocation. `/srv/prr/.gmail-inbound-activation.compose.yml` is
retained only so this release's one-time import reads the values production
was actually running; it no longer decides anything, and a later release
removes it. `prr-compose` still resolves the current release, the running
image, and any remaining overlay on every invocation, so an out-of-band
recreate cannot change what is running by forgetting a flag.

If `psd401-prr-prod-gmail-inbound-missing-or-failed` is in ALARM, open
**Configuration > District settings** first and read the Gmail transport
switches and their history - that is where "deliberately off" is recorded, and
it distinguishes an intended pause from a fault before anyone touches the
host.

Production is the only environment; the retired `<dev-host>` box was
decommissioned on 2026-10-13.
