#!/usr/bin/env python3
"""Check README.md and docs/README.md against the repo and against assets/stats.json.

  1. Every local link and image target exists (relative to the file that contains it).
  2. Every GIF in assets/ is under 8 MB.
  3. Every stats-like number in README.md equals a value in assets/stats.json, formatted the same way:
     comma thousands, 0-2 decimals, optional M (millions) or % (a fraction in stats is x 100).
     Plain integers under 1000 and bare years are not checked: they are counts, slots, costs, ranks.
     Code fences and inline code are not scanned (commands, identifiers, paper IDs).
  4. The named classes (grand total, L, public, aggressive, patient, G, Actions minutes, full team
     space, and P when policy.holdout exists) each appear in README.md in their stats format.

Prints at most 10 lines. Exit 0 = pass, 1 = fail.
  python tools/check_readme.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import List, Tuple

REPO = Path(__file__).resolve().parent.parent
README = REPO / "README.md"
DOCS_README = REPO / "docs" / "README.md"
STATS = REPO / "assets" / "stats.json"
GIF_LIMIT = 8 * 1024 * 1024
MAX_LINES = 10
MAX_DETAIL = 4

FENCE_RE = re.compile(r"```.*?```", re.S)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
CODE_SPAN_RE = re.compile(r"`[^`\n]*`")
MD_LINK_RE = re.compile(r"!?\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
ATTR_RE = re.compile(r"\b(?:src|href)\s*=\s*[\"']([^\"']+)[\"']")
TAG_RE = re.compile(r"<[^>]+>")
MD_TARGET_RE = re.compile(r"\]\([^)]*\)")
TOKEN_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(%|M(?!\w))?")
BADGES = [  # shields.io badge messages carry numbers inside the URL
    (re.compile(r"battles%20simulated-([\d.]+)M"), "M"),
    (re.compile(r"win%20rate-([\d.]+)%25"), "%"),
]
EXTERNAL = ("http://", "https://", "mailto:", "data:", "#")


def stat_values(obj, out: List[float]) -> None:
    """Collect every number in stats.json, including numbers embedded in strings (e.g. '1.26 x 10^47')."""
    if obj is None or isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, str):
        out.extend(float(m) for m in re.findall(r"\d+(?:\.\d+)?", obj))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k not in ("generated_at", "team_hash"):
                stat_values(v, out)
    elif isinstance(obj, list):
        for v in obj:
            stat_values(v, out)


def value_matches(value: float, decimals: int, suffix: str, leaves: List[float]) -> bool:
    """True if some stats value, rendered with `decimals` places (and M or % if given), equals `value`."""
    target = abs(round(value, decimals))
    for v in leaves:
        if suffix == "M":
            candidates = [v / 1e6]
        elif suffix == "%":
            candidates = [v, 100 * v] if abs(v) <= 1 else [v]
        else:
            candidates = [v]
        if any(abs(abs(round(x, decimals)) - target) < 1e-9 for x in candidates):  # signs are not written
            return True
    return False


def clean_prose(text: str) -> str:
    """Remove code fences, comments, tags and link targets: what remains is the prose and tables."""
    text = COMMENT_RE.sub("", FENCE_RE.sub("", text))
    return MD_TARGET_RE.sub("]", TAG_RE.sub("", CODE_SPAN_RE.sub("", text)))


def link_targets(text: str) -> List[str]:
    text = COMMENT_RE.sub("", FENCE_RE.sub("", text))
    return [m.group(1) for m in MD_LINK_RE.finditer(text)] + [m.group(1) for m in ATTR_RE.finditer(text)]


def named_classes(stats: dict) -> dict:
    """Each named value as it must appear in README.md (format-aware)."""
    sc, g = stats["final"]["scores"], stats["fresh_pool_G"]
    classes = {
        "grand total": f"{stats['battles']['grand_total']:,}",
        "L": f"{sc['L']:.1f}",
        "public": f"{sc['public']:.2f}",
        "aggressive": f"{sc['aggressive']:.2f}",
        "patient": f"{sc['patient']:.2f}",
        "G": f"{100 * g['G']:.1f}",
        "Actions minutes": f"{stats['actions']['minutes']:,.0f}",
        "full team space": stats["combinatorics"]["full_team_space"]["team_space"]["sci"],
    }
    holdout = (stats.get("policy") or {}).get("holdout")
    if holdout and "e96a49+policy" in holdout.get("results", {}):
        classes["P"] = f"{100 * holdout['results']['e96a49+policy']['P']:.1f}"
    return classes


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def main() -> int:
    problems: List[str] = []
    if not STATS.exists():
        print("[check_readme] assets/stats.json missing; run tools/build_stats.py")
        return 1
    stats = json.loads(STATS.read_text(encoding="utf-8"))

    # 1 + 2: link and image targets, and GIF sizes
    n_links, gifs = 0, {}
    for path in (README, DOCS_README):
        for target in link_targets(path.read_text(encoding="utf-8")):
            if target.startswith(EXTERNAL):
                continue
            rel = target.split("#", 1)[0].split("?", 1)[0]
            if not rel:
                continue
            n_links += 1
            resolved = (path.parent / rel).resolve()
            if not resolved.exists():
                problems.append(f"{_rel(path)}: missing target {target}")
            elif resolved.suffix.lower() == ".gif":
                gifs[resolved] = resolved.stat().st_size
    for gif in (REPO / "assets").rglob("*.gif"):
        gifs.setdefault(gif.resolve(), gif.stat().st_size)
    biggest = max(gifs.values(), default=0)
    for path, size in gifs.items():
        if size >= GIF_LIMIT:
            problems.append(f"{_rel(path)} is {size / 2**20:.1f} MB (limit 8 MB)")

    # 3: every stats-like number in README.md must be a stats.json value, formatted the same way
    leaves: List[float] = []
    stat_values(stats, leaves)
    raw = README.read_text(encoding="utf-8")
    prose = clean_prose(raw)
    tokens: List[Tuple[str, float, int, str]] = []  # (where, value, decimals, suffix)
    for ln, line in enumerate(prose.splitlines(), 1):
        for m in TOKEN_RE.finditer(line):
            text, suffix = m.group(1), m.group(2) or ""
            if not suffix and "." not in text and "," not in text and (float(text) < 1000 or 1900 <= float(text) <= 2100):
                continue  # counts, slots, costs, ranks, years
            decimals = len(text.split(".")[1]) if "." in text else 0
            tokens.append((f"README.md:{ln} '{m.group(0)}'", float(text.replace(",", "")), decimals, suffix))
    for pattern, suffix in BADGES:
        for m in pattern.finditer(raw):
            text = m.group(1)
            decimals = len(text.split(".")[1]) if "." in text else 0
            tokens.append((f"README.md badge '{m.group(0)}'", float(text), decimals, suffix))
    bad = [where for where, v, d, s in tokens if not value_matches(v, d, s, leaves)]
    problems.extend(f"{where} matches no stats.json value" for where in bad)

    # 4: the named classes appear in their stats format
    classes = named_classes(stats)
    missing = [name for name, text in classes.items() if text not in prose and text not in raw]
    problems.extend(f"named value {name} ({classes[name]}) not in README.md" for name in missing)

    summary = [
        f"links: {n_links} local targets in README.md and docs/README.md, {sum('missing target' in p for p in problems)} missing",
        f"gifs: {len(gifs)} checked, largest {biggest / 2**20:.2f} MB (limit 8 MB)",
        f"numbers: {len(tokens)} stats-like numbers in README.md, {len(bad)} not in stats.json",
        f"classes: {len(classes) - len(missing)}/{len(classes)} named values present ({', '.join(classes)})",
    ]
    out = summary + [f"FAIL {p}" for p in problems[:MAX_DETAIL]]
    if len(problems) > MAX_DETAIL:
        out.append(f"... {len(problems) - MAX_DETAIL} more failures")
    out.append("result: " + ("FAIL" if problems else "PASS"))
    print("\n".join(out[:MAX_LINES]))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
