#!/bin/bash
# ABOUTME: Rehearses deploy/release.sh against warm, cold
# ABOUTME: and partial production stacks. Requires a running Docker daemon.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

docker info >/dev/null 2>&1 || {
  echo "rehearsal requires a running Docker daemon" >&2
  exit 69
}

# The script targets Ubuntu: bash 5 array expansion, flock, /srv/prr, and an
# `ubuntu` account all have to be real for the rehearsal to mean anything.
# The scripts are mounted read-only and copied, so everything the rehearsal
# writes stays in the container and goes with it.
docker run --rm -v "$here/..:/src:ro" "${PRR_REHEARSAL_IMAGE:-ubuntu:24.04}" bash -c '
  set -eu
  { apt-get update && apt-get install -y python3; } >/tmp/apt.log 2>&1 || {
    cat /tmp/apt.log >&2
    echo "rehearsal could not install python3" >&2
    exit 69
  }
  mkdir /rehearsal
  cp -R /src/rehearsal/bin /src/rehearsal/run.sh /src/release.sh /rehearsal/
  exec bash /rehearsal/run.sh'
