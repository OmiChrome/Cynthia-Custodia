#!/usr/bin/env python3
"""Render assets/mosaic.gif: the "EVERYONE WE TESTED" wall of candidate species.

Tiles: the species in data/candidates.json ("candidates"), platinum sprites (diamond-pearl
fallback), 2-frame idle (platinum/<id>.png and platinum/frame2/<id>.png).

Tile opacity: how often the species appears in the top teams. A team is counted once (by hash)
if it comes from checkpoints/S5_G/candidates.json or from a race board record with rung >= 4 in
checkpoints/S3_C/race_*.json or checkpoints/S4/race_*.json. The count is normalized to an alpha
of 0.35..1.0, and the sprite is blended toward cream by that alpha.

Our team (submission/team.json) gets a gold frame and a pulsing sakura glow behind it.
Art is only taken from vendor/sim/pokemon. Scaling is Image.NEAREST only.

Run: python3 tools/make_mosaic.py
"""
from __future__ import annotations

import csv
import glob
import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CAND = ROOT / "data" / "candidates.json"
TEAM = ROOT / "submission" / "team.json"
S5 = ROOT / "checkpoints" / "S5_G" / "candidates.json"
RACE_GLOBS = [ROOT / "checkpoints" / "S3_C" / "race_*.json", ROOT / "checkpoints" / "S4" / "race_*.json"]
POKE_CSV = ROOT / "vendor" / "sim" / "cynthia_data" / "pokemon.csv"
SPR = ROOT / "vendor" / "sim" / "pokemon" / "main-sprites"
FONT = ROOT / "assets" / "fonts" / "DejaVuSans-Bold.ttf"
OUT_GIF = ROOT / "assets" / "mosaic.gif"

CREAM = (0xF6, 0xEE, 0xE3)
SAKURA = (0xF0, 0x8F, 0xA8)
SAKURA_LT = (0xF6, 0xC1, 0xCE)
INK = (0x1A, 0x14, 0x16)
PLUM = (0x3A, 0x25, 0x40)
GOLD = (0xD8, 0xB4, 0x6A)

COLS = 9
CELL = 96
SIDE = 16
TITLE_H = 92
FOOT_H = 44
RUNG_MIN = 4
ALPHA_LO, ALPHA_HI = 0.35, 1.0
GLOW_LEVELS = (0.45, 0.95)  # the two pulse levels
FRAME_MS = 520


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


