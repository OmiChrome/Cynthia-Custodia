"""Render site/index.html from tools/site/index.tmpl.html + site/data/{stats,site}.json (no JS needed to read it).

Fills every element with data-k="dotted.path" (data-f picks the format) and the <!--@block--> placeholders with
static HTML/SVG (cards, charts, bars, heatmap, timeline). app.js only animates what is already there.
"""
from __future__ import annotations

import html
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMPL = ROOT / "tools" / "site" / "index.tmpl.html"
SITE = ROOT / "site"
ROLES = {
    "slaking": "Tank lead. No Truant in this engine, so it attacks every turn.",
    "marill": "Priority Aqua Jet finisher.", "garchomp": "Main sweeper.", "delibird": "Ice Shard sniper.",
    "gliscor": "Second wall. Electric-immune.", "azurill": "1-point cleaner.",
}
SN = {"hp": "HP", "attack": "Atk", "defense": "Def", "sp_atk": "Sp.Atk", "sp_def": "Sp.Def", "speed": "Spe"}
E = html.escape


def get(o, path):
    for k in path.split("."):
        o = o[int(k)] if isinstance(o, list) else o.get(k) if isinstance(o, dict) else None
        if o is None:
            return None
    return o


def fmt(v):
    return f"{round(v):,}" if isinstance(v, (int, float)) else str(v)


def title(s):
    return " ".join(w.capitalize() for w in s.split("-"))


def sp(s, shiny=False):
    return f"assets/sp/{s}{'-shiny' if shiny else ''}.gif"


def pct(v, d=1):
    return f"{v:.{d}f}%"


