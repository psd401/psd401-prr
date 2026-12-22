#!/bin/bash
# ABOUTME: Replaces the production containers with the release the SSM
# ABOUTME: command psd401-prr-prod-release unpacked (infra/terraform/prod/ssm.tf).
#
# The release command downloads the merged commit's source archive, checks
# its SHA-256, unpacks it into /srv/prr/cdk-releases/<sha256> and runs this
# file from there with PRR_RELEASE_DIR and PRR_RELEASE_VERSION set. The steps
# below are the ones CDK ran (infra/cdk, ADR 0002): one deployment at a time,
# warm or cold start, Gmail activation checks, health gates and rollback.
set -Eeuo pipefail
umask 077
if test "${PRR_CDK_DEPLOYMENT_LOCKED:-0}" != "1"; then
  exec python3 - "$0" <<'PY'
import fcntl
import os
import pathlib
import pwd
import stat
import sys
path = pathlib.Path("/srv/prr/deployment.lock")
descriptor = None
try:
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    evidence = os.fstat(descriptor)
    allowed_uids = {0, pwd.getpwnam("ubuntu").pw_uid}
    if path.is_symlink() or not stat.S_ISREG(evidence.st_mode) or evidence.st_uid not in allowed_uids or evidence.st_nlink != 1 or stat.S_IMODE(evidence.st_mode) & 0o077: raise OSError('deployment lock is invalid')
    os.fchmod(descriptor, 0o600)
    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    retained = fcntl.fcntl(descriptor, fcntl.F_DUPFD, 10)
    os.close(descriptor)
    descriptor = None
    os.dup2(retained, 8, inheritable=True)
    os.close(retained)
    environment = os.environ.copy()
    environment["PRR_CDK_DEPLOYMENT_LOCKED"] = "1"
    os.execve("/bin/bash", ["/bin/bash", os.path.abspath(sys.argv[1])], environment)
except (BlockingIOError, OSError):
    print("application_deployment_lock_failed", file=sys.stderr)
    raise SystemExit(75)
finally:
    if descriptor is not None:
        try: os.close(descriptor)
        except OSError: pass
PY
fi
release="${PRR_RELEASE_DIR:-}"
version="${PRR_RELEASE_VERSION:-}"
if ! [[ "$release" =~ ^/srv/prr/cdk-releases/[0-9a-f]{64}$ ]] || ! [[ "$version" =~ ^[0-9a-f]{40}$ ]]; then
  echo "application_release_parameters_invalid" >&2
  exit 64
fi
test "$(cd "$(dirname "$0")/.." && pwd -P)" = "$release"
archive="/srv/prr/.release-${version}.zip"
image="psd401-prr:cdk-${version}"
# The systemd units' instance name. A variable, not a literal: the org
# redaction check reads a unit name with an at sign as an email address.
unit_instance=prod
test -f "$release/docker-compose.deploy.yml"
test -f "$release/docker-compose.aws.yml"
chmod 755 "$release/docker/entrypoint.sh"
activation_overlay="/srv/prr/.gmail-inbound-activation.compose.yml"
previous_web_id="$(docker ps -q --filter label=com.docker.compose.project=app --filter label=com.docker.compose.service=web)"
previous_worker_id="$(docker ps -q --filter label=com.docker.compose.project=app --filter label=com.docker.compose.service=worker)"
previous_beat_id="$(docker ps -q --filter label=com.docker.compose.project=app --filter label=com.docker.compose.service=beat)"
if test -n "$previous_web_id" && test -n "$previous_worker_id" && test -n "$previous_beat_id"; then
  deployment_start_mode=warm
elif test -z "$previous_web_id" && test -z "$previous_worker_id" && test -z "$previous_beat_id"; then
  deployment_start_mode=cold
else
  echo "application_partial_runtime_detected" >&2
  false
