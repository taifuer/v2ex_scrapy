#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DASHBOARD="$ROOT/analysis/v2ex-analysis"
HEALTH_URL="${DASHBOARD_HEALTH_URL:-http://127.0.0.1:3090/}"
COMPOSE=(docker compose -f "$DASHBOARD/docker-compose.yml")
COMPOSE_OVERRIDE="${DASHBOARD_COMPOSE_OVERRIDE:-$DASHBOARD/docker-compose.override.yml}"
export DASHBOARD_IMAGE_TAG="${DASHBOARD_IMAGE_TAG:-$(git -C "$ROOT" rev-parse --short=12 HEAD)}"

if [[ -f "$COMPOSE_OVERRIDE" ]]; then
    COMPOSE+=(-f "$COMPOSE_OVERRIDE")
fi

cd "$DASHBOARD"

if [[ -n "${DASHBOARD_DATA_ARCHIVE:-}" ]]; then
  if [[ ! -f "$DASHBOARD_DATA_ARCHIVE" ]]; then
    printf 'Dashboard data archive does not exist: %s\n' "$DASHBOARD_DATA_ARCHIVE" >&2
    exit 1
  fi
  "$ROOT/.venv/bin/python" "$ROOT/scripts/install_dashboard_data.py" \
    "$DASHBOARD_DATA_ARCHIVE" --target "$DASHBOARD/public"
elif [[ ! -f "$DASHBOARD/public/dynamic-manifest.json" ]]; then
  printf '%s\n' 'Local dashboard data is missing. Build it with .venv/bin/python analysis/build_analytics.py --if-changed or set DASHBOARD_DATA_ARCHIVE to a verified local archive.' >&2
  exit 1
fi

"$ROOT/.venv/bin/python" "$ROOT/scripts/audit_publication.py" \
  --public-dir "$DASHBOARD/public" --for-deploy

previous_container="$("${COMPOSE[@]}" ps -a -q dashboard 2>/dev/null || true)"
previous_image=""
previous_release=""
if [[ -n "$previous_container" ]]; then
  previous_image="$(docker inspect --format '{{.Image}}' "$previous_container" 2>/dev/null || true)"
  if [[ -n "$previous_image" ]]; then
    docker image tag "$previous_image" v2ex-dashboard:rollback
    previous_release="$(curl --fail --silent --max-time 3 "${HEALTH_URL%/}/assets/app-release.json" || true)"
  fi
fi

if [[ ! -d node_modules || package-lock.json -nt node_modules/.package-lock.json ]]; then
  npm ci
fi

npm run build
npm run test:budget
"$ROOT/.venv/bin/python" "$ROOT/scripts/verify_dashboard_release.py" \
  --dist "$DASHBOARD/dist"
"${COMPOSE[@]}" build

detail_file="$(find "$DASHBOARD/dist" -maxdepth 1 -type f -name 'dynamic-tag-details-*.json' -printf '%f\n' -quit)"

dashboard_ready() {
  curl --fail --silent --max-time 3 "$HEALTH_URL" >/dev/null 2>&1 \
    && curl --fail --silent --max-time 3 "${HEALTH_URL%/}/dynamic-manifest.json" >/dev/null 2>&1 \
    && { [[ -z "$1" ]] || curl --fail --silent --max-time 3 "${HEALTH_URL%/}/$1" >/dev/null; } \
    && { [[ -z "$2" ]] || [[ "$(curl --fail --silent --max-time 3 "${HEALTH_URL%/}/assets/app-release.json")" == "$2" ]]; }
}

if "${COMPOSE[@]}" up -d --force-recreate; then
  release="$(<"$DASHBOARD/dist/assets/app-release.json")"
  for attempt in {1..30}; do
    if dashboard_ready "$detail_file" "$release"; then
      container_id="$("${COMPOSE[@]}" ps -q dashboard)"
      image_id="$(docker inspect --format '{{.Image}}' "$container_id")"
      printf 'Dashboard is ready: %s\nCommit tag: %s\nContainer: %s\nImage: %s\n' "$HEALTH_URL" "$DASHBOARD_IMAGE_TAG" "$container_id" "$image_id"
      exit 0
    fi
    sleep 1
  done
fi

"${COMPOSE[@]}" ps || true
"${COMPOSE[@]}" logs --tail 80 dashboard || true
printf 'Dashboard health check failed: %s\n' "$HEALTH_URL" >&2

if [[ -n "$previous_image" ]]; then
  printf 'Restoring previous dashboard image: %s\n' "$previous_image" >&2
  DASHBOARD_IMAGE_TAG=rollback "${COMPOSE[@]}" up -d --force-recreate --no-build
  for attempt in {1..20}; do
    if dashboard_ready "" "$previous_release"; then
      printf 'Previous dashboard image restored successfully.\n' >&2
      exit 1
    fi
    sleep 1
  done
  printf 'Rollback health check also failed.\n' >&2
fi
exit 1
