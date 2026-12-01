#!/usr/bin/env bash
# Launch a Kaggle script kernel that runs a shell command inside the unpacked repo.
# Usage: kaggle/launch.sh <slug> <accelerator: none|TpuV5E8> "<command>"
#   results land in /kaggle/working/out/results; fetch with: kaggle kernels output omichrome/<slug> -p <dir>
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SLUG="$1"; ACC="$2"; CMD="$3"; OWNER="${KAGGLE_OWNER:-omichrome}"
D="${TMPDIR:-/tmp}/kjob-$SLUG"; rm -rf "$D"; mkdir -p "$D"
python3 - "$HERE/job_template.py" "$D/job.py" "$CMD" <<'PY'
import sys; s=open(sys.argv[1]).read().replace("__JOB_CMD__", sys.argv[3]); open(sys.argv[2],"w").write(s)
PY
cat > "$D/kernel-metadata.json" <<J
{"id": "$OWNER/$SLUG", "title": "$SLUG", "code_file": "job.py", "language": "python",
 "kernel_type": "script", "is_private": true, "enable_gpu": false, "enable_tpu": $( [ "$ACC" = none ] && echo false || echo true ),
 "enable_internet": true, "dataset_sources": ["$OWNER/cynthia-code"], "competition_sources": [], "kernel_sources": []}
J
if [ "$ACC" = none ]; then kaggle kernels push -p "$D"; else kaggle kernels push -p "$D" --accelerator "$ACC"; fi
