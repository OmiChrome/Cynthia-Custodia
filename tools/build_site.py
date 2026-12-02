"""Build the GitHub Pages site data and assets into site/ (idempotent).

  python tools/build_site.py

Renders site/index.html from tools/site/index.tmpl.html (tools/site_render.py) with every number baked in.
Copies assets/stats.json -> site/data/stats.json and writes site/data/site.json (team lists, base stats,
candidate names). Renders small 2-frame idle GIFs from the organizers' platinum sprites (normal + shiny for
our team), a candidate-species sprite wall, and the poster as WebP + JPG. Only files the page uses are
shipped. When vendor/sim sprites are missing (e.g. a sparse CI checkout) the committed outputs are kept.
"""
from __future__ import annotations

import csv
import json
import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import site_render  # noqa: E402
SITE = ROOT / "site"
DATA, OUT = SITE / "data", SITE / "assets"
VENDOR = ROOT / "vendor" / "sim"
VARIANTS = {
    "public": VENDOR / "variants" / "public.json",
    "aggressive": VENDOR / "variants_private" / "aggressive.json",
    "patient": VENDOR / "variants_private" / "patient.json",
    "giratina": VENDOR / "variants" / "policy.json",
}


def sprite_gif(ms, mon, path: Path, shiny: bool = False) -> None:
    normal, sh = ms.get_pairs(mon)
    a, b = sh if shiny else normal
    ms.save_gif([a.convert("RGBA"), b.convert("RGBA")], [520, 520], path, transparent=True)


def wall(ms, mons, path: Path, tile: int = 48, cols: int = 14) -> None:
    rows = -(-len(mons) // cols)
    sheet = Image.new("RGBA", (cols * tile, rows * tile), (0, 0, 0, 0))
    for i, m in enumerate(mons):
        try:
            a, _ = ms.get_pairs(m)[0]
        except FileNotFoundError:
            continue
        a = a.convert("RGBA")
        bbox = a.getbbox() or (0, 0, a.width, a.height)
        a = a.crop(bbox)
        k = min(tile / a.width, tile / a.height, 1.0)
        a = a.resize((max(1, int(a.width * k)), max(1, int(a.height * k))), Image.NEAREST)
        x, y = (i % cols) * tile + (tile - a.width) // 2, (i // cols) * tile + (tile - a.height)
        sheet.alpha_composite(a, (x, y))
    sheet = sheet.quantize(colors=255, method=Image.Quantize.FASTOCTREE)
    sheet.save(path, optimize=True)


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    (OUT / "sp").mkdir(parents=True, exist_ok=True)
    stats = json.loads((ROOT / "assets" / "stats.json").read_text(encoding="utf-8"))
    slim = {**stats, "combinatorics": {k: v for k, v in stats["combinatorics"].items() if k != "species"}}
    (DATA / "stats.json").write_text(json.dumps(slim, separators=(",", ":")), encoding="utf-8")
    if not (VENDOR / "pokemon" / "main-sprites" / "platinum").is_dir():
        print("[site] vendor sprites missing; kept committed assets, refreshed stats.json")
        return site_render.main()
    import make_sprites as ms  # noqa: PLC0415 - needs vendor data

    pk, costs = ms._index()
    with open(VENDOR / "cynthia_data" / "pokemon.csv", newline="") as f:
        rows = {r["identifier"]: r for r in csv.DictReader(f)}

    def mon(sp, moves=()):
        return ms.Mon(sp, list(moves), pk, costs)

    team = stats["facts"]["team"]["members"]
    cyn = {k: [m["species"] for m in json.loads(p.read_text())["team"]] for k, p in VARIANTS.items()}
    cands = [c["species"] for c in json.loads((ROOT / "data" / "candidates.json").read_text())["candidates"]]
    site = {"team": [], "cynthia": cyn, "candidates": cands, "names": {}}
    for m in team:
        r = rows[m["species"]]
        site["team"].append({**m, "types": [t for t in (r["type1"], r["type2"]) if t],
                             "base": {k: int(r[k]) for k in ("hp", "attack", "defense", "sp_atk", "sp_def", "speed")}})
        sprite_gif(ms, mon(m["species"]), OUT / "sp" / f"{m['species']}.gif")
        sprite_gif(ms, mon(m["species"]), OUT / "sp" / f"{m['species']}-shiny.gif", shiny=True)
    for sp in {s for t in cyn.values() for s in t}:
        sprite_gif(ms, mon(sp), OUT / "sp" / f"{sp}.gif")
    for sp in {*cands, *(m["species"] for m in team), *(s for t in cyn.values() for s in t)}:
        site["names"][sp] = rows[sp]["name"]
    wall(ms, [mon(s) for s in cands], OUT / "wall.png")
    (DATA / "site.json").write_text(json.dumps(site, separators=(",", ":")), encoding="utf-8")

    poster = Image.open(ROOT / "assets" / "inspo" / "poster.jpg").convert("RGB")
    poster.thumbnail((720, 1080), Image.LANCZOS)
    poster.save(OUT / "poster.webp", quality=78, method=6)
    poster.save(OUT / "poster.jpg", quality=80, optimize=True, progressive=True)
    shutil.copyfile(ROOT / "assets" / "replay.gif", OUT / "replay.gif")
    site_render.main()
    size = sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file())
    print(f"[site] built {sum(1 for _ in (OUT / 'sp').iterdir())} sprites, site total {size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
