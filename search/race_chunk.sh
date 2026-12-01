#!/usr/bin/env bash
# Run ONE racing generation, then re-enqueue itself (so other queued jobs can interleave), until race.py writes STOPPED.
# Usage (enqueue once): tools/jobqueue.py add --name S2-race -- "bash search/race_chunk.sh S2_race1 <extra race.py args>"
set -uo pipefail
cd "$(dirname "$0")/.."
RUN="$1"; shift
python3 search/race.py --run "$RUN" --once "$@"
rc=$?
if [ $rc -ne 0 ]; then echo "[race_chunk] race.py failed rc=$rc (job will be retried by the queue)"; exit $rc; fi
python3 search/publish.py || true
if [ -f "checkpoints/$RUN/STOPPED" ]; then echo "[race_chunk] STOPPED: $(cat checkpoints/$RUN/STOPPED)"; exit 0; fi
python3 tools/jobqueue.py add --name "S2-race-$RUN" -- "bash search/race_chunk.sh $RUN $*"
