#!/bin/bash
# ABOUTME: Deploys the release a merge published: reads the releases bucket's pointer,
# ABOUTME: fetches and checks that release, runs its own release script, reports the result.
set -Eeuo pipefail
umask 077

PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/aws-cli/current/bin:/snap/bin
export PATH

environment="${PRR_ENVIRONMENT:-prod}"
case "$environment" in
  ""|*[!a-z0-9-]*|-*|*-) echo "invalid environment" >&2; exit 64 ;;
esac
bucket="psd401-prr-releases-${environment}"
state_dir="${PRR_RELEASE_PULL_STATE_DIR:-/srv/prr/release-pull}"
releases_dir="${PRR_RELEASES_DIR:-/srv/prr/cdk-releases}"

for command in aws flock python3 sha256sum; do
  command -v "$command" >/dev/null || { echo "missing required command: $command" >&2; exit 69; }
done
install -d -m 700 "$state_dir"
exec 9>"$state_dir/lock"
flock -n 9 || exit 75

# Before the move to Terraform there is no bucket or pointer: nothing to do.
# Until this host has read its first pointer, a missing bucket or key is
# quiet and any other read error (a denied read, say) is logged but doesn't
# fail the unit every minute. Once it has read one, any failure to read the
# pointer is logged and fails the unit, and the merge's apply, waiting for a
# result it never gets, fails too.
pointer="$state_dir/pointer.json"
if ! aws s3api get-object --bucket "$bucket" --key current.json "$pointer" >/dev/null 2>"$state_dir/pointer.err"; then
  if [ ! -e "$state_dir/pointer-seen" ]; then
    if ! grep -Eq '\((NoSuchKey|NoSuchBucket)\)' "$state_dir/pointer.err"; then
      echo "release pointer unreadable (no release pulled yet):" >&2
      cat "$state_dir/pointer.err" >&2
    fi
    exit 0
  fi
  echo "release pointer unreadable:" >&2
  cat "$state_dir/pointer.err" >&2
  exit 69
fi

# Every field is checked before any of it reaches a path or a command.
if ! fields="$(python3 - "$pointer" <<'PY'
import json
import re
import sys
with open(sys.argv[1], encoding="utf-8") as handle:
    pointer = json.load(handle)
if not isinstance(pointer, dict) or set(pointer) != {"request_id", "release_id", "key", "sha256", "bedrock_profile_arns"}:
    raise SystemExit("release pointer has the wrong fields")
request_id, release_id = pointer["request_id"], pointer["release_id"]
key, digest, profiles = pointer["key"], pointer["sha256"], pointer["bedrock_profile_arns"]
if not all(isinstance(value, str) for value in pointer.values()):
    raise SystemExit("release pointer values must be strings")
if not re.fullmatch(r"[0-9]{1,20}-[0-9]{1,6}", request_id):
    raise SystemExit("release pointer request_id is malformed")
if not re.fullmatch(r"[0-9a-f]{40}", release_id) or key != f"releases/{release_id}.zip":
    raise SystemExit("release pointer names no release")
if not re.fullmatch(r"[0-9a-f]{64}", digest):
    raise SystemExit("release pointer sha256 is malformed")
if not re.fullmatch(r"[A-Za-z0-9.:/=,_-]*", profiles):
    raise SystemExit("release pointer profile map is malformed")
print(request_id, release_id, key, digest, profiles, sep="\n")
PY
)"; then
  echo "release pointer rejected" >&2
  exit 65
fi
touch "$state_dir/pointer-seen"
{ read -r request_id; read -r release_id; read -r key; read -r digest; read -r profiles || true; } <<<"$fields"

