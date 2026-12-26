#!/usr/bin/env bash
# Wait for a started container, with a limit counted from the start of the container.
#
# Usage: wait_for_container.sh health|warmup NAME STARTED LIMIT
#   STARTED  the start of the container, in seconds since the epoch (date +%s)
#   LIMIT    seconds, counted from STARTED
#   health   wait for the Docker health status "healthy"; a status read for the
#            first time after the limit passes when it is "healthy"
#   warmup   wait for the log line "start: Warm-up done" of src/start.py; a
#            "Warm-up failed" line or the limit fails the wait
# On a failure the script prints the container log and exits 1.
# Used by the Docker build check of ci.yml and by the image job of deploy.yml, so
# that both wait in the same way.
set -eu

if [ "$#" -ne 4 ]; then
  echo "usage: $0 health|warmup NAME STARTED LIMIT" >&2
  exit 2
fi
mode=$1
name=$2
deadline=$(($3 + $4))

case "$mode" in
  health)
    # The Docker health check has its own start period: poll the status. docker
    # inspect does not tell when the container turned healthy (docker events does,
    # but the daemon keeps only its last 256 events), so a wait that starts after
    # the limit (ci.yml, after a slow browser install) accepts "healthy". The sleep
    # stops at the limit, so a wait that starts with the container (deploy.yml)
    # reads a last time there.
    while :; do
      status=$(docker inspect "$name" --format '{{.State.Health.Status}}') || { docker logs "$name"; exit 1; }
      echo "container health: $status"
      [ "$status" = healthy ] && exit 0
      left=$((deadline - $(date +%s)))
      if [ "$left" -le 0 ]; then docker logs "$name"; exit 1; fi
      sleep $((left < 5 ? left : 5))
    done
    ;;
  warmup)
    while :; do
      # --until hides a line that came after the limit.
      logs=$(docker logs --until "$deadline" "$name" 2>&1) || { echo "$logs"; exit 1; }
      if grep -q 'start: Warm-up done' <<<"$logs"; then
        echo "the $name container logged the warm-up done line"
        exit 0
      fi
      if grep -q 'start: Warm-up failed' <<<"$logs"; then break; fi
      if [ "$(date +%s)" -ge "$deadline" ]; then break; fi
      sleep 2
    done
    echo "no good warm-up line from the $name container"
    docker logs "$name"
    exit 1
    ;;
  *)
    echo "unknown mode: $mode" >&2
    exit 2
    ;;
esac
