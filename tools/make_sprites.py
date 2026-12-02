#!/usr/bin/env python3
"""Rebuild the animated sprite GIFs and manga-panel GIFs (poster theme).

Usage:  python tools/make_sprites.py

Read-only inputs:
  vendor/sim/pokemon/            organizers' sprite package (the only sprite source)
  vendor/sim/cynthia_data/       pokemon.csv (identifier -> species_id), costs.csv
  vendor/sim/variants*/          Cynthia team files
  submission/team.json           our team (slot 0 is the lead)
  assets/stats.json              optional win-rate override (constants used if absent)

Outputs:
  assets/sprites/anim/<species>.gif   idle loops for our six mons
  assets/panels/team.gif             card strip of our team
  assets/panels/cynthia_teams.gif    one panel per Cynthia variant
  assets/panels/divider_<k>.gif      section dividers, k = 1..8
  assets/panels/footer.gif           walking footer
  assets/fonts/DejaVuSans-Bold.ttf   copied from the system (DejaVu licence allows it)

Rules followed: nearest-neighbour scaling only (Image.NEAREST); every GIF loops
forever (loop=0); no web downloads; no drawn or generated Pokemon or people.
Petals, the pokeball icon, the pagoda and the tree are plain polygons and ellipses.
"""
from __future__ import annotations

import csv
import json
import math
import random
import shutil
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageSequence

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor" / "sim"
POKE = VENDOR / "pokemon"
MAIN = POKE / "main-sprites"
OVERWORLD = POKE / "overworld"
OUT_ANIM = ROOT / "assets" / "sprites" / "anim"
OUT_PANELS = ROOT / "assets" / "panels"
FONT_DIR = ROOT / "assets" / "fonts"
FONT_NAME = "DejaVuSans-Bold.ttf"
FONT_SYSTEM_DIRS = [Path("/usr/share/fonts/truetype/dejavu")]
FONT_LICENCE = Path("/usr/share/doc/fonts-dejavu-core/copyright")

CREAM = (0xF6, 0xEE, 0xE3)
PAPER = (0xFF, 0xFA, 0xF4)
PINK = (0xF0, 0x8F, 0xA8)
PINK_L = (0xF6, 0xC1, 0xCE)
INK = (0x1A, 0x14, 0x16)
PLUM = (0x3A, 0x25, 0x40)
GOLD = (0xD8, 0xB4, 0x6A)
RED = (0xD9, 0x44, 0x3F)
WHITE = (0xFF, 0xFF, 0xFF)

GEN4_SOURCES = ("platinum", "diamond-pearl", "heartgold-soulsilver")
TICK_MS = 100            # every composite GIF advances 100 ms per frame
STEP_TICKS = 4           # sprite frame / frame2 toggles every 400 ms
CYCLE_TICKS = 2 * STEP_TICKS   # one cycle = frame, frame2 (800 ms)
SHINY_EVERY = 3          # every 3rd cycle shows the shiny pair
IDLE_SCALE = 3           # idle sprites are 3x nearest
TEAM_LOOP = 96           # 9.6 s; cycles 2, 5, 8, 11 show shiny
PANEL_LOOP = 48          # 4.8 s
DIVIDER_LOOP = 48
FOOTER_LOOP = 192        # slow walk: 19.2 s per lap
TEAM_SIZE = 6
DIVIDER_COUNT = 8
MIN_WIDTH = 400          # idle GIFs are padded to this canvas width

# Official win rates (percent). Used unless assets/stats.json overrides them.
DEFAULT_RATES = {"public": 89.9, "aggressive": 99.98, "patient": 99.7, "policy": 37.1}
VARIANTS = [
    ("PUBLIC", VENDOR / "variants" / "public.json", "public"),
    ("AGGRESSIVE (hidden)", VENDOR / "variants_private" / "aggressive.json", "aggressive"),
    ("PATIENT (hidden)", VENDOR / "variants_private" / "patient.json", "patient"),
    ("GIRATINA MODE", VENDOR / "variants" / "policy.json", "policy"),
]


# --------------------------------------------------------------------------
# Fonts
# --------------------------------------------------------------------------
_FONTS: dict[int, ImageFont.FreeTypeFont] = {}
_FONT_FILE: Path | None = None