fi
previous_container_ids=()
if test "$deployment_start_mode" = warm; then previous_container_ids=("$previous_web_id" "$previous_worker_id" "$previous_beat_id"); fi
gmail_modes="$(python3 - "$activation_overlay" ${previous_container_ids[@]+"${previous_container_ids[@]}"} <<'PY'
import json
import os
import pathlib
import stat
import subprocess
import sys
overlay = pathlib.Path(sys.argv[1])
container_ids = sys.argv[2:]
if container_ids and (len(container_ids) != 3 or len(set(container_ids)) != 3): raise SystemExit('live Gmail deployment evidence is incomplete')
expected_overlay = "services:\n  web:\n    environment: &gmail-inbound-activation\n      PRR_GMAIL_ENABLED: \"true\"\n      PRR_GMAIL_INBOUND_POLL_ENABLED: \"true\"\n      RUN_MIGRATIONS: \"false\"\n      AUTO_SEED: \"false\"\n  worker:\n    environment: *gmail-inbound-activation\n  beat:\n    environment: *gmail-inbound-activation\n".encode("utf-8")
overlay_present = overlay.exists() or overlay.is_symlink()
if overlay_present:
    evidence = overlay.lstat()
    if overlay.is_symlink() or not stat.S_ISREG(evidence.st_mode) or evidence.st_uid != 0 or evidence.st_nlink != 1 or stat.S_IMODE(evidence.st_mode) != 0o600: raise SystemExit('Gmail activation overlay is invalid')
    descriptor = os.open(overlay, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (evidence.st_dev, evidence.st_ino): raise SystemExit('Gmail activation overlay changed during validation')
        payload = os.read(descriptor, len(expected_overlay) + 1)
    finally: os.close(descriptor)
    if payload != expected_overlay: raise SystemExit('Gmail activation overlay content is invalid')
if not container_ids:
    print('absent', 'enabled' if overlay_present else 'disabled')
    raise SystemExit(0)
containers = json.loads(subprocess.check_output(['docker', 'inspect', *container_ids], text=True))
if not isinstance(containers, list) or len(containers) != 3: raise SystemExit('live Gmail deployment evidence is incomplete')
services = set()
images = set()
working_dirs = set()
live_modes = set()
for container in containers:
    config = container.get('Config') or {}
    labels = config.get('Labels') or {}
    service = labels.get('com.docker.compose.service')
    working_dir = labels.get('com.docker.compose.project.working_dir')
    config_files = labels.get('com.docker.compose.project.config_files')
    if labels.get('com.docker.compose.project') != 'app' or service not in {'web', 'worker', 'beat'} or not working_dir: raise SystemExit('live Gmail deployment labels are invalid')
    base_files = f'{working_dir}/docker-compose.deploy.yml,{working_dir}/docker-compose.aws.yml'
    activated_files = f'{base_files},{overlay}'
    environment = dict(item.split('=', 1) for item in config.get('Env', []) if '=' in item)
    switches = (environment.get('PRR_GMAIL_ENABLED'), environment.get('PRR_GMAIL_INBOUND_POLL_ENABLED'))
    if config_files == base_files and switches == ('false', 'false'): live_mode = 'disabled'
    elif config_files == activated_files and switches == ('true', 'true'): live_mode = 'enabled'
    else: raise SystemExit('live Gmail deployment state is invalid')
    services.add(service)
    images.add(container.get('Image'))
    working_dirs.add(working_dir)
    live_modes.add(live_mode)
if services != {'web', 'worker', 'beat'} or len(images) != 1 or len(working_dirs) != 1 or len(live_modes) != 1: raise SystemExit('live Gmail deployment state is inconsistent')
if 'enabled' in live_modes and not overlay_present: raise SystemExit('enabled Gmail deployment is missing its activation overlay')
previous_gmail_inbound_mode = next(iter(live_modes))
gmail_inbound_mode = 'enabled' if overlay_present else 'disabled'
print(previous_gmail_inbound_mode, gmail_inbound_mode)
PY
)"
read -r previous_gmail_inbound_mode gmail_inbound_mode <<< "$gmail_modes"
if test "$deployment_start_mode" = warm; then
  test "$previous_gmail_inbound_mode" = enabled -o "$previous_gmail_inbound_mode" = disabled
else
  test "$previous_gmail_inbound_mode" = absent
fi
test "$gmail_inbound_mode" = enabled -o "$gmail_inbound_mode" = disabled
if test "$deployment_start_mode" = warm; then
  previous_working_dir="$(docker inspect --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' "$previous_worker_id")"
  test -f "$previous_working_dir/.env.app"
  runtime_app_env="$previous_working_dir/.env.app"
  # The host role (infra/terraform/prod/iam.tf) reads only the Terraform
  # runtime secret, which holds the CDK secret's value. The last CDK release's
  # compose overlay still names the CDK secret, and a rollback recreates its
  # containers from that file, so point it at the Terraform secret first.
  sed -i 's#PRR_RUNTIME_SECRET_ID: psd401-prr/prod/runtime$#PRR_RUNTIME_SECRET_ID: psd401-prr-prod-runtime#' "$previous_working_dir/docker-compose.aws.yml"
  grep -Fqx '  PRR_RUNTIME_SECRET_ID: psd401-prr-prod-runtime' "$previous_working_dir/docker-compose.aws.yml" || { echo "previous_release_secret_unpatched" >&2; exit 1; }
else
  previous_working_dir=
  runtime_app_env="$(python3 - <<'PY'
import pathlib
import pwd
import re
import stat
candidates = (
    (pathlib.Path('/srv/prr/cdk-current/.env.app'), re.compile(r'/srv/prr/cdk-releases/[0-9a-f]{16,128}/[.]env[.]app')),
    (pathlib.Path('/srv/prr/runtime-config/.env.app'), re.compile(r'/srv/prr/runtime-config/[.]env[.]app')),
)
for candidate, canonical in candidates:
    try: resolved = candidate.resolve(strict=True)
    except OSError: continue
    if canonical.fullmatch(str(resolved)) is None: raise SystemExit('cold start runtime configuration path is not canonical')
    evidence = resolved.lstat()
    if not stat.S_ISREG(evidence.st_mode) or evidence.st_nlink != 1: raise SystemExit('cold start runtime configuration is not a regular file')
    if evidence.st_uid not in {0, pwd.getpwnam('ubuntu').pw_uid} or stat.S_IMODE(evidence.st_mode) & 0o077: raise SystemExit('cold start runtime configuration is not private and operator-owned')
    print(resolved)
    break
