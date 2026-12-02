# Commit co-authorship

Every commit from now on carries this trailer:

    Co-authored-by: OmiChrome <108952834+OmiChrome@users.noreply.github.com>

- **Local commits:** the versioned hook `.githooks/commit-msg` appends it, without adding it twice. Enable it once per clone:
  `git config core.hooksPath .githooks`. `tools/checkpoint.sh` runs this itself, so its checkpoint commits always include the trailer.
- **Bot commits:**
  - **Squash merges:** `tools/pr_merge.sh` passes the trailer in the merge's `commit_message`, so the commits GitHub creates on `main` carry it too.
  - **GitHub Actions:** the workflows (`ci.yml`, `shard.yml`) make no commits; shards upload artifacts. A future workflow that commits must run `git config core.hooksPath .githooks` first.
- **History is not rewritten.** Commits up to and including the `v1.0` state are unchanged, so tags and releases stay valid.
