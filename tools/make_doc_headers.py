#!/usr/bin/env python3
"""Make the poster-theme header PNGs for the docs and put one at the top of each doc.

Usage:  python tools/make_doc_headers.py

Targets (in this order; the order picks the sprite):
  docs/reports/*.md (sorted), docs/COMMITS.md, docs/POLICY.md (if present), docs/README.md

For each target:
  * writes assets/docs/<stem>.png (900x150): cream panel, 3 px ink frame, a pink sun,
    a few sakura petals, the title (bold DejaVu, from the file's first "# " heading),
    the subtitle, and ONE sprite from vendor/sim/pokemon/main-sprites/platinum/<id>.png
    (transparent border trimmed, then 2x Image.NEAREST; scaled down with NEAREST only if
    it would not fit the frame);
  * makes line 1 of the .md the link ![header](<relative path to the png>) followed by a
    blank line. Idempotent: a correct header line is left alone, a stale one is fixed.

Inputs:  assets/fonts/DejaVuSans-Bold.ttf (copied by tools/make_sprites.py),
         vendor/sim/pokemon/main-sprites/platinum/ (read-only).
Rules:   nearest-neighbour sprite scaling only; no drawn Pokemon or people; no network.
"""
from __future__ import annotations

import math
import os
import random
import re
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
REPORTS = DOCS / "reports"
OUT = ROOT / "assets" / "docs"
FONT = ROOT / "assets" / "fonts" / "DejaVuSans-Bold.ttf"
SPRITE_DIR = ROOT / "vendor" / "sim" / "pokemon" / "main-sprites" / "platinum"

# Our team and Cynthia's public team (Slaking, Garchomp, Gliscor, Marill, Delibird, Azurill,
# Spiritomb, Roserade, Gastrodon, Lucario, Milotic). Cycled by target index.
SPRITE_IDS = [289, 445, 472, 183, 225, 298, 442, 407, 423, 448, 350]

W, H = 900, 150
FRAME = 3
SS = 3                      # supersampling factor for shapes (text is drawn at 1x)
SUBTITLE = "Cynthia Custodia · docs"
TITLE_X = 36
SUN = (800, 75, 96)         # centre x, centre y, radius
PINK = (0xF0, 0x8F, 0xA8)
PETAL = (0xF6, 0xC1, 0xCE)
CREAM = (0xF6, 0xEE, 0xE3)
INK = (0x1A, 0x14, 0x16)
PLUM = (0x3A, 0x25, 0x40)

TITLE_RE = re.compile(r"^# (.+?)\s*$", re.M)
HEADER_PREFIX = "![header]("

_fonts: dict[int, ImageFont.FreeTypeFont] = {}


def targets() -> list[Path]:
    """The markdown files that get a header, in the order that picks the sprites."""
    out = sorted(REPORTS.glob("*.md"))
    out += [p for p in (DOCS / "COMMITS.md", DOCS / "POLICY.md") if p.is_file()]
    out.append(DOCS / "README.md")
    return out


def expected_pairs() -> list[tuple[Path, Path]]:
    """(markdown file, header png) for every target."""
    return [(md, OUT / f"{md.stem}.png") for md in targets()]


def sprite_for(index: int) -> int:
    return SPRITE_IDS[index % len(SPRITE_IDS)]


def font(size: int) -> ImageFont.FreeTypeFont:
    if size not in _fonts:
        _fonts[size] = ImageFont.truetype(str(FONT), size)
    return _fonts[size]


def title_of(md: Path) -> str:
    """First '# ' heading, with emoji and markdown emphasis removed (DejaVu has no emoji)."""
    m = TITLE_RE.search(md.read_text(encoding="utf-8"))
    raw = m.group(1) if m else md.stem
    kept = "".join(ch for ch in raw if ord(ch) < 0x1F000 and ch not in "️‍*`")
    return kept.strip() or md.stem


def wrap(text: str, size: int, max_w: int) -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in text.split(" "):
        cand = word if not cur else f"{cur} {word}"
        if not cur or font(size).getlength(cand) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def layout_title(text: str, max_w: int, max_h: int) -> tuple[list[str], int]:
    """Largest size whose wrap is one or two lines and fits max_h (with the subtitle)."""
    for size in range(40, 15, -2):
        lines = wrap(text, size, max_w)
        if len(lines) > 2:
            continue
        height = len(lines) * round(size * 1.15) + 8 + 16
        if height <= max_h:
            return lines, size
    lines = wrap(text, 16, max_w)[:2]
    return lines, 16