else: raise SystemExit('cold start runtime configuration is unavailable')
PY
)"
fi
test -f "$runtime_app_env"
runtime_app_env_stage="$(mktemp /srv/prr/.cdk-runtime-env.XXXXXX)"
cat -- "$runtime_app_env" > "$runtime_app_env_stage"
rm -f -- "$release/.env" "$release/.env.app"
ln -s /srv/prr/runtime-config/.env "$release/.env"
mv -- "$runtime_app_env_stage" "$release/.env.app"
chmod 600 "$release/.env.app"
python3 - "$release/.env.app" <<'PY'
import pathlib
import sys
path = pathlib.Path(sys.argv[1])
lines = path.read_text(encoding='utf-8').splitlines()
for key in ('RUN_MIGRATIONS', 'AUTO_SEED'):
    replacement = f'{key}=false'
    indexes = [index for index, line in enumerate(lines) if line.startswith(f'{key}=')]
    if indexes:
        lines[indexes[0]] = replacement
        for index in reversed(indexes[1:]): del lines[index]
    else: lines.append(replacement)
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
PY
mkdir -p /srv/prr/secrets
chown -R 10001:10001 /srv/prr/secrets
chmod -R u=rX,go= /srv/prr/secrets
docker build --quiet --build-arg "PRR_RELEASE_SHA=$version" --tag "$image" "$release"
replacement_image_id="$(docker image inspect --format '{{.Id}}' "$image")"
test -n "$replacement_image_id"
compose_base() { docker compose --project-directory "$release" --project-name app -f "$release/docker-compose.deploy.yml" -f "$release/docker-compose.aws.yml" "$@"; }
compose_mode() { mode="$1"; shift; if test "$mode" = enabled; then compose_base -f "$activation_overlay" "$@"; else compose_base "$@"; fi; }
compose_runtime() { compose_mode "$gmail_inbound_mode" "$@"; }
compose_previous_base() { docker compose --project-directory "$previous_working_dir" --project-name app -f "$previous_working_dir/docker-compose.deploy.yml" -f "$previous_working_dir/docker-compose.aws.yml" "$@"; }
compose_previous_runtime() { if test "$previous_gmail_inbound_mode" = enabled; then compose_previous_base -f "$activation_overlay" "$@"; else compose_previous_base "$@"; fi; }
verify_runtime_switches() {
  expected_mode="$1"
  expected_files="$release/docker-compose.deploy.yml,$release/docker-compose.aws.yml"
  if test "$expected_mode" = enabled; then expected_files="$expected_files,$activation_overlay"; fi
  for service in web worker beat; do
    service_id="$(compose_mode "$expected_mode" ps -q "$service")"
    test -n "$service_id"
    test "$(docker inspect --format '{{.Image}}' "$service_id")" = "$replacement_image_id"
    test "$(docker inspect --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' "$service_id")" = "$release"
    test "$(docker inspect --format '{{ index .Config.Labels "com.docker.compose.project.config_files" }}' "$service_id")" = "$expected_files"
    docker exec -e PRR_EXPECT_GMAIL_MODE="$expected_mode" "$service_id" python manage.py shell --no-imports -c 'import os; from django.conf import settings; expected = os.environ["PRR_EXPECT_GMAIL_MODE"]; actual = "enabled" if settings.PRR_GMAIL_ENABLED and settings.PRR_GMAIL_INBOUND_POLL_ENABLED else "disabled" if not settings.PRR_GMAIL_ENABLED and not settings.PRR_GMAIL_INBOUND_POLL_ENABLED else "mixed"; raise SystemExit(0 if actual == expected else "replacement Gmail runtime switches do not match the validated pre-deploy state")'
  done
}
if test "$deployment_start_mode" = warm; then previous_image="$(docker inspect --format '{{.Image}}' "$previous_worker_id")"; else previous_image=; fi
verify_previous_runtime() {
  expected_files="$previous_working_dir/docker-compose.deploy.yml,$previous_working_dir/docker-compose.aws.yml"
  if test "$previous_gmail_inbound_mode" = enabled; then expected_files="$expected_files,$activation_overlay"; fi
  for service in web worker beat; do
    service_id="$(compose_previous_runtime ps -q "$service")"
    test -n "$service_id"
    test "$(docker inspect --format '{{.Image}}' "$service_id")" = "$previous_image"
    test "$(docker inspect --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' "$service_id")" = "$previous_working_dir"
    test "$(docker inspect --format '{{ index .Config.Labels "com.docker.compose.project.config_files" }}' "$service_id")" = "$expected_files"
    docker exec -e PRR_EXPECT_GMAIL_MODE="$previous_gmail_inbound_mode" "$service_id" python manage.py shell --no-imports -c 'import os; from django.conf import settings; expected = os.environ["PRR_EXPECT_GMAIL_MODE"]; actual = "enabled" if settings.PRR_GMAIL_ENABLED and settings.PRR_GMAIL_INBOUND_POLL_ENABLED else "disabled" if not settings.PRR_GMAIL_ENABLED and not settings.PRR_GMAIL_INBOUND_POLL_ENABLED else "mixed"; raise SystemExit(0 if actual == expected else "replacement Gmail runtime switches do not match the validated pre-deploy state")'
  done
}
deployment_mutated=0
rollback() {
  code="${1:-$?}"
  trap - ERR TERM INT HUP
  if test "$BASHPID" != "$$"; then exit "$code"; fi
  if test "$deployment_mutated" -eq 1; then
    if test "$deployment_start_mode" = warm; then
      rollback_tag="psd401-prr:rollback-${version}"
      docker tag "$previous_image" "$rollback_tag" || true
      export PRR_RELEASE_IMAGE="$rollback_tag"
      compose_previous_runtime up -d --no-deps clamav || true
      compose_previous_runtime up -d --no-deps --force-recreate web worker beat caddy || true
      verify_previous_runtime || true
    else
      echo "application_cold_start_rollback_unavailable" >&2
    fi
  fi
  exit "$code"
}
trap rollback ERR
trap 'rollback 143' TERM INT HUP
install -o root -g root -m 755 "$release/infra/aws/run-app-backup.sh" /usr/local/sbin/prr-run-app-backup
install -o root -g root -m 755 "$release/infra/aws/report-disk-usage.sh" /usr/local/sbin/prr-report-disk-usage
install -o root -g root -m 755 "$release/infra/aws/prr-compose.sh" /usr/local/sbin/prr-compose
install -o root -g root -m 644 "$release/infra/aws/prr-disk-usage@.service" /etc/systemd/system/prr-disk-usage@.service
install -o root -g root -m 644 "$release/infra/aws/prr-disk-usage@.timer" /etc/systemd/system/prr-disk-usage@.timer
systemctl daemon-reload
systemctl enable --now "prr-disk-usage@${unit_instance}.timer"
install -o root -g root -m 755 "$release/infra/aws/run-audit-ship.sh" /usr/local/sbin/prr-run-audit-ship
install -o root -g root -m 644 "$release/infra/aws/prr-audit-ship@.service" /etc/systemd/system/prr-audit-ship@.service
install -o root -g root -m 644 "$release/infra/aws/prr-audit-ship@.timer" /etc/systemd/system/prr-audit-ship@.timer
systemctl daemon-reload
systemctl enable --now "prr-audit-ship@${unit_instance}.timer"
run_application_backup() {
  if ! /usr/bin/timeout --signal=TERM --kill-after=15s 600s systemctl --wait start "prr-app-backup@${unit_instance}.service"; then systemctl stop "prr-app-backup@${unit_instance}.service" >/dev/null 2>&1 || true; echo "application_backup_unavailable" >&2; return 1; fi
}
await_container_health() {
  await_mode="$1"
  await_service="$2"
  await_accept="$3"
  await_failure="$4"
  for attempt in $(seq 1 60); do
    await_id="$(compose_mode "$await_mode" ps -q "$await_service")"
    if test -n "$await_id"; then
      health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$await_id")"
      case " $await_accept " in *" $health "*) return 0 ;; esac
    fi
    if test "$attempt" -eq 60; then echo "$await_failure" >&2; return 1; fi
    sleep 5
  done
}
if test "$deployment_start_mode" = warm; then run_application_backup; fi
export PRR_RELEASE_IMAGE="$image"
export PRR_RUN_MIGRATIONS=false
export PRR_AUTO_SEED=false
deployment_mutated=1
if test "$deployment_start_mode" = cold; then
  compose_mode disabled up -d --no-deps --no-recreate db redis clamav
  await_container_health disabled db healthy cold_start_dependency_unavailable
  await_container_health disabled redis healthy cold_start_dependency_unavailable
  await_container_health disabled clamav healthy cold_start_dependency_unavailable
  compose_mode disabled up -d --no-deps --force-recreate web worker beat
  await_container_health disabled web "healthy running" cold_start_web_unavailable
  run_application_backup