def _font_path() -> Path:
    """Return assets/fonts/DejaVuSans-Bold.ttf, copying it from the system once."""
    global _FONT_FILE
    if _FONT_FILE is not None:
        return _FONT_FILE
    dst = FONT_DIR / FONT_NAME
    if not dst.is_file():
        FONT_DIR.mkdir(parents=True, exist_ok=True)
        for src_dir in FONT_SYSTEM_DIRS:
            src = src_dir / FONT_NAME
            if src.is_file():
                shutil.copy2(src, dst)
                break
        else:
            raise FileNotFoundError(f"{FONT_NAME} not found in {FONT_SYSTEM_DIRS}")
    if FONT_LICENCE.is_file() and not (FONT_DIR / "LICENSE-DejaVu.txt").is_file():
        shutil.copy2(FONT_LICENCE, FONT_DIR / "LICENSE-DejaVu.txt")
    _FONT_FILE = dst
    return dst


def font(size: int) -> ImageFont.FreeTypeFont:
    if size not in _FONTS:
        _FONTS[size] = ImageFont.truetype(str(_font_path()), size)
    return _FONTS[size]


def fit_font(draw: ImageDraw.ImageDraw, text: str, max_w: int, size: int,
             min_size: int = 12) -> ImageFont.FreeTypeFont:
    """Largest font (step 2 px, not below min_size) whose text fits in max_w."""
    while size > min_size and draw.textlength(text, font=font(size)) > max_w:
        size -= 2
    return font(size)


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
class Mon:
    """One Pokemon from a team: identifier, national id, form, cost, moves."""

    def __init__(self, identifier: str, moves: list[str], pk: dict, costs: dict):
        row = pk[identifier]
        self.species = identifier
        self.nid = int(row["species_id"])
        self.form = identifier.split("-", 1)[1] if row["is_default_form"] == "0" and "-" in identifier else ""
        self.cost = int(costs[identifier])
        self.moves = list(moves)


def _index() -> tuple[dict, dict]:
    with open(VENDOR / "cynthia_data" / "pokemon.csv", newline="") as f:
        pk = {r["identifier"]: r for r in csv.DictReader(f)}
    with open(VENDOR / "cynthia_data" / "costs.csv", newline="") as f:
        costs = {r["identifier"]: r["cost"] for r in csv.DictReader(f)}
    return pk, costs


def load_team() -> tuple[str, list[Mon]]:
    data = json.loads((ROOT / "submission" / "team.json").read_text())
    pk, costs = _index()
    team = [Mon(e["species"], e["moves"], pk, costs) for e in data["pokemon"]]
    return data.get("team_name", "Our team"), team


def load_variants() -> list[tuple[str, list[Mon], str]]:
    pk, costs = _index()
    rates = _load_rates()
    out = []
    for title, path, key in VARIANTS:
        team = json.loads(path.read_text())["team"]
        mons = [Mon(e["species"], e["moves"], pk, costs) for e in team]
        out.append((title, mons, _fmt_rate(rates[key])))
    return out


def _load_rates() -> dict[str, float]:
    rates = dict(DEFAULT_RATES)
    p = ROOT / "assets" / "stats.json"
    if not p.is_file():
        return rates
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError):
        return rates
    src = data.get("win_rates", data) if isinstance(data, dict) else {}
    for key in rates:
        v = src.get(key) if isinstance(src, dict) else None
        if isinstance(v, dict):
            v = v.get("win_rate")
        if isinstance(v, (int, float)):
            rates[key] = float(v) * 100 if v <= 1 else float(v)
    return rates


def _fmt_rate(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".") + "%"


# --------------------------------------------------------------------------
# Sprite loading and scaling (all nearest-neighbour)
# --------------------------------------------------------------------------
def load_rgba(path: Path) -> Image.Image:
    with Image.open(path) as im:
        return im.convert("RGBA")


def up(img: Image.Image, k: int) -> Image.Image:
    if k == 1:
        return img
    return img.resize((img.width * k, img.height * k), Image.NEAREST)