# The result is kept on the host before it is uploaded, so a result that
# never reached the bucket is sent on the next run.
status_file="$state_dir/status-${request_id}.json"
report() {
  local result="$1" code="$2"
  python3 - "$request_id" "$release_id" "$result" "$code" >"$status_file" <<'PY'
import datetime
import json
import sys
request_id, release_id, result, code = sys.argv[1:5]
print(json.dumps({
    "request_id": request_id,
    "release_id": release_id,
    "result": result,
    "exit_code": int(code),
    "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
}))
PY
  upload_status
}
upload_status() {
  aws s3api put-object --bucket "$bucket" --key "status/${request_id}.json" \
    --body "$status_file" --content-type application/json >/dev/null
  printf '%s\n' "$request_id" >"$state_dir/reported.tmp"
  mv -f "$state_dir/reported.tmp" "$state_dir/reported"
}

# One attempt per request: a failed release is not retried every minute. A
# new merge, or a re-run of the merge's workflow, is a new request. A request
# that was started but never reported (the host restarted, or the run was
# killed past its own traps) is reported now: as its kept result if it has
# one, else as failed with 70.
if [ "$(cat "$state_dir/handled" 2>/dev/null || true)" = "$request_id" ]; then
  if [ "$(cat "$state_dir/reported" 2>/dev/null || true)" != "$request_id" ]; then
    if [ -s "$status_file" ]; then
      upload_status
    else
      echo "release request ${request_id} stopped before it reported" >&2
      report failed 70
    fi
  fi
  exit 0
fi
printf '%s\n' "$request_id" >"$state_dir/handled.tmp"
mv -f "$state_dir/handled.tmp" "$state_dir/handled"

# Anything that stops this script after here, an error or a signal (a
# systemd timeout or stop), still reports, so the merge's apply doesn't wait
# out its timeout. The release's own script, in the same cgroup, gets the
# signal too and rolls back.
on_stop() {
  local code="$1"
  trap - ERR TERM INT HUP
  report failed "$code" || true
  echo "release ${release_id} (request ${request_id}): stopped with ${code}" >&2
  exit "$code"
}
trap 'on_stop $?' ERR
trap 'on_stop 143' TERM
trap 'on_stop 130' INT
trap 'on_stop 129' HUP

echo "release ${release_id} (request ${request_id}): starting"
release="$releases_dir/$release_id"
if [ ! -d "$release" ]; then
  archive="$state_dir/release-${release_id}.zip"
  if ! aws s3api get-object --bucket "$bucket" --key "$key" "$archive" >/dev/null; then
    report failed 66; rm -f -- "$archive"; exit 66
  fi
  if [ "$(sha256sum "$archive" | cut -d' ' -f1)" != "$digest" ]; then
    echo "release archive does not match the pointer's sha256" >&2
    report failed 65; rm -f -- "$archive"; exit 65
  fi
  install -d -m 755 "$releases_dir"
  stage="${release}.stage"
  rm -rf -- "$stage"
  mkdir "$stage"
  python3 -m zipfile -e "$archive" "$stage"
  mv "$stage" "$release"
  rm -f -- "$archive"
fi
if [ ! -f "$release/infra/aws/prr-release.sh" ]; then
  echo "release has no infra/aws/prr-release.sh" >&2
  report failed 66; exit 66
fi

# The release's own script backs up, migrates, swaps containers and rolls
# back on failure, as the CDK association's command did.
code=0
PRR_RELEASE_ID="$release_id" \
PRR_RELEASE_BUCKET="$bucket" \
PRR_RELEASE_KEY="$key" \
PRR_RELEASE_BEDROCK_PROFILE_ARNS="$profiles" \
  /bin/bash "$release/infra/aws/prr-release.sh" || code=$?
if [ "$code" -eq 0 ]; then
  # A failed upload of a success must not be reported as a failure: the
  # kept result goes up on the next run.
  trap - ERR
  report succeeded 0
  echo "release ${release_id} (request ${request_id}): succeeded"
else
  report failed "$code"
  echo "release ${release_id} (request ${request_id}): failed with ${code}" >&2
  exit "$code"
fi