fi
release_manage() { compose_runtime run --rm --no-deps --entrypoint /usr/bin/env -e RUN_MIGRATIONS=false -e AUTO_SEED=false migrate python manage.py "$@"; }
release_manage migrate --noinput
compose_runtime run --rm --no-deps --entrypoint /usr/bin/env -e RUN_MIGRATIONS=false -e AUTO_SEED=false worker python manage.py import_environment_settings
release_manage verify_settings_secrets
compose_runtime up -d --no-deps clamav
await_container_health "$gmail_inbound_mode" clamav healthy replacement_scanner_unavailable
compose_runtime up -d --no-deps converter
await_container_health "$gmail_inbound_mode" converter healthy replacement_converter_unavailable
compose_runtime up -d --no-deps --force-recreate web
web_id="$(compose_runtime ps -q web)"
test -n "$web_id"
for attempt in $(seq 1 60); do
  health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$web_id")"
  if test "$health" = healthy -o "$health" = running; then break; fi
  if test "$attempt" -eq 60; then echo "replacement_web_unavailable" >&2; false; fi
  sleep 5
done
if test "$deployment_start_mode" = warm; then
  docker stop --signal=TERM -t 60 "$previous_beat_id" >/dev/null
  # Warm shutdown waits for running tasks. Ten minutes covers the longest
  # (build_pending_record_derivatives' two-minute budget plus one conversion
  # at the default converter timeout); the 300s limit timed out on 2026-12-22.
  # Raising PRR_OFFICE_CONVERTER_TIMEOUT_SECONDS past about 420s needs a
  # longer stop here too.
  if ! /usr/bin/timeout --signal=TERM --kill-after=15s 600s docker stop --signal=TERM -t -1 "$previous_worker_id" >/dev/null; then echo "previous_worker_stop_timeout" >&2; false; fi