def blocks(S, D):
    name = lambda s: D["names"].get(s, title(s))  # noqa: E731
    F1, out = S["final"]["scores"], {}
    out["drift"] = "".join(
        f'<div class="pw" data-p="{0.15 + (i % 3) * 0.12:.2f}" style="position:absolute;left:{x}%;top:{y}%">'
        f'<img src="{sp(s)}" alt="" style="animation-delay:-{i * 1.4:.1f}s"></div>'
        for i, (s, (x, y)) in enumerate(zip(D["cynthia"]["public"], [(4, 10), (82, 6), (70, 62), (8, 70), (44, 82), (90, 40)])))
    rows = [("public", "Public", ""), ("aggressive", "Aggressive", "hidden"), ("patient", "Patient", "hidden"),
            ("giratina", "Giratina mode", "only with a custom policy")]
    out["rows"] = "".join(
        f'<div class="row"><h3>{t}{f" <em>{em}</em>" if em else ""}</h3>'
        + "".join(f'<img src="{sp(s)}" alt="{E(name(s))}" title="{E(name(s))}" width="80" height="80" loading="lazy">' for s in D["cynthia"][k])
        + "</div>" for k, t, em in rows)

    cards = []
    for i, m in enumerate(D["team"]):
        stats = "".join(f'<div class="stat"><span>{SN.get(k, k)}</span><b>{v}</b><i style="transform:scaleX({min(1, v / 160):.3f})"></i></div>'
                        for k, v in m["base"].items())
        cards.append(
            f'<button class="card reveal" aria-label="{E(m["name"])}, tap to flip"><div class="in3d">'
            f'<div class="face front glass"><span class="slot">SLOT {i + 1}{" · LEAD" if i == 0 else ""}</span><span class="cost">{m["cost"]}</span>'
            f'<div class="spr"><img class="nm" src="{sp(m["species"])}" alt="{E(m["name"])}" width="160" height="160" loading="lazy">'
            f'<img class="sh" src="{sp(m["species"], True)}" alt="" width="160" height="160" loading="lazy"></div>'
            f'<h3>{E(m["name"])}</h3><ol class="moves">{"".join(f"<li>{title(x)}</li>" for x in m["moves"])}</ol>'
            f'<p class="role">{ROLES.get(m["species"], "")}</p></div>'
            f'<div class="face back glass"><h3>{E(m["name"])}</h3><p class="sub">{" / ".join(title(t) for t in m["types"])} · BST {m["bst"]} · cost {m["cost"]}</p>{stats}</div>'
            f'</div></button>')
    out["cards"] = "".join(cards)

    # glow-up line chart
    pts, best = [], -1.0
    for p in S["progress"]:
        if p["best_L"] > best + 0.05:
            best = p["best_L"]
            pts.append(p)
    lbl = ["Best known team", "CP-SAT start", "Racing", "Move order", "Filler swap"]
    mk = ["delibird", "slaking", "garchomp", "gliscor", "marill"]
    x0, x1, y0, y1, lo, hi, H = 60, 740, 330, 100, 60, 100, 420
    X = lambda i: x0 + (x1 - x0) * i / max(1, len(pts) - 1)  # noqa: E731
    Y = lambda v: y0 - (y0 - y1) * (v - lo) / (hi - lo)  # noqa: E731
    g = "".join(f'<line class="grid" x1="{x0}" x2="{x1}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/><text x="8" y="{Y(v) + 6:.1f}">{v}%</text>'
                for v in range(lo, hi + 1, 10))
    g += '<path class="ln" d="' + " ".join(f"{'L' if i else 'M'}{X(i):.1f},{Y(p['best_L']):.1f}" for i, p in enumerate(pts)) + '"/>'
    for i, p in enumerate(pts):
        x, y, up = X(i), Y(p["best_L"]), (1 if i else -1)
        ta = "start" if i == 0 else "end" if i == len(pts) - 1 else "middle"
        g += (f'<g class="pt"><circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="#F08FA8" stroke="#1A1416" stroke-width="3"/>'
              f'<image class="mk" href="{sp(mk[i] if i < len(mk) else "slaking")}" x="{x - 32:.1f}" y="{y - 74:.1f}" width="64" height="64"/>'
              f'<text class="lab" x="{x:.1f}" y="{y + (44 if up > 0 else -84):.1f}" text-anchor="{ta}">{pct(p["best_L"])}</text>'
              f'<text x="{x:.1f}" y="{y + (66 if up > 0 else -120):.1f}" text-anchor="{ta}">{lbl[i] if i < len(lbl) else ""}</text></g>')
    g += (f'<text x="{x0}" y="{H - 14}">{fmt(pts[0]["battles"])} battles</text>'
          f'<text x="{x1}" y="{H - 14}" text-anchor="end">{fmt(pts[-1]["battles"])} battles</text>')
    out["glow"] = g

    # scoreboard (both modes baked; JS toggles which one is shown)
    B, PR = S["baselines"]["teams"], S["policy"]["holdout"]["results"]
    short = lambda n: re.sub(r"\s*\(.*", "", n.split("/")[-1]).replace(".json", "")  # noqa: E731
    team_rows = [("Ours", True, {**F1, "mean": F1["L"]})] + [(short(b["name"]), False, b) for b in B]
    pol_keys = [("e96a49 no policy", "Our team, no policy", False), ("e96a49+datasage policy", "+ DataSage policy", False),
                ("e96a49+meomeow policy", "+ MEOMEOW policy", False), ("e96a49+policy", "+ our policy", False),
                ("a46047+policy", "Policy team + our policy", True)]
    pol_rows = [(n, us, {k: 100 * v for k, v in PR[key].items()}) for key, n, us in pol_keys if key in PR]
    modes = [
        ("team", [("public", "Public"), ("aggressive", "Aggressive"), ("patient", "Patient"), ("mean", "Official score")], team_rows,
         f'Ours: {fmt(S["final"]["holdout"]["n_per_variant_tier1"])} battles per variant on fresh seeds, original simulator. '
         f'Others: {S["baselines"]["N"]} battles per variant.'),
        ("policy", [("giratina", "Giratina mode"), ("aggressive", "Aggressive"), ("patient", "Patient"), ("P", "Policy score P")], pol_rows,
         "Passing a policy swaps public Cynthia for her Giratina team, so this is a different score (P), not the official one."),
    ]
    b = ""
    for key, groups, rws, note in modes:
        b += f'<div class="mode" data-mode="{key}"{" hidden" if key != "team" else ""}>'
        for k, t in groups:
            b += f'<div class="grp"><h4>{t}</h4>' + "".join(
                f'<div class="bar{" us" if us else ""}"><span>{E(n)}</span><span class="tr"><i style="transform:scaleX({v.get(k, 0) / 100:.4f})"></i></span>'
                f'<b>{pct(v.get(k, 0))}</b></div>' for n, us, v in rws) + "</div>"
        b += f'<p class="note">{note}</p></div>'
    out["board"] = b

    # funnel
    C = S["combinatorics"]

    def lg(s):
        m = re.match(r"([\d.]+) x 10\^(\d+)", s)
        return math.log10(float(m.group(1))) + int(m.group(2)) if m else math.log10(max(1.0, float(s.replace(",", ""))))
    layers = [(C["full_team_space"]["team_space"]["sci"], "every legal team"), (C["pruned"]["team_space"]["sci"], "after pruning to strong sets"),
              (fmt(C["checked"]["unique_teams_total"]), "teams actually simulated"), ("1", "winner")]
    top = lg(layers[0][0])
    out["funnel"] = "".join(f'<div class="glass layer reveal" style="width:{max(34, 100 * lg(v) / top):.1f}%"><b>{v.replace(" x ", "×")}</b><span>{t}</span></div>'
                            for v, t in layers)

    # exploits
    X_ = S["facts"]["exploits"]
    ra = lambda a: f"−{a[0]} to −{a[1]} pp"  # noqa: E731
    ex = [("🦥", ra(X_["pillar_loss_pp"]), "Slaking has no Truant here", "670 BST for 13 points, and it attacks every turn. Losing a pillar costs this much."),
          ("🧊", f'{X_["fire_punch_first_public_pp"]} pp'.replace("-", "−"), "Move order is part of the team",
           "The AI cannot see HP and ties go to the first slot. Fire Punch first instead of Ice Punch costs this on public."),
          ("🍼", f'+{F1["public"] - X_["public_before_fillers"]:.1f} pp', "1 to 4 point babies decide public", "Aqua Jet, Ice Shard and Blizzard finish her weakened Garchomp."),
          ("🎯", ra(X_["scout_loss_pp"]), "Scout leads backfire", "Leading with a cheap sacrifice loses this much."),
          ("🪤", f'{X_["competitor_claim_pct"]}%', "Those claims used the wrong Cynthia",
           "Passing a policy swaps public Cynthia for Giratina mode, so the numbers are not comparable.")]
    out["exploits"] = "".join(f'<article class="glass ex"><div class="em" aria-hidden="true">{e}</div><b>{n}</b><h3>{t}</h3><p>{p}</p></article>' for e, n, t, p in ex)

    # heatmap
    L = S["per_lead_public"]
    mn, mx = min(L.values()), max(L.values())
    mix = lambda t: "rgb(" + ",".join(str(round(a + (b - a) * t)) for a, b in zip((181, 106, 128), (246, 193, 206))) + ")"  # noqa: E731
    out["heat"] = "".join(
        f'<button class="cell" aria-pressed="false" data-s="{s}" data-n="{E(name(s))}" data-v="{v:.1f}"{" data-min" if v == mn else ""} '
        f'style="background:{mix((v - mn) / ((mx - mn) or 1))}">{v:.1f}%<small>{E(name(s))}</small></button>' for s, v in L.items())

    # luck vs skill
    LS = S["luck_split"]
    parts = [(F1["public"], "wins", "#F6C1CE"), (LS["luck_pp"], "lost to luck", "#D8B46A"), (LS["struct_pp"], "lost to the matchup", "#B56A80")]
    tot = sum(p[0] for p in parts)
    ceil = F1["public"] + LS["luck_pp"]
    out["luck"] = (
        '<div class="luck reveal">' + "".join(f'<i style="width:{100 * v / tot:.2f}%;background:{c}" title="{t}">{f"{v:.1f}" if v >= 5 else ""}</i>' for v, t, c in parts)
        + f'<div class="ceil" style="left:{100 * ceil / tot:.2f}%"><span>luck-free ceiling {ceil:.1f}%</span></div></div>'
        + '<div class="key">' + "".join(f'<span><i style="background:{c}"></i>{t} {v:.1f}</span>' for v, t, c in parts) + "</div>"
        + f'<p class="note">Crits and misses explain most public losses. With no bad luck the official score could reach {LS["ceiling_L"]}%.</p>')

    # timeline
    st = S["sessions"]["by_stage"]
    tl = [("S1", S["sessions"]["S1_reconstructed_battles"])] + [(k, st[k]["sqlite_battles"]) for k in ("S2", "S3", "S4", "S5")] \
        + [("S6", S["sessions"]["actions_by_name_prefix"]["S6"]["battles_run"])]
    tmax = max(v for _, v in tl)
    lab = lambda k: re.sub(r"^S\d\s*", "", st.get(k, {}).get("label", k)).replace("(", "").replace(")", "")  # noqa: E731
    out["tl"] = "".join(
        f'<div class="tlr"><span class="lbl">{k}<small>{E(lab(k))}</small></span><span class="tr"><i style="transform:scaleX({max(0.02, v / tmax):.4f})"></i>'
        f'<b>{f"{v / 1e6:.1f}M" if v >= 1e6 else fmt(v)}</b></span></div>' for k, v in tl)
    return out