def sprite_image(sid: int) -> Image.Image:
    with Image.open(SPRITE_DIR / f"{sid}.png") as im:
        im = im.convert("RGBA")
        box = im.getchannel("A").getbbox()
        if box:
            im = im.crop(box)
    im = im.resize((im.width * 2, im.height * 2), Image.NEAREST)
    max_h = H - 2 * FRAME - 20
    if im.height > max_h:
        scale = max_h / im.height
        im = im.resize((max(1, round(im.width * scale)), max_h), Image.NEAREST)
    return im


def petal_polygon(x: float, y: float, a: float, ang_deg: float, n: int = 28) -> list[tuple[float, float]]:
    th = math.radians(ang_deg)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        px, py = 0.6 * a * math.cos(t), a * math.sin(t)
        pts.append((x + px * math.cos(th) - py * math.sin(th), y + px * math.sin(th) + py * math.cos(th)))
    return pts


def render(md: Path, sid: int, png: Path) -> None:
    """Draw the header for one markdown file."""
    rng = random.Random(zlib.crc32(md.stem.encode("utf-8")))
    big = Image.new("RGB", (W * SS, H * SS), CREAM)
    d = ImageDraw.Draw(big)
    cx, cy, r = SUN
    d.ellipse([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS], fill=PINK)
    for _ in range(5):  # sakura petals, kept off the sun
        x, y = rng.uniform(24, 680), rng.uniform(12, H - 12)
        a, ang = rng.uniform(5.0, 8.0), rng.uniform(0, 180)
        d.polygon([(px * SS, py * SS) for px, py in petal_polygon(x, y, a, ang)], fill=PETAL)
    img = big.resize((W, H), Image.LANCZOS)

    sprite = sprite_image(sid)
    sx = cx - sprite.width // 2
    sy = (H - sprite.height) // 2
    img.paste(sprite, (sx, sy), sprite)

    max_w = sx - 16 - TITLE_X
    lines, size = layout_title(title_of(md), max_w, H - 2 * FRAME - 16)
    lh = round(size * 1.15)
    block = len(lines) * lh + 8 + 16
    y = (H - block) // 2
    d = ImageDraw.Draw(img)
    for ln in lines:
        d.text((TITLE_X, y), ln, font=font(size), fill=INK)
        y += lh
    y += 8
    d.text((TITLE_X, y), SUBTITLE, font=font(15), fill=PLUM)
    d.rectangle([0, 0, W - 1, H - 1], outline=INK, width=FRAME)

    OUT.mkdir(parents=True, exist_ok=True)
    img.save(png, format="PNG", optimize=True)


def insert_header(md: Path, png: Path) -> str:
    """Make line 1 the header link. Returns 'added', 'fixed' or 'ok'."""
    rel = os.path.relpath(png, md.parent).replace(os.sep, "/")
    line = f"{HEADER_PREFIX}{rel})"
    text = md.read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines[0].startswith(HEADER_PREFIX):
        if lines[0] == line:
            return "ok"
        lines[0] = line
        md.write_text("\n".join(lines), encoding="utf-8")
        return "fixed"
    md.write_text(line + "\n\n" + text, encoding="utf-8")
    return "added"


def main() -> None:
    if not FONT.is_file():
        raise FileNotFoundError(f"{FONT} missing; run python tools/make_sprites.py first")
    counts = {"added": 0, "fixed": 0, "ok": 0}
    for index, (md, png) in enumerate(expected_pairs()):
        sid = sprite_for(index)
        render(md, sid, png)
        counts[insert_header(md, png)] += 1
        print(f"{png.relative_to(ROOT)}  sprite {sid}  <- {md.relative_to(ROOT)}")
    print(f"headers: {len(expected_pairs())} pngs; md lines added {counts['added']}, "
          f"fixed {counts['fixed']}, already ok {counts['ok']}")


if __name__ == "__main__":
    main()
