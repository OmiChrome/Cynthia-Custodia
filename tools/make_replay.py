#!/usr/bin/env python3
"""Render assets/replay.gif: one REAL winning battle of submission/team.json vs public Cynthia.

The battle is played by fastsim (parity-verified against vendor/sim) with debug=True, and every
frame is drawn from that battle's own event log: move names, damage, HP numbers, faints and
switches all come from the log. Art is only taken from vendor/sim (DP battle backgrounds,
platforms and platinum sprites); nothing is drawn as Pokemon art. Scaling is Image.NEAREST.

Writes:
  assets/replay.gif   animated, loops forever (loop=0)
  assets/replay.json  the chosen seed, turns, frame count and duration

Run: python3 tools/make_replay.py
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "vendor" / "sim")]

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from fastsim.runner import run_battle  # noqa: E402

TEAM_PATH = ROOT / "submission" / "team.json"
DP = ROOT / "vendor" / "sim" / "ui" / "static" / "dp_battle"
SPR = ROOT / "vendor" / "sim" / "pokemon" / "main-sprites"
POKE_CSV = ROOT / "vendor" / "sim" / "cynthia_data" / "pokemon.csv"
FONT = ROOT / "assets" / "fonts" / "DejaVuSans-Bold.ttf"
OUT_GIF = ROOT / "assets" / "replay.gif"
OUT_JSON = ROOT / "assets" / "replay.json"

# Theme (CLAUDE brief)
CREAM = (0xF6, 0xEE, 0xE3)
SAKURA = (0xF0, 0x8F, 0xA8)
SAKURA_LT = (0xF6, 0xC1, 0xCE)
INK = (0x1A, 0x14, 0x16)
PLUM = (0x3A, 0x25, 0x40)
GOLD = (0xD8, 0xB4, 0x6A)
BAR_BG = (0xE4, 0xD3, 0xC2)

W, H = 800, 640
SCENE = (16, 72, 768, 432)  # x, y, w, h
SCENE_SCALE = 3             # 256x144 DP background -> 768x432
SPR_SCALE = 2               # 80x80 platinum sprite -> 160x160
BOX_TEXT_Y = 520
BOX_H = 104
TICK_MS = 80                # nominal frame length; rescaled to hit TARGET_S
TARGET_S = 15.0
MSG_TICKS = 3               # hold per message
HP_TICKS = 3                # frames of HP bar drain per damage event
FAINT_TICKS = 4
SWITCH_TICKS = 3
WIN_TICKS = 22

BG_NAME = "bg_snow_afternoon.png"
PLAT_E = "platform_snow_afternoon_enemy.png"
PLAT_P = "platform_snow_afternoon_player.png"
ENEMY_PLAT_C = (192, 52)    # native 256x144 coords, platform centre
PLAYER_PLAT_C = (106, 112)


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


F_TITLE = font(28)
F_TAG = font(20)
F_BOX = font(28)
F_HP_NAME = font(22)
F_HP_NUM = font(18)
F_PILL = font(20)
F_WIN = font(96)
F_WIN_SUB = font(26)


# ---------------------------------------------------------------- data

def load_species() -> dict:
    """identifier -> {id, name, base_hp} from the simulator's pokemon.csv (default forms)."""
    out = {}
    with open(POKE_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["is_default_form"] == "1":
                out[row["identifier"]] = {
                    "id": int(row["pokemon_id"]),
                    "name": row["name"],
                    "base_hp": int(row["hp"]),
                }
    return out


def max_hp(base_hp: int) -> int:
    """Gen 4 HP at level 50, IV 31, EV 0: floor((2B+31)*50/100) + 60 = B + 75."""
    return (2 * base_hp + 31) * 50 // 100 + 60


def sprite_path(pid: int, back: bool = False, frame2: bool = False) -> Path:
    for game in ("platinum", "diamond-pearl"):
        if frame2:
            p = SPR / game / "frame2" / f"{pid}.png"
        elif back:
            p = SPR / game / "back" / f"{pid}.png"
        else:
            p = SPR / game / f"{pid}.png"
        if p.is_file():
            return p
    raise FileNotFoundError(f"no sprite for {pid} back={back} frame2={frame2}")


def load_sprite(pid: int, back: bool) -> Image.Image:
    im = Image.open(sprite_path(pid, back=back)).convert("RGBA")
    return im.resize((im.width * SPR_SCALE, im.height * SPR_SCALE), Image.NEAREST)


# ---------------------------------------------------------------- scene

def build_scene() -> Image.Image:
    bg = Image.open(DP / BG_NAME).convert("RGBA")
    scene = bg.resize((bg.width * SCENE_SCALE, bg.height * SCENE_SCALE), Image.NEAREST)
    for plat, centre in ((PLAT_E, ENEMY_PLAT_C), (PLAT_P, PLAYER_PLAT_C)):
        p = Image.open(DP / plat).convert("RGBA")
        p = p.resize((p.width * SCENE_SCALE, p.height * SCENE_SCALE), Image.NEAREST)
        x = centre[0] * SCENE_SCALE - p.width // 2
        y = centre[1] * SCENE_SCALE - p.height // 2
        scene.alpha_composite(p, (x, y))
    return scene.convert("RGBA")


def sprite_xy(side: str) -> tuple[int, int]:
    """Top-left of a 160x160 sprite box standing on its platform."""
    if side == "b":  # Cynthia, top right
        cx, cy = ENEMY_PLAT_C[0] * SCENE_SCALE, ENEMY_PLAT_C[1] * SCENE_SCALE
    else:            # us, bottom left
        cx, cy = PLAYER_PLAT_C[0] * SCENE_SCALE, PLAYER_PLAT_C[1] * SCENE_SCALE
    box = 80 * SPR_SCALE
    return cx - box // 2, cy + 10 - box


# ---------------------------------------------------------------- drawing helpers

def rounded(draw: ImageDraw.ImageDraw, box, fill, outline=INK, width=3, radius=10):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def wrap(text: str, fnt: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if fnt.getlength(trial) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def bar_colour(frac: float) -> tuple[int, int, int]:
    if frac > 0.5:
        return PLUM
    if frac > 0.2:
        return GOLD
    return SAKURA


def draw_hp_box(img: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int,
                name: str, hp: int, mx: int, show_numbers: bool):
    d = img
    rounded(d, (x, y, x + w, y + h), fill=CREAM)
    d.text((x + 14, y + 8), name.upper(), font=F_HP_NAME, fill=INK)
    d.text((x + w - 14, y + 10), "Lv50", font=F_HP_NUM, fill=PLUM, anchor="ra")
    bx, by, bw, bh = x + 14, y + 36, w - 28, 12
    d.rectangle((bx, by, bx + bw, by + bh), fill=BAR_BG, outline=INK, width=2)
    frac = max(0.0, min(1.0, hp / mx)) if mx else 0.0
    fill_w = int(round((bw - 4) * frac))
    if fill_w > 0:
        d.rectangle((bx + 2, by + 2, bx + 2 + fill_w, by + bh - 2), fill=bar_colour(frac))
    if show_numbers:
        d.text((x + w - 14, y + h - 10), f"HP {hp}/{mx}", font=F_HP_NUM, fill=PLUM, anchor="rd")


def draw_pill(d: ImageDraw.ImageDraw, x: int, y: int, text: str):
    tw = int(F_PILL.getlength(text))
    rounded(d, (x, y, x + tw + 28, y + 34), fill=GOLD, radius=17)
    d.text((x + 14, y + 17), text, font=F_PILL, fill=INK, anchor="lm")


def draw_text_box(d: ImageDraw.ImageDraw, msg: str):
    rounded(d, (16, BOX_TEXT_Y, 16 + 768, BOX_TEXT_Y + BOX_H), fill=CREAM, radius=12)
    lines = wrap(msg, F_BOX, 720)[:2]
    for i, line in enumerate(lines):
        d.text((40, BOX_TEXT_Y + 24 + i * 38), line, font=F_BOX, fill=INK)


def draw_win_panel(scene: Image.Image, left: int, right: int):
    """Manga-style panel: slanted sakura halftone, ink frame, big YOU WIN."""
    layer = Image.new("RGBA", scene.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    poly = [(150, 70), (650, 70), (620, 350), (120, 350)]
    d.polygon(poly, fill=SAKURA)
    # halftone dots
    for yy in range(70, 350, 9):
        off = 0 if (yy // 9) % 2 == 0 else 4
        for xx in range(120 + off, 650, 9):
            d.ellipse((xx - 2, yy - 2, xx + 2, yy + 2), fill=SAKURA_LT)
    d.line(poly + [poly[0]], fill=INK, width=6, joint="curve")
    d.text((384, 170), "YOU WIN!", font=F_WIN, fill=CREAM, anchor="mm",
           stroke_width=8, stroke_fill=INK)
    d.text((384, 290), f"CYNTHIA: {left}/6 LEFT", font=F_WIN_SUB, fill=INK, anchor="mm")
    d.text((384, 322), f"OUR TEAM: {right}/6 LEFT", font=F_WIN_SUB, fill=INK, anchor="mm")
    scene.alpha_composite(layer)


# ---------------------------------------------------------------- rendering

class Renderer:
    def __init__(self, species: dict):
        self.species = species
        self.base = build_scene()
        self._sprites: dict = {}

    def sprite(self, ident: str, side: str) -> Image.Image:
        key = (ident, side)
        if key not in self._sprites:
            self._sprites[key] = load_sprite(self.species[ident]["id"], back=(side == "a"))
        return self._sprites[key]

    def render(self, st: dict) -> Image.Image:
        canvas = Image.new("RGBA", (W, H), CREAM + (255,))
        d = ImageDraw.Draw(canvas)
        # header
        d.rectangle((0, 0, W, 64), fill=PLUM)
        d.text((22, 32), "OUR TEAM vs CYNTHIA", font=F_TITLE, fill=CREAM, anchor="lm")
        d.text((W - 22, 32), st["tag"], font=F_TAG, fill=GOLD, anchor="rm")

        # scene
        scene = self.base.copy()
        for side in ("b", "a"):  # Cynthia first so our back sprite sits in front
            s = st["sides"][side]
            if s["sp"] is None or not s["show"]:
                continue
            spr = self.sprite(s["sp"], side)
            if s["alpha"] < 255:
                spr = spr.copy()
                a = spr.getchannel("A").point(lambda v, k=s["alpha"]: v * k // 255)
                spr.putalpha(a)
            x, y = sprite_xy(side)
            scene.alpha_composite(spr, (x + s["dx"] + s["shake"], y + s["dy"]))
        sd = ImageDraw.Draw(scene)
        b, a = st["sides"]["b"], st["sides"]["a"]
        if b["sp"]:
            draw_hp_box(sd, 14, 14, 290, 76, b["name"], b["hp"], b["mx"], show_numbers=True)
            if st["turn"]:
                draw_pill(sd, 14, 100, f"TURN {st['turn']}")
        if a["sp"]:
            draw_hp_box(sd, 454, 186, 300, 84, a["name"], a["hp"], a["mx"], show_numbers=True)
        if st["win"]:
            draw_win_panel(scene, st["win"][0], st["win"][1])
        canvas.alpha_composite(scene, (SCENE[0], SCENE[1]))
        # frame border and text box
        d.rectangle((SCENE[0] - 3, SCENE[1] - 3, SCENE[0] + SCENE[2] + 2, SCENE[1] + SCENE[3] + 2),
                    outline=INK, width=3)
        draw_text_box(d, st["msg"])
        d.rectangle((0, 0, W - 1, H - 1), outline=INK, width=3)
        return canvas.convert("RGB")


# ---------------------------------------------------------------- timeline

def choose_seed() -> tuple[int, dict, list]:
    team = json.loads(TEAM_PATH.read_text(encoding="utf-8"))
    for seed in range(1000, 100000):
        r = run_battle(team, seed=seed, variant="public", debug=True)
        if r.get("winner") == "a" and 8 <= r["turns"] <= 14:
            return seed, r, team
    raise RuntimeError("no winning seed found")


def side_state(sp: str | None, name: str, hp: int, mx: int) -> dict:
    return {"sp": sp, "name": name, "hp": hp, "mx": mx, "dx": 0, "dy": 0,
            "alpha": 255, "shake": 0, "show": True}


def build_timeline(seed: int, r: dict, team: list, species: dict):
    """Return list of (state, ticks). Every HP and name comes from the battle log."""
    log = r["log"]
    cur: dict[str, dict[str, int]] = {"a": {}, "b": {}}
    team_b = [p["species"] for p in next(e for e in log if e["type"] == "battle_start")["team_b"]]

    def nm(ident: str) -> str:
        return species[ident]["name"].upper()

    def mx_of(ident: str) -> int:
        return max_hp(species[ident]["base_hp"])

    def hp_of(side: str, ident: str) -> int:
        return cur[side].setdefault(ident, mx_of(ident))

    st = {"turn": 0, "msg": "", "win": None,
          "tag": f"seed {seed} · real log · {r['turns']} turns",
          "sides": {"a": side_state(None, "", 0, 1), "b": side_state(None, "", 0, 1)}}
    out: list = []

    def emit(ticks: int = 1):
        out.append((copy.deepcopy(st), ticks))

    def set_active(side: str, ident: str):
        hp = hp_of(side, ident)
        st["sides"][side] = side_state(ident, nm(ident), hp, mx_of(ident))

    def set_msg(text: str, ticks: int = MSG_TICKS):
        st["msg"] = text
        emit(ticks)

    for e in log:
        t = e["type"]
        if t == "battle_start":
            lead_a = e["team_a"][0]["species"]
            lead_b = e["team_b"][0]["species"]
            set_active("a", lead_a)
            set_active("b", lead_b)
            set_msg(f"CYNTHIA sent out {nm(lead_b)}!")
            set_msg(f"Go! {nm(lead_a)}!")
        elif t == "turn_start":
            st["turn"] = e["turn"]
        elif t == "move_used":
            ident = e["pokemon"]
            set_msg(f"{nm(ident)} used {e['move_name'].upper()}!")
        elif t == "miss":
            set_msg(f"{nm(e['pokemon'])}'s attack missed!")
        elif t == "damage":
            side, ident = e["side"], e["pokemon"]
            prev = hp_of(side, ident)
            if prev != e["hp_before"]:
                raise AssertionError(f"HP desync {side}/{ident}: {prev} vs {e['hp_before']}")
            if e["hp_max"] != mx_of(ident):
                raise AssertionError(f"max HP mismatch {ident}: {e['hp_max']} vs {mx_of(ident)}")
            new = e["hp_after"]
            if st["sides"][side]["sp"] != ident:
                raise AssertionError(f"damage to inactive {ident}")
            for k in range(1, HP_TICKS + 1):
                val = round(prev + (new - prev) * k / HP_TICKS)
                st["sides"][side]["hp"] = val
                st["sides"][side]["shake"] = (6 if k % 2 else -6) if k < HP_TICKS else 0
                emit(1)
            st["sides"][side]["shake"] = 0
            cur[side][ident] = new
            eff = e.get("effectiveness", 1.0)
            if e.get("crit"):
                set_msg("A critical hit!", 2)
            if eff >= 2.0:
                set_msg("It's super effective!", 2)
            elif eff == 0:
                set_msg("It had no effect...", 2)
            elif 0 < eff < 1.0:
                set_msg("It's not very effective...", 2)
        elif t == "faint":
            side, ident = e["side"], e["pokemon"]
            set_msg(f"{nm(ident)} fainted!", 2)
            for k in range(1, FAINT_TICKS + 1):
                s = st["sides"][side]
                s["dy"] = k * 9
                s["alpha"] = max(0, 255 - k * 64)
                emit(1)
            st["sides"][side]["show"] = False
        elif t == "switch":
            side, ident = e["side"], e["pokemon"]
            set_active(side, ident)
            s = st["sides"][side]
            start = -140 if side == "a" else 140
            for k in range(SWITCH_TICKS):
                s["dx"] = round(start * (SWITCH_TICKS - 1 - k) / (SWITCH_TICKS - 1)) if SWITCH_TICKS > 1 else 0
                emit(1)
            s["dx"] = 0
            if side == "b":
                set_msg(f"CYNTHIA sent out {nm(ident)}!")
            else:
                set_msg(f"Go! {nm(ident)}!")
        elif t == "battle_end":
            if e["winner"] == "a":
                left_b = sum(1 for p in team_b if cur["b"].get(p, mx_of(p)) > 0)
                left_a = sum(1 for p in team["pokemon"] if cur["a"].get(p["species"], mx_of(p["species"])) > 0)
                st["win"] = (left_b, left_a)
                st["msg"] = f"We won in {e.get('turn', r['turns'])} turns!"
                emit(WIN_TICKS)
            else:
                raise RuntimeError("replay seed is not a win")
        # forced_switch carries no visuals; the following switch event does the work
    return out


def assemble(frames_in: list):
    """Render, merge identical neighbours, and quantize with one shared palette."""
    rend = RENDERER
    imgs: list[Image.Image] = []
    ticks: list[int] = []
    last = None
    for st, n in frames_in:
        im = rend.render(st)
        digest = hashlib.md5(im.tobytes()).digest()
        if digest == last:
            ticks[-1] += n
        else:
            imgs.append(im)
            ticks.append(n)
            last = digest
    # shared palette from a sample of distinct frames
    step = max(1, len(imgs) // 24)
    sample = imgs[::step]
    mont = Image.new("RGB", (W * len(sample), H))
    for i, im in enumerate(sample):
        mont.paste(im, (i * W, 0))
    pal = mont.quantize(colors=160, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in imgs]
    return q, ticks


RENDERER: Renderer | None = None


def main() -> None:
    global RENDERER
    species = load_species()
    seed, r, team = choose_seed()
    RENDERER = Renderer(species)
    frames_in = build_timeline(seed, r, team, species)
    total_ticks = sum(n for _, n in frames_in)
    ms = TICK_MS
    q, ticks = assemble(frames_in)
    total_ms = sum(ticks) * ms
    # scale the per-frame time so the whole loop lasts about TARGET_S seconds
    scale = TARGET_S * 1000 / total_ms
    durs = [max(20, int(round(n * ms * scale / 10)) * 10) for n in ticks]
    q[0].save(
        OUT_GIF,
        save_all=True,
        append_images=q[1:],
        duration=durs,
        loop=0,
        optimize=True,
    )
    info = {
        "seed": seed,
        "turns": r["turns"],
        "winner": r["winner"],
        "variant": "public",
        "team": "submission/team.json",
        "source": "fastsim.runner.run_battle(debug=True) event log, parity-verified vs vendor/sim",
        "events": len(r["log"]),
        "gif_frames": len(q),
        "duration_s": round(sum(durs) / 1000, 2),
        "gif_bytes": OUT_GIF.stat().st_size,
        "width": W,
        "height": H,
    }
    OUT_JSON.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
