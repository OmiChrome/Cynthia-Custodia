#!/usr/bin/env bash
# Verify vendor/sim is byte-identical to the organizers' zip (manifest made at import).
set -euo pipefail
cd "$(dirname "$0")/../vendor/sim"
sha256sum --quiet -c ../SIM_MANIFEST.sha256 && echo "vendor/sim OK (matches SIM_MANIFEST.sha256)"