FMT = {"pct0": lambda v: f"{round(v)}%", "pct1": lambda v: pct(v), "pct2": lambda v: pct(v, 2)}


def render(S: dict, D: dict) -> str:
    s = TMPL.read_text(encoding="utf-8")

    def fill(m):
        tag, attrs = m.group(1), m.group(2)
        path = re.search(r'data-k="([^"]+)"', attrs).group(1)
        f = re.search(r'data-f="([^"]+)"', attrs)
        v = get(S, path)
        if v is None:
            raise KeyError(f"stats.json has no {path}")
        txt = FMT[f.group(1)](v) if f else fmt(v)
        if 'class="count' in attrs:
            attrs += f' data-to="{v}"'
        return f"<{tag}{attrs}>{E(txt)}</{tag}>"
    s = re.sub(r'<(\w+)(\s[^>]*data-k="[^"]+"[^>]*)>[^<]*</\1>', fill, s)
    for k, v in blocks(S, D).items():
        s = s.replace(f"<!--@{k}-->", v)
    left = re.findall(r"<!--@\w+-->", s)
    if left:
        raise ValueError(f"unfilled placeholders: {left}")
    return s


def main() -> int:
    S = json.loads((SITE / "data" / "stats.json").read_text(encoding="utf-8"))
    D = json.loads((SITE / "data" / "site.json").read_text(encoding="utf-8"))
    (SITE / "index.html").write_text(render(S, D), encoding="utf-8")
    print("[site] rendered site/index.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