def species_ids() -> dict:
    out = {}
    with open(POKE_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["is_default_form"] == "1":
                out[row["identifier"]] = int(row["pokemon_id"])
    return out


def team_key(record: dict) -> str:
    if record.get("hash"):
        return str(record["hash"])
    return hashlib.sha1(json.dumps(record["team"], sort_keys=True).encode()).hexdigest()[:16]


def count_top_teams() -> tuple[dict[str, int], int]:
    """Species -> number of distinct top teams containing it, plus the number of teams counted."""
    teams: dict[str, set[str]] = {}
    if S5.is_file():
        for key, val in json.loads(S5.read_text(encoding="utf-8")).items():
            teams.setdefault(key, {p["species"] for p in val["team"]})
    for pattern in RACE_GLOBS:
        for path in sorted(glob.glob(str(pattern))):
            for rec in json.loads(Path(path).read_text(encoding="utf-8")):
                if int(rec.get("rung", 0)) < RUNG_MIN:
                    continue
                teams.setdefault(team_key(rec), {p["species"] for p in rec["team"]})
    counts: dict[str, int] = {}
    for members in teams.values():
        for sp in members:
            counts[sp] = counts.get(sp, 0) + 1
    return counts, len(teams)


def load_sprite(pid: int, frame2: bool) -> Image.Image:
    rel = f"platinum/frame2/{pid}.png" if frame2 else f"platinum/{pid}.png"
    for game in ("", "../diamond-pearl/"):
        p = (SPR / (game + rel)).resolve()
        if p.is_file():
            return Image.open(p).convert("RGBA")
    raise FileNotFoundError(f"no sprite for id {pid} frame2={frame2}")


def glow_layer(level: float) -> Image.Image:
    """Soft sakura circle (RGBA) built with concentric ellipses, no blur needed."""
    size = CELL
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r_max = size / 2 - 2
    cx = cy = size / 2
    for k in range(int(r_max), 0, -1):
        t = k / r_max                  # 1 at the rim, 0 at the centre
        alpha = int(255 * level * (1 - t) ** 1.3)
        d.ellipse((cx - k, cy - k, cx + k, cy + k), fill=SAKURA_LT + (alpha,))
    return layer


def build_frame(tiles, glow: Image.Image, frame_idx: int, title: str, sub: str, foot: str,
                canvas_w: int, canvas_h: int) -> Image.Image:
    canvas = Image.new("RGBA", (canvas_w, canvas_h), CREAM + (255,))
    d = ImageDraw.Draw(canvas)
    d.rectangle((0, 0, canvas_w, TITLE_H), fill=PLUM)
    d.text((canvas_w // 2, 36), title, font=font(40), fill=CREAM, anchor="mm")
    d.text((canvas_w // 2, 70), sub, font=font(20), fill=GOLD, anchor="mm")
    for i, t in enumerate(tiles):
        col, row = i % COLS, i // COLS
        x0 = SIDE + col * CELL
        y0 = TITLE_H + 16 + row * CELL
        if t["ours"]:
            lvl = GLOW_LEVELS[frame_idx % 2]
            # pulse: scale the glow's alpha to this frame's level (full level = GLOW_LEVELS[1])
            g = glow.copy()
            g.putalpha(glow.getchannel("A").point(lambda v, s=lvl / GLOW_LEVELS[1]: int(v * s)))
            canvas.alpha_composite(g, (x0, y0))
        spr = t["frames"][frame_idx % 2].copy()
        a = spr.getchannel("A").point(lambda v, k=t["alpha"]: int(round(v * k)))
        spr.putalpha(a)
        ox = x0 + (CELL - spr.width) // 2
        oy = y0 + (CELL - spr.height) // 2
        canvas.alpha_composite(spr, (ox, oy))
        if t["ours"]:
            d.rectangle((x0 + 2, y0 + 2, x0 + CELL - 3, y0 + CELL - 3), outline=GOLD, width=3)
    d.text((canvas_w // 2, canvas_h - FOOT_H // 2), foot, font=font(18), fill=PLUM, anchor="mm")
    return canvas.convert("RGB")


def main() -> None:
    cands = json.loads(CAND.read_text(encoding="utf-8"))["candidates"]
    names = [c["species"] for c in cands]
    team = json.loads(TEAM.read_text(encoding="utf-8"))["pokemon"]
    ours = {p["species"] for p in team}
    names += [s for s in (p["species"] for p in team) if s not in names]  # fillers added after pruning (Delibird, Azurill)
    n = len(names)
    counts, n_teams = count_top_teams()
    ids = species_ids()

    cmin = min(counts.get(s, 0) for s in names)
    cmax = max(counts.get(s, 0) for s in names)
    order = sorted(names, key=lambda s: (-counts.get(s, 0), s))

    tiles = []
    for sp in order:
        c = counts.get(sp, 0)
        frac = (c - cmin) / (cmax - cmin) if cmax > cmin else 1.0
        alpha = ALPHA_LO + (ALPHA_HI - ALPHA_LO) * frac
        pid = ids[sp]
        tiles.append({
            "species": sp,
            "count": c,
            "alpha": round(alpha, 4),
            "ours": sp in ours,
            "frames": [load_sprite(pid, frame2=False), load_sprite(pid, frame2=True)],
        })

    rows = math.ceil(n / COLS)
    canvas_w = SIDE * 2 + COLS * CELL
    canvas_h = TITLE_H + 16 + rows * CELL + 16 + FOOT_H
    title = f"EVERYONE WE TESTED: {n} SPECIES"
    sub = "brightness = share of top teams that use it  ·  gold frame + glow = our team"
    foot = f"{n_teams} distinct top teams counted (S5 + race boards rung {RUNG_MIN}+)"
    glow_full = glow_layer(1.0)

    frames = [build_frame(tiles, glow_full, k, title, sub, foot, canvas_w, canvas_h) for k in (0, 1)]
    frames = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
              for f in frames]
    frames[0].save(OUT_GIF, save_all=True, append_images=frames[1:],
                   duration=[FRAME_MS, FRAME_MS], loop=0, optimize=True)

    print(json.dumps({
        "species": n,
        "title": title,
        "teams_counted": n_teams,
        "count_min": cmin,
        "count_max": cmax,
        "ours_in_wall": sorted(s for s in ours if s in names),
        "ours_not_in_wall": sorted(s for s in ours if s not in names),
        "gif_frames": len(frames),
        "canvas": [canvas_w, canvas_h],
        "gif_bytes": OUT_GIF.stat().st_size,
    }, indent=2))


if __name__ == "__main__":
    main()