fi
gmail_store_mode="$(docker exec "$web_id" python manage.py shell --no-imports -c 'from apps.configuration import runtime; print("enabled" if runtime.get("PRR_GMAIL_ENABLED", raise_on_store_error=True) and runtime.get("PRR_GMAIL_INBOUND_POLL_ENABLED", raise_on_store_error=True) else "disabled")')"
test "$gmail_store_mode" = enabled -o "$gmail_store_mode" = disabled
if test "$gmail_store_mode" = enabled; then
  docker exec "$web_id" python manage.py verify_gmail
  replay_status=0
  replay_output="$(docker exec "$web_id" /usr/bin/timeout --signal=TERM --kill-after=15s 300s python manage.py shell --no-imports -c 'import datetime as dt
import json
import logging
from django.conf import settings
from django.utils import timezone
from apps.configuration import runtime
from apps.correspondence.gmail_sync import poll_inbound_mailbox, system_inbound_principal
from apps.correspondence.models import GmailSyncState
from apps.records.email_intake import reconcile_stored_unmatched_email_intake
logging.disable(logging.CRITICAL)
actor = system_inbound_principal()
before = reconcile_stored_unmatched_email_intake(actor=actor)
state = GmailSyncState.objects.filter(mailbox=runtime.get("PRR_GMAIL_MAILBOX"), environment=settings.PRR_ENVIRONMENT).first()
now = timezone.now()
fresh = bool(state is not None and state.history_id and state.last_synced_at is not None and now - (dt.timedelta(days=runtime.get("PRR_GMAIL_INBOUND_LOOKBACK_DAYS")) - dt.timedelta(seconds=7200)) <= state.last_synced_at <= now + dt.timedelta(minutes=5))
if not fresh:
    raise SystemExit("gmail_checkpoint_outside_resync_window")
result = poll_inbound_mailbox()
after = reconcile_stored_unmatched_email_intake(actor=actor)
safe = {key: result.get(key) for key in ("status","received","deduplicated","label_failures","resynced") if key in result}
safe["reconciled"] = int(before["converted"]) + int(after["converted"])
safe["remaining_eligible"] = int(after["remaining_eligible"])
print(json.dumps(safe, sort_keys=True, separators=(",", ":")))
raise SystemExit(0 if result.get("status") == "ok" and after["remaining_eligible"] == 0 else 1)' 2>/dev/null)" || replay_status=$?
  if test "$replay_status" -ne 0; then echo "gmail_post_deploy_replay_failed" >&2; false; fi
  printf "%s\n" "$replay_output"
  scheduled_poll_queue_baseline="$(docker exec -i "$web_id" python manage.py shell --no-imports <<'PY'
import json
import re
import uuid
import redis
from django.conf import settings
from config.celery import app
queue = app.conf.task_default_queue
if not isinstance(queue, str) or re.fullmatch(r'[A-Za-z0-9._-]{1,128}', queue) is None: raise SystemExit('Celery queue name is invalid')
client = redis.Redis.from_url(settings.CELERY_BROKER_URL)
if client.llen(queue) > 10000: raise SystemExit('Celery queue is too large for deployment proof')
identifiers = set()
for raw in client.lrange(queue, 0, 9999):
    envelope = json.loads(raw)
    headers = envelope.get('headers') if isinstance(envelope, dict) else None
    if not isinstance(headers, dict) or headers.get('task') != 'apps.correspondence.tasks.poll_inbound_gmail': continue
    identifier = headers.get('id')
    try: parsed = uuid.UUID(identifier)
    except (TypeError, ValueError, AttributeError): raise SystemExit('Queued Gmail poll identifier is invalid')
    if str(parsed) != identifier: raise SystemExit('Queued Gmail poll identifier is not canonical')
    identifiers.add(identifier)
