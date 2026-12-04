#!/usr/bin/env bash
# Checkpoint: commit + push work products. Safe to call concurrently (flock-serialized).
# Usage: tools/checkpoint.sh "message"
# Env: CKPT_NO_PUSH=1 to commit only. CKPT_BRANCH overrides the branch.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
MSG="${1:-checkpoint}"
BRANCH="${CKPT_BRANCH:-$(git rev-parse --abbrev-ref HEAD)}"
LOCK="$ROOT/.git/ckpt.lock"

exec 9>"$LOCK"
flock -w 300 9 || { echo "[ckpt] could not get lock"; exit 1; }

# Visibility notice: the repo was made PUBLIC by the user's decision (2026-12-01, Phase 4 steering update).
# Pushes are allowed; this only logs the visibility (skipped when gh is unavailable, e.g. on Actions runners).
if command -v gh >/dev/null 2>&1 && [ -z "${CKPT_NO_PUSH:-}" ]; then
  PRIV="$(gh api repos/OmiChrome/Cynthia-Custodia --jq .private 2>/dev/null || echo unknown)"
  [ "$PRIV" = "false" ] && echo "[ckpt] note: repo is public"
fi

git config core.hooksPath .githooks 2>/dev/null || true  # co-author hook (docs/COMMITS.md)
# README regeneration before staging (idempotent; never fails the checkpoint).
python3 tools/readme_counter.py >/dev/null 2>&1 || echo "[ckpt] README regeneration skipped"

PATHS=(results checkpoints reports STATE.md site fastsim tools pool data baselines submission kaggle tests search notebooks telemetry README.md .claude .gitignore .github jobs requirements-ci.txt assets docs .githooks policies)
EXIST=()
for p in "${PATHS[@]}"; do [ -e "$p" ] && EXIST+=("$p"); done
# Files > 95 MB go to Git LFS (GitHub blocks > 100 MB). No history rewrite.
while IFS= read -r -d '' big; do
  rel="${big#./}"; git lfs track --filename "$rel" >/dev/null 2>&1 || git lfs track "$rel" >/dev/null 2>&1; echo "[ckpt] LFS-tracked $rel"
done < <(find "${EXIST[@]}" -type f -size +95M -not -path '*/.git/*' -print0 2>/dev/null)
[ -f .gitattributes ] && git add .gitattributes
git add -A -- "${EXIST[@]}" 2>/dev/null
if git diff --cached --quiet; then
  echo "[ckpt] nothing to commit"
else
  git commit -q -m "$MSG" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W6uR6n4TyoBw2gtwzAJf8Y" && echo "[ckpt] committed: $MSG"
fi

if [ -z "${CKPT_NO_PUSH:-}" ]; then
  for i in 1 2 3 4; do
    # Only rebase when the remote has commits we lack (e.g. a Kaggle job pushed). Avoids --autostash
    # races with live appenders to tracked files (it once dropped appended lines).
    git fetch -q origin "$BRANCH" 2>/dev/null || true
    if git rev-parse -q --verify "origin/$BRANCH" >/dev/null && ! git merge-base --is-ancestor "origin/$BRANCH" HEAD; then
      git pull -q --rebase --autostash origin "$BRANCH" 2>/dev/null || true
    fi
    if git push -q -u origin "$BRANCH"; then echo "[ckpt] pushed $BRANCH"; exit 0; fi
    sleep $((2**i))
  done
  echo "[ckpt] push FAILED after retries (commit kept locally)"; exit 2
fi