def down2(img: Image.Image) -> Image.Image:
    return img.resize((img.width // 2, img.height // 2), Image.NEAREST)


def scale_for(size: tuple[int, int], target: int) -> int:
    return max(1, round(target / max(size)))


def _form_file(folder: Path, mon: Mon) -> Path | None:
    name = f"{mon.nid}-{mon.form}.png" if mon.form else f"{mon.nid}.png"
    p = folder / name
    return p if p.is_file() else None


def _pair(folder: Path, mon: Mon) -> tuple[Image.Image, Image.Image] | None:
    a = _form_file(folder, mon)
    b = _form_file(folder / "frame2", mon)
    if a and b:
        return load_rgba(a), load_rgba(b)
    return None


def get_pairs(mon: Mon) -> tuple[tuple, tuple]:
    """(normal pair, shiny pair) from platinum, then diamond-pearl, then HGSS.

    The shiny pair falls back to the normal pair when no shiny frames exist.
    """
    normal = None
    for gen in GEN4_SOURCES:
        normal = _pair(MAIN / gen, mon)
        if normal:
            break
    if normal is None:
        raise FileNotFoundError(f"no gen-4 frame pair for {mon.species}")
    shiny = None
    for gen in GEN4_SOURCES:
        shiny = _pair(MAIN / gen / "shiny", mon)
        if shiny:
            break
    return normal, shiny or normal


# --------------------------------------------------------------------------
# GIF writing: one shared palette per GIF, index 255 reserved for transparency
# --------------------------------------------------------------------------
def _flatten(img: Image.Image) -> Image.Image:
    if img.mode != "RGBA":
        return img.convert("RGB")
    base = Image.new("RGBA", img.size, CREAM + (255,))
    base.alpha_composite(img)
    return base.convert("RGB")


def _palette(samples: list[Image.Image]) -> tuple[Image.Image, list[int]]:
    w = max(s.width for s in samples)
    h = sum(s.height for s in samples)
    sheet = Image.new("RGB", (w, h), CREAM)
    y = 0
    for s in samples:
        sheet.paste(s, (0, y))
        y += s.height
    q = sheet.quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    raw = q.getpalette()[: 255 * 3]
    raw = raw + [0] * (255 * 3 - len(raw))
    pal = Image.new("P", (1, 1))
    pal.putpalette(raw)
    return pal, raw + [0, 0, 0]


def save_gif(frames: list[Image.Image], durations: list[int], path: Path,
             transparent: bool = False) -> None:
    """Write a looping GIF. RGBA frames keep their transparency when transparent=True."""
    step = max(1, len(frames) // 12)
    pal, full = _palette([_flatten(f) for f in frames[::step]])
    out = []
    for f in frames:
        p = _flatten(f).quantize(palette=pal, dither=Image.Dither.NONE)
        p.putpalette(full)
        if transparent:
            mask = f.getchannel("A").point(lambda a: 255 if a < 128 else 0)
            p.paste(255, mask=mask)
            p.info["transparency"] = 255
        out.append(p)
    # Index 255 is never a real colour (the palette has 255 entries), so for opaque
    # GIFs it can mark "unchanged since the previous frame". With disposal=1 the
    # viewer keeps the old pixels there, which cuts the file size by about 9x.
    # Transparent sprite GIFs keep disposal=2 so the background stays clear.
    path.parent.mkdir(parents=True, exist_ok=True)
    out[0].save(path, save_all=True, append_images=out[1:], duration=durations,
                loop=0, disposal=2 if transparent else 1, transparency=255)


# --------------------------------------------------------------------------
# Shared drawing helpers
# --------------------------------------------------------------------------
def pose(tick: int) -> tuple[bool, int]:
    """(is_shiny, step) for a tick. Cycle c is shiny when c % 3 == 2."""
    cycle = tick // CYCLE_TICKS
    step = (tick % CYCLE_TICKS) // STEP_TICKS
    return cycle % SHINY_EVERY == SHINY_EVERY - 1, step


def petal_poly(cx: float, cy: float, a: float, ang: float) -> list[tuple[float, float]]:
    b = a * 0.55
    ca, sa = math.cos(ang), math.sin(ang)
    pts = []
    for i in range(12):
        th = 2 * math.pi * i / 12
        x, y = a * math.cos(th), b * math.sin(th)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return pts


class Petals:
    """Sakura petals falling and swaying. Every motion completes an integer
    number of cycles per loop, so the GIF loops seamlessly."""

    def __init__(self, count: int, width: int, height: int, seed: int,
                 size: tuple[float, float], loop_ticks: int):
        rnd = random.Random(seed)
        self.h = height
        self.loop = loop_ticks
        self.items = []
        for _ in range(count):
            self.items.append({
                "x": rnd.uniform(0, width),
                "y": rnd.uniform(0, height),
                "size": rnd.uniform(*size),
                "spin": rnd.choice((1, 2)),
                "sway": rnd.choice((1, 2)),
                "amp": rnd.uniform(6, 16),
                "phase": rnd.uniform(0, 2 * math.pi),
                "ang": rnd.uniform(0, 2 * math.pi),
                "color": rnd.choice((PINK, PINK_L)),
            })

    def draw(self, d: ImageDraw.ImageDraw, tick: int) -> None:
        frac = (tick % self.loop) / self.loop
        span = self.h + 40
        for p in self.items:
            y = (p["y"] + span * frac) % span - 20
            x = p["x"] + p["amp"] * math.sin(2 * math.pi * p["sway"] * frac + p["phase"])
            ang = p["ang"] + 2 * math.pi * p["spin"] * frac
            d.polygon(petal_poly(x, y, p["size"], ang), fill=p["color"])


def pokeball(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int) -> None:
    box = [cx - r, cy - r, cx + r, cy + r]
    d.pieslice(box, 180, 360, fill=RED)
    d.pieslice(box, 0, 180, fill=WHITE)
    d.ellipse(box, outline=INK, width=2)
    d.line([cx - r, cy, cx + r, cy], fill=INK, width=2)
    d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=WHITE, outline=INK, width=2)


def _frame_at(timeline: list[tuple[Image.Image, int]], t_ms: int) -> Image.Image:
    total = sum(d for _, d in timeline)
    t = t_ms % total
    for img, dur in timeline:
        if t < dur:
            return img
        t -= dur
    return timeline[-1][0]


# --------------------------------------------------------------------------
# Renderers
# --------------------------------------------------------------------------
def render_idle(mon: Mon, path: Path) -> None:
    """Six frames of 400 ms: cycles 0-1 normal, cycle 2 shiny. Transparent, padded to 400 px."""
    normal, shiny = get_pairs(mon)
    k = IDLE_SCALE
    n1, n2 = up(normal[0], k), up(normal[1], k)
    s1, s2 = up(shiny[0], k), up(shiny[1], k)
    seq = [n1, n2, n1, n2, s1, s2]
    width = max(MIN_WIDTH, n1.width)
    frames = []
    for spr in seq:
        canvas = Image.new("RGBA", (width, spr.height), (0, 0, 0, 0))
        canvas.paste(spr, ((width - spr.width) // 2, 0), spr)
        frames.append(canvas)
    save_gif(frames, [400] * len(frames), path, transparent=True)


def _draw_team_base(team_name: str, team: list[Mon], W: int, header: int,
                    card_w: int, card_h: int, gap: int, margin: int, H: int) -> tuple[Image.Image, list[tuple[int, int]]]:
    base = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(base)
    d.text((margin, 14), "OUR TEAM", font=font(78), fill=PLUM)
    total = sum(m.cost for m in team)
    sub = f"{team_name}  |  cost {total}/40"
    d.text((margin, 96), sub, font=fit_font(d, sub, W - 2 * margin, 34), fill=INK)
    d.rectangle([margin, header - 8, W - margin, header - 5], fill=INK)

    slots = []
    for i, m in enumerate(team):
        col, row = i % 3, i // 3
        x = margin + col * (card_w + gap)
        y = header + margin + row * (card_h + gap)
        slots.append((x, y))
        d.rectangle([x, y, x + card_w - 1, y + card_h - 1], fill=PAPER, outline=INK, width=3)
        sprite_top = y + 14
        name_y = sprite_top + 240 + 8
        name = m.species.upper().replace("-", " ")
        d.text((x + card_w // 2, name_y + 24), name,
               font=fit_font(d, name, card_w - 30, 46), fill=PLUM, anchor="mm")
        sep = name_y + 52
        d.line([x + 16, sep, x + card_w - 16, sep], fill=INK, width=2)
        for j, mv in enumerate(m.moves):
            label = f"{j + 1}. {mv.upper().replace('-', ' ')}"
            d.text((x + 18, sep + 12 + j * 38), label,
                   font=fit_font(d, label, card_w - 36, 28), fill=INK)
    return base, slots


def _badge(cost: int) -> Image.Image:
    """Pink cost circle as an RGBA tile (60 px), for pasting over the card."""
    tile = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    d.ellipse([2, 2, 61, 61], fill=PINK + (255,), outline=INK + (255,), width=3)
    d.text((32, 33), str(cost), font=font(36), fill=INK + (255,), anchor="mm")
    return tile


def render_team(team_name: str, team: list[Mon], path: Path) -> int:
    """Animated 2x3 card strip. Returns the number of cards drawn."""
    if len(team) != TEAM_SIZE:
        raise ValueError(f"team needs {TEAM_SIZE} entries, got {len(team)}")
    W, header, margin, gap = 1000, 150, 24, 20
    card_w, card_h = 304, 490
    H = header + margin + 2 * card_h + gap + margin
    base, slots = _draw_team_base(team_name, team, W, header, card_w, card_h, gap, margin, H)

    sprites = []
    for m in team:
        normal, shiny = get_pairs(m)
        sprites.append({
            False: (up(normal[0], IDLE_SCALE), up(normal[1], IDLE_SCALE)),
            True: (up(shiny[0], IDLE_SCALE), up(shiny[1], IDLE_SCALE)),
        })
    badges = [_badge(m.cost) for m in team]
    petals = Petals(10, W, H, seed=11, size=(5, 8), loop_ticks=TEAM_LOOP)

    frames = []
    for t in range(TEAM_LOOP):
        im = base.copy()
        is_shiny, step = pose(t)
        for (x, y), pair_by_shiny, badge in zip(slots, sprites, badges):
            spr = pair_by_shiny[is_shiny][step]
            im.paste(spr, (x + (card_w - spr.width) // 2, y + 14), spr)
            im.paste(badge, (x + 10, y + 10), badge)  # drawn last so sprites never hide it
        petals.draw(ImageDraw.Draw(im), t)
        frames.append(im)
    save_gif(frames, [TICK_MS] * TEAM_LOOP, path)
    return len(slots)


def _knock_out_white(frame: Image.Image) -> Image.Image:
    """Make the white background of an animated-GIF frame transparent.

    The Crystal/Emerald animations are opaque: their background is pure white. A
    flood fill from each corner that starts on near-white marks only the background
    that touches the frame edge, so white inside the sprite itself is kept.
    """
    rgba = frame.convert("RGBA")
    alpha = rgba.getchannel("A")
    work = rgba.convert("RGB")
    sentinel = (255, 0, 255)
    corners = [(0, 0), (work.width - 1, 0), (0, work.height - 1), (work.width - 1, work.height - 1)]
    for xy in corners:
        if min(work.getpixel(xy)) >= 225:
            ImageDraw.floodfill(work, xy, sentinel, thresh=40)
    r, g, b = work.split()
    is_bg = ImageChops.multiply(
        ImageChops.multiply(r.point(lambda v: 255 if v == 255 else 0),
                            g.point(lambda v: 255 if v == 0 else 0)),
        b.point(lambda v: 255 if v == 255 else 0))
    keep = ImageChops.darker(alpha, ImageChops.invert(is_bg))
    rgba.putalpha(keep)
    return rgba


def _timeline(mon: Mon) -> list[tuple[Image.Image, int]]:
    """Animated GIF frames (crystal, then emerald) when the species has one,
    otherwise the platinum pair. Returns (image, duration_ms) pairs at a size
    chosen to land near 104 px."""
    if not mon.form:
        for gen in ("crystal", "emerald"):
            p = MAIN / gen / "animated" / f"{mon.nid}.gif"
            if p.is_file():
                frames = []
                with Image.open(p) as im:
                    for fr in ImageSequence.Iterator(im):
                        dur = int(fr.info.get("duration") or 100)
                        frames.append((_knock_out_white(fr), max(20, dur)))
                k = scale_for(frames[0][0].size, 104)
                return [(up(f, k), d) for f, d in frames]
    normal, _ = get_pairs(mon)
    k = scale_for(normal[0].size, 104)
    return [(up(normal[0], k), 400), (up(normal[1], k), 400)]


def render_cynthia(panels: list[tuple[str, list[Mon], str]], path: Path) -> None:
    W, header, margin, gut = 1000, 132, 24, 20
    PW, PH = 466, 444
    H = header + 2 * PH + gut + margin
    base = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(base)
    d.text((margin, 8), "CYNTHIA'S TEAMS", font=font(78), fill=PLUM)
    sub = "our win rate against each variant, default policy"
    d.text((margin, 90), sub, font=fit_font(d, sub, W - 2 * margin, 30), fill=INK)
    d.rectangle([margin, header - 6, W - margin, header - 3], fill=INK)

    cell_w, cell_h = 147, 150
    cells = []  # per panel: list of (x, y_bottom, timeline, label)
    for idx, (title, mons, rate) in enumerate(panels):
        col, row = idx % 2, idx // 2
        px = margin + col * (PW + gut)
        py = header + row * (PH + gut)
        d.rectangle([px, py, px + PW - 1, py + PH - 1], fill=PAPER, outline=INK, width=3)
        d.rectangle([px + 3, py + 3, px + PW - 4, py + 61], fill=PINK)
        d.text((px + PW // 2, py + 32), title, font=fit_font(d, title, PW - 40, 40), fill=INK, anchor="mm")
        d.rectangle([px + 3, py + PH - 62, px + PW - 4, py + PH - 4], fill=GOLD)
        win = f"OUR WIN RATE  {rate}"
        d.text((px + PW // 2, py + PH - 33), win, font=fit_font(d, win, PW - 40, 40), fill=INK, anchor="mm")
        grid_x, grid_y = px + 12, py + 71
        entries = []
        for n, mon in enumerate(mons[:6]):
            cc, rr = n % 3, n // 3
            cx0 = grid_x + cc * cell_w
            cy0 = grid_y + rr * cell_h
            label = mon.species.split("-")[0].upper()
            d.text((cx0 + cell_w // 2, cy0 + cell_h - 12), label,
                   font=fit_font(d, label, cell_w - 8, 20, min_size=12), fill=PLUM, anchor="mm")
            entries.append((cx0, cy0 + cell_h - 26, cell_w, _timeline(mon)))
        cells.append(entries)

    frames = []
    for t in range(PANEL_LOOP):
        im = base.copy()
        t_ms = t * TICK_MS
        for entries in cells:
            for cx0, bottom, cw, tl in entries:
                spr = _frame_at(tl, t_ms)
                im.paste(spr, (cx0 + (cw - spr.width) // 2, bottom - spr.height), spr)
        frames.append(im)
    save_gif(frames, [TICK_MS] * PANEL_LOOP, path)


def render_divider(k: int, mon: Mon, path: Path) -> None:
    W, H = 900, 48
    base = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(base)
    d.rectangle([0, 23, W, 25], fill=INK)
    pokeball(d, 36, 24, 14)
    pokeball(d, W - 36, 24, 14)
    _, shiny = get_pairs(mon)
    spr = [down2(shiny[0]), down2(shiny[1])]
    petals = Petals(6, W, H, seed=1000 + k, size=(3.0, 4.5), loop_ticks=DIVIDER_LOOP)
    frames = []
    for t in range(DIVIDER_LOOP):
        im = base.copy()
        petals.draw(ImageDraw.Draw(im), t)
        s = spr[(t // STEP_TICKS) % 2]
        im.paste(s, (W // 2 - s.width // 2, (H - s.height) // 2), s)
        frames.append(im)
    save_gif(frames, [TICK_MS] * DIVIDER_LOOP, path)


def _draw_tree(d: ImageDraw.ImageDraw, cx: int, ground: int) -> None:
    d.rectangle([cx - 4, ground - 30, cx + 4, ground - 1], fill=INK)
    for x, y, r in [(cx, ground - 40, 22), (cx - 22, ground - 30, 16), (cx + 22, ground - 30, 16), (cx, ground - 52, 16)]:
        d.ellipse([x - r, y - r, x + r, y + r], fill=PINK, outline=INK, width=2)


def _draw_pagoda(d: ImageDraw.ImageDraw, xc: int, ground: int) -> None:
    y = ground
    for w, body in ((84, 10), (64, 10), (44, 10)):
        top = y - body
        d.rectangle([xc - w // 2 + 10, top, xc + w // 2 - 10, y - 1], fill=PINK_L, outline=INK, width=2)
        roof = 7
        d.polygon([(xc - w // 2 - 8, top), (xc + w // 2 + 8, top),
                   (xc + w // 2 - 6, top - roof), (xc - w // 2 + 6, top - roof)], fill=INK)
        y = top - roof - 1
    d.rectangle([xc - 1, y - 12, xc + 1, y], fill=INK)
    d.ellipse([xc - 4, y - 16, xc + 4, y - 8], fill=GOLD, outline=INK)


def render_footer(walkers: list[Mon], path: Path) -> None:
    W, H, ground = 900, 80, 70
    base = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(base)
    _draw_tree(d, 66, ground)
    _draw_pagoda(d, 800, ground)
    d.rectangle([0, ground, W, ground + 2], fill=INK)

    walk = []
    for m in walkers:
        pair = _pair(OVERWORLD / "right", m)
        if pair:
            k = max(1, 64 // max(pair[0].size))
            walk.append((up(pair[0], k), up(pair[1], k)))
    if not walk:
        raise RuntimeError("no overworld walking sprites found")
    span = W + 64
    frames = []
    for t in range(FOOTER_LOOP):
        im = base.copy()
        for i, (a, b) in enumerate(walk):
            off = i * span / len(walk)
            x = round((off + t * span / FOOTER_LOOP) % span) - 64
            spr = a if (t // 2) % 2 == 0 else b
            im.paste(spr, (x, ground - spr.height), spr)
        frames.append(im)
    save_gif(frames, [TICK_MS] * FOOTER_LOOP, path)


# --------------------------------------------------------------------------
# Entry points
# --------------------------------------------------------------------------
def expected_outputs() -> list[Path]:
    _, team = load_team()
    outs = [OUT_ANIM / f"{m.species}.gif" for m in team]
    outs += [OUT_PANELS / "team.gif", OUT_PANELS / "cynthia_teams.gif"]
    outs += [OUT_PANELS / f"divider_{k}.gif" for k in range(1, DIVIDER_COUNT + 1)]
    outs.append(OUT_PANELS / "footer.gif")
    return outs


def divider_pool(team: list[Mon]) -> list[Mon]:
    """Our six mons, then the public Cynthia team's extra species."""
    pk, costs = _index()
    pool = list(team)
    names = {m.species for m in team}
    for e in json.loads(VARIANTS[0][1].read_text())["team"]:
        if e["species"] not in names:
            pool.append(Mon(e["species"], e["moves"], pk, costs))
            names.add(e["species"])
    return pool[:DIVIDER_COUNT]


def main() -> None:
    _font_path()
    team_name, team = load_team()
    OUT_ANIM.mkdir(parents=True, exist_ok=True)
    OUT_PANELS.mkdir(parents=True, exist_ok=True)

    for m in team:
        render_idle(m, OUT_ANIM / f"{m.species}.gif")
    render_team(team_name, team, OUT_PANELS / "team.gif")
    render_cynthia([(t, mons, r) for t, mons, r in load_variants()], OUT_PANELS / "cynthia_teams.gif")
    for k, m in enumerate(divider_pool(team), start=1):
        render_divider(k, m, OUT_PANELS / f"divider_{k}.gif")
    render_footer(team, OUT_PANELS / "footer.gif")

    for p in expected_outputs():
        print(f"{p.relative_to(ROOT)}  {p.stat().st_size / 1024:.0f} KiB")


if __name__ == "__main__":
    main()
