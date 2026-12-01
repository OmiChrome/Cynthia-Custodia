#!/usr/bin/env bash
# Package the code (sim engine + data + our tools/fastsim/pool/baselines) as a PRIVATE Kaggle dataset.
# Usage: kaggle/pack.sh [version message]     (first run creates the dataset, later runs version it)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OWNER="${KAGGLE_OWNER:-omichrome}"; SLUG="cynthia-code"
STAGE="${TMPDIR:-/tmp}/cynthia-code-stage"; rm -rf "$STAGE"; mkdir -p "$STAGE"
cd "$ROOT"
tar --exclude='__pycache__' -czf "$STAGE/code.tgz" \
  vendor/sim/engine vendor/sim/config vendor/sim/cynthia_data vendor/sim/variants vendor/sim/variants_private \
  vendor/sim/examples vendor/SIM_MANIFEST.sha256 tools baselines $(ls -d fastsim pool tests data/candidates.json 2>/dev/null)
cat > "$STAGE/dataset-metadata.json" <<J
{"title": "cynthia-code", "id": "$OWNER/$SLUG", "licenses": [{"name": "other"}]}
J
if kaggle datasets status "$OWNER/$SLUG" >/dev/null 2>&1; then
  kaggle datasets version -p "$STAGE" -m "${1:-update}" -q
else
  kaggle datasets create -p "$STAGE" -q   # private by default (no --public)
fi
echo "packed $(du -h "$STAGE/code.tgz" | cut -f1)"
