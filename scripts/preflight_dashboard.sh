#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
DASHBOARD="$ROOT/analysis/v2ex-analysis"

"$PYTHON" -m unittest discover -s "$ROOT/tests" -p 'test_*.py'
"$PYTHON" "$ROOT/scripts/evaluate_title_keywords.py"
if [[ -f "$ROOT/v2ex.sqlite" ]]; then
  "$PYTHON" "$ROOT/analysis/build_analytics.py" --if-changed
elif [[ ! -f "$DASHBOARD/public/dynamic-manifest.json" ]]; then
  printf '%s\n' 'Local dashboard data is missing. Build it from v2ex.sqlite or restore a verified local archive with scripts/install_dashboard_data.py. Data is not distributed via GitHub Releases.' >&2
  exit 1
fi
"$PYTHON" "$ROOT/scripts/validate_analytics.py"

cd "$DASHBOARD"
npm run build
npm run test:budget
node --test scripts/performance-comparison.test.mjs
if [[ -f "$ROOT/v2ex.sqlite" ]]; then
  "$PYTHON" "$ROOT/scripts/verify_dashboard_release.py" --dist "$DASHBOARD/dist"
else
  "$PYTHON" "$ROOT/scripts/audit_publication.py" --public-dir "$DASHBOARD/dist"
  printf '%s\n' 'Archive validated for local preview only; deployment requires a verified source database.'
fi
npm run test:e2e
