![header](../assets/docs/COMMITS.png)

# Commit co-authorship

Every commit from now on carries this trailer:

    Co-authored-by: OmiChrome <108952834+OmiChrome@users.noreply.github.com>

- **Local commits:** the versioned hook `.githooks/commit-msg` appends it, without adding it twice. Enable it once per clone:
  `git config core.hooksPath .githooks`. `tools/checkpoint.sh` runs this itself, so its checkpoint commits always include the trailer.
- **Bot commits:**
  - **Squash merges:** `tools/pr_merge.sh` passes the trailer in the merge's `commit_message`, so the commits GitHub creates on `main` carry it too.
  - **GitHub Actions:** the workflows (`ci.yml`, `shard.yml`) make no commits; shards upload artifacts. A future workflow that commits must run `git config core.hooksPath .githooks` first.
- **History is not rewritten.** Commits up to and including the `v1.0` state are unchanged, so tags and releases stay valid.

## History rewrite (2026-12-02)
On request, the OmiChrome trailer was added to **every past commit** with `git filter-repo --message-callback`. The callback appends the trailer as a proper trailer and skips messages that already have it. Authors, committers, dates and trees are unchanged.

Before pushing, these checks all passed:
- The commit count is the same (317 = 317).
- All 317 old→new pairs have identical tree hashes.
- Every commit carries the trailer exactly once.
- `submission/team.json` sha256 is `e852a5d66cb1c4d5a7f7340b00ee5aea84929a720076d7416ec0059eb090d902`.

| ref | old SHA | new SHA |
|---|---|---|
| `main` | `e460f757ba38d2a569bd37dcf533ea7e1e1370ce` | `8da8683f9d2b6b4799de66e13076f519c03c4573` |
| `v1.0` | `a58876e458c39fa2c8a424c630849208f197c071` | `ef4b86287c5dbc3ca9f504945738172db9c59c9c` |

**Backups:**
- `docs/backup/pre-rewrite-2026-12-02.bundle`: the full old history (`git bundle create --all`, in LFS).
- `docs/backup/commit-map.txt`: the old→new map.
- Remote branches `backup/main` and `backup/claude/lucid-pascal-1zhtkj`.

Restore with `git clone docs/backup/pre-rewrite-2026-12-02.bundle`.
