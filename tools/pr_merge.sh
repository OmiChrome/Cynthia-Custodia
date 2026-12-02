#!/usr/bin/env bash
# Open (or find) a PR from <branch> to main, wait for its head commit's check runs, squash-merge it only if all
# succeeded, then bring the local branch up to main. REST only (gh api). Never force-pushes, never rewrites history.
# Usage: tools/pr_merge.sh <branch>      Env: MAX_WAIT_MIN (default 45), CYNTHIA_REPO_SLUG.
# The local merge commit (if the squash made one) is NOT pushed here; push it with tools/checkpoint.sh.
set -euo pipefail

BRANCH="${1:?usage: tools/pr_merge.sh <branch>}"
SLUG="${CYNTHIA_REPO_SLUG:-OmiChrome/Cynthia-Custodia}"
MAX_WAIT_MIN="${MAX_WAIT_MIN:-45}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

log() { echo "[pr_merge] $*"; }
fail() { echo "[pr_merge] FAILED: $*" >&2; exit 1; }

[ "$(git rev-parse --abbrev-ref HEAD)" = "$BRANCH" ] || fail "run this from branch $BRANCH (current: $(git rev-parse --abbrev-ref HEAD))"

HEAD_SHA="$(git ls-remote origin "refs/heads/$BRANCH" | cut -f1)"
[ -n "$HEAD_SHA" ] || fail "branch $BRANCH is not on origin; push it with tools/checkpoint.sh first"
git fetch -q origin "$BRANCH" main

# 1. find the open PR; if there is none, open one unless the head commit is already in main
PR_NUM="$(gh api "repos/$SLUG/pulls?state=open&base=main&head=${SLUG%%/*}:$BRANCH" --jq '.[0].number // empty')"
if [ -z "$PR_NUM" ]; then
  if git merge-base --is-ancestor "$HEAD_SHA" origin/main 2>/dev/null; then
    log "head $HEAD_SHA is already contained in origin/main; nothing to merge"
  else
    TITLE="$(git log -1 --format=%s "origin/$BRANCH")"
    BODY="$(printf '%s\n\n%s\n\n%s\n' \
      "Phase 4 ops: CI workflow, shard workflow (GitHub Actions compute), collector, README generator, job specs." \
      "Merged by tools/pr_merge.sh once every check run on the head commit succeeded." \
      "🤖 Generated with [Claude Code](https://claude.com/claude-code)")"
    PR_NUM="$(gh api -X POST "repos/$SLUG/pulls" -f title="$TITLE" -f head="$BRANCH" -f base=main -f body="$BODY" --jq .number)"
    log "opened PR #$PR_NUM"
  fi
fi

if [ -n "$PR_NUM" ]; then
  PR_URL="$(gh api "repos/$SLUG/pulls/$PR_NUM" --jq .html_url)"
  PR_HEAD="$(gh api "repos/$SLUG/pulls/$PR_NUM" --jq .head.sha)"
  [ "$PR_HEAD" = "$HEAD_SHA" ] || fail "PR head $PR_HEAD differs from origin/$BRANCH $HEAD_SHA; push first"
  log "PR $PR_URL head $HEAD_SHA"

  # 2. wait for the head commit's check runs
  waited=0
  while :; do
    summary="$(gh api "repos/$SLUG/commits/$HEAD_SHA/check-runs?per_page=100" --jq '{
      total: (.check_runs | length),
      pending: ([.check_runs[] | select(.status != "completed")] | length),
      bad: ([.check_runs[] | select(.status == "completed" and (.conclusion != "success" and .conclusion != "skipped" and .conclusion != "neutral"))] | map(.name + "=" + .conclusion))
    }')"
    total="$(echo "$summary" | python3 -c 'import json,sys;print(json.load(sys.stdin)["total"])')"
    pending="$(echo "$summary" | python3 -c 'import json,sys;print(json.load(sys.stdin)["pending"])')"
    bad="$(echo "$summary" | python3 -c 'import json,sys;print(" ".join(json.load(sys.stdin)["bad"]))')"
    if [ -n "$bad" ]; then fail "check runs not green: $bad ($PR_URL)"; fi
    if [ "$total" -gt 0 ] && [ "$pending" -eq 0 ]; then log "all $total check run(s) green"; break; fi
    if [ "$waited" -ge $((MAX_WAIT_MIN * 60)) ]; then fail "timed out after ${MAX_WAIT_MIN} min (total=$total pending=$pending)"; fi
    log "waiting: total=$total pending=$pending"
    sleep 30; waited=$((waited + 30))
  done

  # 3. squash-merge, pinned to the reviewed head sha
  gh api -X PUT "repos/$SLUG/pulls/$PR_NUM/merge" -f merge_method=squash -f sha="$HEAD_SHA" \
    -f commit_title="$(git log -1 --format=%s "origin/$BRANCH") (#$PR_NUM)" \
    -f commit_message="$(printf 'Co-authored-by: OmiChrome <108952834+OmiChrome@users.noreply.github.com>\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>')" >/dev/null || fail "merge refused ($PR_URL)"
  log "merged $PR_URL"
fi

# 4. bring the local branch up to main (fast-forward when possible, else a merge commit; never a rewrite)
git fetch -q origin main
if git merge-base --is-ancestor origin/main HEAD 2>/dev/null; then
  log "local $BRANCH already contains origin/main"
elif git merge --ff-only -q origin/main 2>/dev/null; then
  log "local $BRANCH fast-forwarded to origin/main"
else
  git merge --no-edit -q origin/main || fail "local merge of origin/main needs manual resolution"
  log "local $BRANCH merged origin/main (merge commit, not pushed)"
fi
echo "[pr_merge] PR: ${PR_URL:-none}"
