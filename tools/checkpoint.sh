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

# Privacy guard: the repo holds the organizers' simulator and hidden variants.
# Refuse to push if GitHub says the repo is public (skipped when gh is unavailable, e.g. Kaggle).
if command -v gh >/dev/null 2>&1 && [ -z "${CKPT_NO_PUSH:-}" ]; then
  PRIV="$(gh api repos/OmiChrome/Cynthia-Custodia --jq .private 2>/dev/null || echo unknown)"
  if [ "$PRIV" = "false" ]; then
    echo "[ckpt] repo is PUBLIC -> committing locally only (make it private to enable pushes)"
    CKPT_NO_PUSH=1
  fi
fi

# README (counter, best teams, findings, breaking points, progress PNG). Never fails the checkpoint.
python3 tools/update_readme.py || echo "[ckpt] README update failed (ignored)"

PATHS=(results checkpoints reports STATE.md fastsim tools pool data baselines submission kaggle tests search notebooks telemetry README.md .claude .gitignore)
EXIST=()
for p in "${PATHS[@]}"; do [ -e "$p" ] && EXIST+=("$p"); done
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