print(','.join(sorted(identifiers)))
PY
)"
  find_new_scheduled_poll() {
    docker exec -i -e PRR_GMAIL_SCHEDULE_QUEUE_BASELINE="$scheduled_poll_queue_baseline" "$web_id" python manage.py shell --no-imports <<'PY'
import os
import json
import re
import uuid
import redis
from django.conf import settings
from config.celery import app
queue = app.conf.task_default_queue
if not isinstance(queue, str) or re.fullmatch(r'[A-Za-z0-9._-]{1,128}', queue) is None: raise SystemExit('Celery queue name is invalid')
client = redis.Redis.from_url(settings.CELERY_BROKER_URL)
if client.llen(queue) > 10000: raise SystemExit('Celery queue is too large for deployment proof')
identifiers = set()
for raw in client.lrange(queue, 0, 9999):
    envelope = json.loads(raw)
    headers = envelope.get('headers') if isinstance(envelope, dict) else None
    if not isinstance(headers, dict) or headers.get('task') != 'apps.correspondence.tasks.poll_inbound_gmail': continue
    identifier = headers.get('id')
    try: parsed = uuid.UUID(identifier)
    except (TypeError, ValueError, AttributeError): raise SystemExit('Queued Gmail poll identifier is invalid')
    if str(parsed) != identifier: raise SystemExit('Queued Gmail poll identifier is not canonical')
    identifiers.add(identifier)
baseline_text = os.environ.get('PRR_GMAIL_SCHEDULE_QUEUE_BASELINE', '')
baseline = set(filter(None, baseline_text.split(',')))
for identifier in baseline:
    try: parsed = uuid.UUID(identifier)
    except (TypeError, ValueError, AttributeError): raise SystemExit('Queued Gmail poll baseline is invalid')
    if str(parsed) != identifier: raise SystemExit('Queued Gmail poll baseline is not canonical')
new_identifiers = identifiers - baseline
ready = bool(new_identifiers)
print(sorted(new_identifiers)[0] if ready else '')
raise SystemExit(0 if ready else 1)
PY
  }
  compose_runtime up -d --no-deps --force-recreate beat
  scheduled_poll_task_id=
  for attempt in $(seq 1 90); do
    if scheduled_poll_task_id="$(find_new_scheduled_poll 2>/dev/null)" && test -n "$scheduled_poll_task_id"; then break; fi
    sleep 2
  done
  if test -z "$scheduled_poll_task_id"; then echo "gmail_post_deploy_poll_not_queued" >&2; false; fi
  printf "%s\n" "$scheduled_poll_task_id" | grep -Eq '^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
  scheduled_poll_baseline="$(docker exec "$web_id" python manage.py shell --no-imports -c 'from django.conf import settings; from apps.configuration import runtime; from apps.correspondence.models import GmailSyncState; state = GmailSyncState.objects.filter(mailbox=runtime.get("PRR_GMAIL_MAILBOX"), environment=settings.PRR_ENVIRONMENT).first(); ready = state is not None and state.last_synced_at is not None; print(state.last_synced_at.isoformat() if ready else ""); raise SystemExit(0 if ready else 1)')"
  printf "%s\n" "$scheduled_poll_baseline" | grep -Eq '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?\+00:00$'
  compose_runtime up -d --no-deps --force-recreate worker caddy
  verify_runtime_switches "$gmail_inbound_mode"
  gmail_post_deploy_poll_ready=0
  for attempt in $(seq 1 60); do
    if docker exec -e PRR_GMAIL_SCHEDULE_BASELINE="$scheduled_poll_baseline" -e PRR_GMAIL_SCHEDULE_TASK_ID="$scheduled_poll_task_id" "$web_id" python manage.py shell --no-imports -c 'import datetime as dt; import os; from django.conf import settings; from apps.configuration import runtime; from apps.correspondence.models import GmailSyncState; from config.celery import app; baseline = dt.datetime.fromisoformat(os.environ["PRR_GMAIL_SCHEDULE_BASELINE"]); task_id = os.environ["PRR_GMAIL_SCHEDULE_TASK_ID"]; result = app.AsyncResult(task_id); payload = result.result if result.successful() else None; state = GmailSyncState.objects.filter(mailbox=runtime.get("PRR_GMAIL_MAILBOX"), environment=settings.PRR_ENVIRONMENT).first(); completed = bool(isinstance(payload, dict) and payload.get("status") == "ok"); advanced = bool(completed and state is not None and state.last_synced_at is not None and state.last_synced_at > baseline); raise SystemExit(0 if advanced else 1)' >/dev/null 2>&1; then gmail_post_deploy_poll_ready=1; break; fi
    sleep 5
  done
  if test "$gmail_post_deploy_poll_ready" -ne 1; then
    # Name the tracked poll's state, so the public log says why it never
    # counted: still queued, running, failed, returned a non-ok status, or
    # succeeded without moving the checkpoint (or advanced_late, when the
    # poll finished between the last check and this one).
    docker exec -e PRR_GMAIL_SCHEDULE_BASELINE="$scheduled_poll_baseline" -e PRR_GMAIL_SCHEDULE_TASK_ID="$scheduled_poll_task_id" "$web_id" python manage.py shell --no-imports -c 'import datetime as dt; import os; from django.conf import settings; from apps.configuration import runtime; from apps.correspondence.models import GmailSyncState; from config.celery import app; baseline = dt.datetime.fromisoformat(os.environ["PRR_GMAIL_SCHEDULE_BASELINE"]); result = app.AsyncResult(os.environ["PRR_GMAIL_SCHEDULE_TASK_ID"]); state = result.state; payload = result.result if state == "SUCCESS" else None; sync = GmailSyncState.objects.filter(mailbox=runtime.get("PRR_GMAIL_MAILBOX"), environment=settings.PRR_ENVIRONMENT).first(); known = {"PENDING": "pending", "STARTED": "started", "FAILURE": "failure", "RETRY": "retry", "REVOKED": "revoked"}; code = known.get(state, "state_" + "".join(c for c in str(state).lower() if c.isalpha() or c == "_")) if state != "SUCCESS" else ("not_ok" if not (isinstance(payload, dict) and payload.get("status") == "ok") else ("not_advanced" if sync is None or sync.last_synced_at is None or sync.last_synced_at <= baseline else "advanced_late")); print("gmail_post_deploy_poll_" + code)' 2>/dev/null | grep -E '^gmail_post_deploy_poll_[a-z_]+$' >&2 || true
    echo "gmail_post_deploy_poll_not_completed" >&2; false
  fi
