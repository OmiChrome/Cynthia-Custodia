"""Shared helpers for the analyst tools: intervals, paired tests, output paths, plotting setup."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[2]
ANALYSIS_DIR = REPO / "checkpoints" / "analysis"
PLOTS_DIR = REPO / "notebooks" / "plots"
TIER1 = ("public", "aggressive", "patient")


def wilson(k: int, n: int, z: float = 1.959963984540054) -> Tuple[float, float, float]:
    """(p, lo, hi) Wilson 95% interval for k successes out of n."""
    if n <= 0:
        return (float("nan"), float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (p, max(0.0, centre - half), min(1.0, centre + half))


def mcnemar_z(b: int, c: int) -> float:
    """Paired z on discordant pairs: b = base wins only, c = alternative wins only."""
    if b + c == 0:
        return 0.0
    return (c - b) / math.sqrt(b + c)


def mean_ci(values: Sequence[float], z: float = 1.959963984540054) -> Tuple[float, float, float]:
    """Mean with a normal-approximation 95% CI (values are per-battle 0/1 or differences)."""
    n = len(values)
    if n < 2:
        m = float(values[0]) if n else float("nan")
        return (m, m, m)
    m = sum(values) / n
    var = sum((x - m) ** 2 for x in values) / (n - 1)
    se = math.sqrt(var / n)
    return (m, m - z * se, m + z * se)


def mean_of_rates_ci(ks: Sequence[int], ns: Sequence[int]) -> Tuple[float, float, float]:
    """Mean of independent per-variant win rates (the official score form), with its 95% CI.
    SE of the mean = sqrt(sum p(1-p)/n) / K. Wilson-free; reported with the per-variant intervals."""
    ps = [k / n for k, n in zip(ks, ns)]
    k_ = len(ps)
    m = sum(ps) / k_
    se = math.sqrt(sum(p * (1 - p) / n for p, n in zip(ps, ns))) / k_
    z = 1.959963984540054
    return (m, max(0.0, m - z * se), min(1.0, m + z * se))


def pct(x: float) -> str:
    return "nan" if x != x else f"{100 * x:.1f}%"


def ci_str(k: int, n: int) -> str:
    p, lo, hi = wilson(k, n)
    return f"{100 * p:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}] (k={k}, n={n})"


def md_table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    out = ["| " + " | ".join(str(h) for h in header) + " |",
           "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def out_dir(name: str) -> Path:
    d = ANALYSIS_DIR / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True, default=str), encoding="utf-8")


def plot_name(name: str, what: str) -> Path:
    """Plot path. Per-team plots are named analysis_<name>_<what>.png in notebooks/plots/."""
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    return PLOTS_DIR / f"analysis_{name}_{what}.png"


def mpl():
    """matplotlib with a non-interactive backend and a plain style (no GUI needed)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt
