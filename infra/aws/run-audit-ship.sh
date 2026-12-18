#!/bin/bash
# ABOUTME: Ships audit rows added since the last run to the backups bucket, write-once.
# ABOUTME: The daily backup holds the whole ledger; this narrows the loss window to minutes.
set -Eeuo pipefail
umask 077

PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/aws-cli/current/bin:/snap/bin
export PATH

environment="${PRR_ENVIRONMENT:-prod}"
case "$environment" in
  ""|*[!a-z0-9-]*|-*|*-) echo "invalid environment" >&2; exit 64 ;;
esac
bucket="psd401-prr-backups-${environment}"
state_dir="${PRR_BACKUP_STATE_DIR:-/srv/prr/backups}"
cursor_file="$state_dir/audit-stream.last-id"
unset COMPOSE_FILE DOCKER_HOST DOCKER_CONTEXT

for command in aws docker flock gzip python3; do
  command -v "$command" >/dev/null || { echo "missing required command: $command" >&2; exit 69; }
done
install -d -m 700 "$state_dir"
exec 8>"$state_dir/audit-stream.lock"
flock -n 8 || { echo "another audit ship is running" >&2; exit 75; }

after_id=0
if [ -s "$cursor_file" ]; then
  after_id=$(tr -dc '0-9' <"$cursor_file")
  after_id=${after_id:-0}
fi

web_container=$(docker --host unix:///var/run/docker.sock ps -q \
  --filter label=com.docker.compose.project=app \
  --filter label=com.docker.compose.service=web \
  --filter status=running | head -n 1)
if [ -z "$web_container" ]; then
  echo "web is not running; nothing shipped" >&2
  exit 75
fi

work=$(mktemp -d "$state_dir/.audit-stream.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
docker --host unix:///var/run/docker.sock exec "$web_container" \
  python manage.py export_audit_log --after-id "$after_id" --settle-seconds 300 \
  >"$work/rows.jsonl" 2>"$work/export.err"
lag=$(sed -n 's/.*audit-stream-lag-seconds=\([0-9][0-9]*\).*/\1/p' "$work/export.err" | tail -n 1)
publish_lag() {
  # Rows are held back while a write transaction is open; the alarm fires if
  # this stays over an hour or stops arriving.
  aws cloudwatch put-metric-data \
    --namespace PSD401/PRR \
    --metric-data "MetricName=AuditStreamLagSeconds,Dimensions=[{Name=Environment,Value=${environment}}],Value=${lag:-0},Unit=Seconds" \
    --no-cli-pager >/dev/null || echo "could not publish audit stream lag" >&2
}
if [ ! -s "$work/rows.jsonl" ]; then
  publish_lag
  exit 0
fi
last_id=$(tail -n 1 "$work/rows.jsonl" | sed -n 's/.*"id":\([0-9][0-9]*\).*/\1/p')
first_id=$(head -n 1 "$work/rows.jsonl" | sed -n 's/.*"id":\([0-9][0-9]*\).*/\1/p')
if [ -z "$last_id" ] || [ -z "$first_id" ]; then
  echo "export did not carry row ids" >&2
  exit 70
fi
gzip -n -9 <"$work/rows.jsonl" >"$work/rows.jsonl.gz"
checksum_base64=$(python3 -c 'import base64, hashlib, sys; print(base64.b64encode(hashlib.sha256(open(sys.argv[1], "rb").read()).digest()).decode())' "$work/rows.jsonl.gz")
day=$(date -u +%Y/%m/%d)
aws s3api put-object \
  --bucket "$bucket" \
  --key "app-backups/audit-stream/${day}/${first_id}-${last_id}.jsonl.gz" \
  --body "$work/rows.jsonl.gz" \
  --if-none-match "*" \
  --checksum-algorithm SHA256 \
  --checksum-sha256 "$checksum_base64" \
  --server-side-encryption AES256 \
  --content-type application/gzip \
  --no-cli-pager >/dev/null
printf '%s\n' "$last_id" >"$work/cursor"
mv -f "$work/cursor" "$cursor_file"
publish_lag