else
  compose_runtime up -d --no-deps --force-recreate worker beat caddy
  verify_runtime_switches "$gmail_inbound_mode"
fi
public_intake_cookie_jar="$(mktemp /tmp/prr-public-intake-cookie.XXXXXX)"
public_intake_page="$(mktemp /tmp/prr-public-intake-page.XXXXXX)"
cleanup_public_intake_probe() { rm -f -- "$public_intake_cookie_jar" "$public_intake_page"; }
trap cleanup_public_intake_probe EXIT
public_intake_ready=0
for attempt in $(seq 1 6); do
  if curl --proto '=https' --connect-timeout 10 --max-time 30 --fail --silent --show-error --output "$public_intake_page" --cookie-jar "$public_intake_cookie_jar" "https://prr.psd401.net/request"; then public_intake_ready=1; break; fi
  sleep 5
done
if test "$public_intake_ready" -ne 1; then echo "public_intake_bootstrap_unavailable" >&2; false; fi
if ! python3 - "$public_intake_cookie_jar" "prr.psd401.net" <<'PY'
import pathlib
import sys
path = pathlib.Path(sys.argv[1])
hostname = sys.argv[2]
cookies = {}
for raw_line in path.read_text(encoding='utf-8').splitlines():
    http_only = raw_line.startswith('#HttpOnly_')
    line = raw_line.removeprefix('#HttpOnly_') if http_only else raw_line
    if not line or line.startswith('#'): continue
    fields = line.split('\t')
    if len(fields) == 7: cookies[fields[5]] = (fields[0], fields[2], fields[3], fields[6], http_only)
csrf = cookies.get('csrftoken')
form = cookies.get('prr_public_intake')
valid_csrf = bool(csrf and csrf[0] == hostname and csrf[1] == '/' and csrf[2] == 'TRUE' and csrf[3] and not csrf[4])
valid_form = bool(form and form[0] == hostname and form[1] == '/api/public/requests/' and form[2] == 'TRUE' and form[3] and form[4])
raise SystemExit(0 if valid_csrf and valid_form else 'public intake bootstrap cookies are invalid')
PY
then echo "public_intake_bootstrap_unavailable" >&2; false; fi
if ! public_intake_asset="$(python3 - "$public_intake_page" <<'PY'
import pathlib
import re
import sys
from html.parser import HTMLParser
class ScriptParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.module_sources = []
    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'script' and values.get('type') == 'module' and values.get('src'): self.module_sources.append(values['src'])
page = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')
if 'Frontend build not found' in page: raise SystemExit('public intake frontend fallback is active')
parser = ScriptParser()
parser.feed(page)
if len(parser.module_sources) != 1 or re.fullmatch(r'/static/app/assets/[A-Za-z0-9._-]+[.]js', parser.module_sources[0]) is None: raise SystemExit('public intake frontend entry asset is invalid')
print(parser.module_sources[0])
PY
)"; then echo "public_intake_asset_unavailable" >&2; false; fi
if ! curl --proto '=https' --connect-timeout 10 --max-time 30 --fail --silent --show-error --output /dev/null "https://prr.psd401.net$public_intake_asset"; then echo "public_intake_asset_unavailable" >&2; false; fi
cleanup_public_intake_probe
trap - EXIT
trap - ERR TERM INT HUP
ln -sfn "$release" /srv/prr/cdk-current
printf "%s\n" "$version" > /srv/prr/cdk-current-version
rm -f -- "$archive"
prr_pinned_images() {
  python3 - <<'PY'
import json
import pathlib
path = pathlib.Path('/srv/prr/deployed-release.json')
pinned = set()
if path.exists():
    try: record = json.loads(path.read_text(encoding='utf-8'))
    except ValueError: record = {}
    if isinstance(record, dict):
        # The live release and every retained rollback target.
        for scope in (record, record.get('rollback')):
            if isinstance(scope, dict):
                value = scope.get('image_id')
                if isinstance(value, str) and value.startswith('sha256:'):
                    pinned.add(value)
print(chr(10).join(sorted(pinned)))
PY
}
prr_pinned="$(prr_pinned_images 2>/dev/null || true)"
for prr_image in $(docker images -q --no-trunc | sort -u); do
  case "$prr_pinned" in *"$prr_image"*) continue ;; esac
  docker rmi "$prr_image" >/dev/null 2>&1 || true
done
docker builder prune -f >/dev/null 2>&1 || true
prr_prunable_releases() {
  python3 - "$release" <<'PY'
import json
import os
import pathlib
import re
import stat
import subprocess
import sys
releases = pathlib.Path('/srv/prr/cdk-releases')
# A margin, so a release nothing happens to pin is still on the host to
# look at after a bad deploy.
keep_recent = 3
name_pattern = re.compile(r'^[0-9a-f]{16,128}$')
# A path anywhere inside a release directory pins that release, so a
# reference to one file in it counts as much as one to the directory.
path_pattern = re.compile(r'^/srv/prr/cdk-releases/([0-9a-f]{16,128})(?:/.*)?$')
pinned = set()
def pin(value):
    if not isinstance(value, str): return
    match = path_pattern.match(value)
    if match: pinned.add(match.group(1))
    elif name_pattern.match(value): pinned.add(value)
# The release this deployment just made live.
pin(sys.argv[1])
# And the live release as the host itself resolves it: the symlink
# prr-compose follows. Reading it rather than trusting the argument keeps
# whatever is actually serving out of the prune.
pin(os.path.realpath('/srv/prr/cdk-current'))
# Every release the deployment record names -- the live one and the
# rollback target. The whole record is walked rather than known keys:
# its schema is owned outside this script, and keeping one directory too
# many costs disk while keeping one too few costs the ability to go back.
# Today nothing in a CDK deploy writes this file; it is read if present.
record_path = pathlib.Path('/srv/prr/deployed-release.json')
record = {}
if record_path.exists():
    # A record that is present but unreadable or corrupt is not evidence
    # that it pins nothing, so it refuses to decide rather than dropping
    # the rollback pin it cannot read.
    try: record = json.loads(record_path.read_text(encoding='utf-8'))
    except (OSError, ValueError): raise SystemExit(69)
def pin_tree(node, depth=0):
    if depth > 8: return
    if isinstance(node, dict):
        for value in node.values(): pin_tree(value, depth + 1)
    elif isinstance(node, list):
        for value in node: pin_tree(value, depth + 1)
    else: pin(node)
pin_tree(record)
# Every container, and for each one its
# com.docker.compose.project.working_dir label -- where that project's
# compose files and .env.app live, which this script's own rollback path
# reads to restore the previous runtime -- plus every bind-mount source,
# which also catches a container someone started by hand against an old
# release to look at it. `--all` so that a container which is merely
# stopped keeps the directory it would need on its next start.
container_format = '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}{{ println }}{{ range .Mounts }}{{ println .Source }}{{ end }}'
def docker(*argv):
    return subprocess.run(('docker',) + argv, capture_output=True, text=True, timeout=120, check=True).stdout
# Failing to read any of this is not evidence that nothing holds a
# release, so it prunes nothing at all -- and exits non-zero so the
# deployment output says so. Silence is how the disk filled the first
# time; a prune that quietly stops running would fill it again.
try:
    for container in docker('ps', '--all', '--quiet', '--no-trunc').split():
        for line in docker('inspect', '--format', container_format, container).splitlines(): pin(line.strip())
except (OSError, subprocess.SubprocessError):
    raise SystemExit(69)
candidates = []
try: entries = sorted(releases.iterdir())
except OSError: raise SystemExit(69)
for entry in entries:
    # Anything that is not a release-hash directory is left alone: a
    # half-unpacked `<hash>.stage`, a symlink, an operator's own file.
    if not name_pattern.match(entry.name): continue
    try: evidence = entry.lstat()
    except OSError: continue
    if not stat.S_ISDIR(evidence.st_mode): continue
    candidates.append((evidence.st_mtime, entry.name))
for _, name in sorted(candidates, reverse=True)[:keep_recent]: pinned.add(name)
print(chr(10).join(sorted(name for _, name in candidates if name not in pinned)))
PY
}
if prr_prunable="$(prr_prunable_releases 2>/dev/null)"; then
  for prr_release_name in $prr_prunable; do
    case "$prr_release_name" in *[!0-9a-f]*|"") continue ;; esac
    rm -rf -- "/srv/prr/cdk-releases/$prr_release_name" || true
  done
else
  echo "release prune skipped: the release inventory could not be read"
fi
echo "release directories after prune: $(find /srv/prr/cdk-releases -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')"
echo "root filesystem after prune: $(df -h / | awk 'NR==2 {print $4" free ("$5" used)"}')"
echo "application containers deployed by CDK"
