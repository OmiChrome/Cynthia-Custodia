"""tools/slice_dp_battle.py

Slices Pokemon Diamond/Pearl/Platinum battle backgrounds and platforms
from ui/static/dp_battle/source_sheet.png. Uses Pillow only.

Outputs:
- Background PNGs: bg_<theme>_<time>.png
- Platform PNGs: platform_<theme>_<time>_enemy.png, platform_<theme>_<time>_player.png
- Contact sheets: contact_sheet_backgrounds.png, contact_sheet_platforms.png, contact_sheet_assembled.png
- Manifest: ui/static/dp_battle/manifest.json
"""

import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
DP_DIR = ROOT_DIR / "ui" / "static" / "dp_battle"
SOURCE_IMAGE = DP_DIR / "source_sheet.png"


def remove_white_bg(pil_img: Image.Image, threshold: int = 248) -> Image.Image:
    """Convert white or near-white background pixels to transparent."""
    arr = np.array(pil_img.convert("RGBA"))
    # White background: RGB components all >= threshold
    white_mask = (arr[:, :, 0] >= threshold) & (arr[:, :, 1] >= threshold) & (arr[:, :, 2] >= threshold)
    arr[white_mask, 3] = 0
    return Image.fromarray(arr)


def tight_crop_platform(pil_img: Image.Image, threshold: int = 248):
    """Clean white bg, tightly crop bounding box of active pixels."""
    clean = remove_white_bg(pil_img, threshold=threshold)
    arr = np.array(clean)
    active = arr[:, :, 3] > 0
    ys, xs = np.where(active)
    if len(xs) == 0:
        return None, 0, 0
    min_x, max_x = int(xs.min()), int(xs.max())
    min_y, max_y = int(ys.min()), int(ys.max())
    cropped = clean.crop((min_x, min_y, max_x + 1, max_y + 1))
    return cropped, min_x, min_y


def main():
    if not SOURCE_IMAGE.is_file():
        raise FileNotFoundError(f"Source sheet not found at: {SOURCE_IMAGE}")

    print(f"Loading {SOURCE_IMAGE}...")
    source = Image.open(SOURCE_IMAGE).convert("RGBA")
    w, h = source.size
    print(f"Source sheet size: {w}x{h}")

    DP_DIR.mkdir(parents=True, exist_ok=True)

    manifest = {
        "version": "1.0",
        "description": "Pokemon Diamond/Pearl/Platinum Battle Assets Ripped by KLNOTHINCOMIN",
        "standard_resolution": {"width": 256, "height": 144},
        "backgrounds": {},
        "platforms": {},
        "arenas": {}
    }

    # =========================================================================
    # 1. SLICE LEFT HALF: BACKGROUNDS (x: 0..768)
    # =========================================================================
    # Rows: height pitch is 168 px (16px label + 152px art).
    # Native DS battle background is 256x144. We crop 256x144 starting at y = 16 + i*168.
    # Columns: 0 = day (0..256), 1 = afternoon (256..512), 2 = night (512..768)
    bg_definitions = [
        {"theme": "ocean", "row": 0, "cols": ["day", "afternoon", "night"]},
        {"theme": "mountain", "row": 1, "cols": ["day", "afternoon", "night"]},
        {"theme": "grassland", "row": 2, "cols": ["day", "afternoon", "night"]},
        {"theme": "forest", "row": 3, "cols": ["day", "afternoon", "night"]},
        {"theme": "cave_a", "row": 4, "cols": ["default", "dark", "night"]},
        {"theme": "snow", "row": 5, "cols": ["day", "afternoon", "night"]},
        {"theme": "indoor", "row": 6, "cols": ["default", "afternoon", "night"]},
        {"theme": "cave_b", "row": 7, "cols": ["default", "dark", "night"]},
        {"theme": "indoor_2", "row": 8, "cols": ["default", "afternoon", "night"]},
        {"theme": "distortion", "row": 9, "cols": ["default", "afternoon", "night"]},
        {"theme": "tower", "row": 10, "cols": ["default", "afternoon", "night"]},
    ]

    saved_backgrounds = []

    for bg_def in bg_definitions:
        theme = bg_def["theme"]
        row_idx = bg_def["row"]
        y_top = 16 + row_idx * 168
        # Standard battle background is 256x144
        y_bottom = y_top + 144

        for col_idx, time_name in enumerate(bg_def["cols"]):
            x_left = col_idx * 256
            x_right = x_left + 256

            bg_crop = source.crop((x_left, y_top, x_right, y_bottom))
            
            # File naming
            if time_name in ("day", "afternoon", "night"):
                filename = f"bg_{theme}_{time_name}.png"
            elif theme in ("cave_a", "cave_b", "indoor", "indoor_2", "distortion", "tower") and col_idx == 0:
                filename = f"bg_{theme}.png"
            else:
                filename = f"bg_{theme}_{time_name}.png"

            out_path = DP_DIR / filename
            bg_crop.save(out_path)
            
            manifest["backgrounds"][filename] = {
                "theme": theme,
                "time": time_name,
                "file": filename,
                "width": 256,
                "height": 144
            }
            saved_backgrounds.append((filename, bg_crop, theme, time_name))

    print(f"Saved {len(manifest['backgrounds'])} backgrounds.")

    # =========================================================================
    # 2. SLICE RIGHT HALF: PLATFORMS (x: 768..1536)
    # =========================================================================
    # Each platform block has pitch 96px:
    # y = i * 96:
    # Label is y=0..16
    # Enemy platform row is y=18..58 (x: col*256..col*256+256)
    # Player platform row is y=58..96 (x: col*256..col*256+256)
    plat_definitions = [
        {"theme": "grass", "row": 0, "cols": ["day", "afternoon", "night"]},
        {"theme": "water", "row": 1, "cols": ["day", "afternoon", "night"]},
        {"theme": "field", "row": 2, "cols": ["day", "afternoon", "night"]},
        {"theme": "ice", "row": 3, "cols": ["day", "afternoon", "night"]},
        {"theme": "rocky", "row": 4, "cols": ["day", "afternoon", "night"]},
        {"theme": "snow", "row": 5, "cols": ["day", "afternoon", "night"]},
        {"theme": "sand", "row": 6, "cols": ["day", "afternoon", "night"]},
        {"theme": "mud", "row": 7, "cols": ["day", "afternoon", "night"]},
        {"theme": "wet_path", "row": 8, "cols": ["day", "afternoon", "night"]},
        {"theme": "cave", "row": 9, "cols": ["default"]},
        {"theme": "bertha", "row": 10, "cols": ["default"]},
        {"theme": "cynthia", "row": 11, "cols": ["default"]},
        {"theme": "indoor", "row": 12, "cols": ["default"]},
        {"theme": "battle_hall", "row": 13, "cols": ["default"]},
    ]

    saved_platforms = []

    for p_def in plat_definitions:
        theme = p_def["theme"]
        row_idx = p_def["row"]
        y_base = row_idx * 96

        for col_idx, time_name in enumerate(p_def["cols"]):
            x_base = 768 + col_idx * 256

            # Enemy platform (top sub-row: y_base+16 .. y_base+58)
            crop_e_region = source.crop((x_base, y_base + 16, x_base + 256, y_base + 58))
            tight_e, *box_e = tight_crop_platform(crop_e_region)

            if tight_e is not None:
                ew, eh = tight_e.size
                # Player platform: To prevent flat-bottom clipping and ensure a full 360-degree complete oval,
                # we scale the authentic themed platform oval to full player battle proportions (204px wide).
                pw = 204
                ph = int(eh * (pw / ew))
                tight_p = tight_e.resize((pw, ph), Image.Resampling.NEAREST)

                # Name generation
                if time_name in ("day", "afternoon", "night"):
                    name_e = f"platform_{theme}_{time_name}_enemy.png"
                    name_p = f"platform_{theme}_{time_name}_player.png"
                else:
                    name_e = f"platform_{theme}_enemy.png"
                    name_p = f"platform_{theme}_player.png"

                # Save files
                path_e = DP_DIR / name_e
                path_p = DP_DIR / name_p
                tight_e.save(path_e)
                tight_p.save(path_p)

                # Anchor points (where Pokémon feet stand on the platform)
                # Both enemy and player platforms are authentic complete ovals
                anchor_e = {"x": round(ew / 2), "y": round(eh * 0.44)}
                anchor_p = {"x": round(pw / 2), "y": round(ph * 0.44)}

                manifest["platforms"][name_e] = {
                    "theme": theme,
                    "time": time_name,
                    "role": "enemy",
                    "file": name_e,
                    "width": ew,
                    "height": eh,
                    "anchor": anchor_e
                }
                manifest["platforms"][name_p] = {
                    "theme": theme,
                    "time": time_name,
                    "role": "player",
                    "file": name_p,
                    "width": pw,
                    "height": ph,
                    "anchor": anchor_p
                }

                saved_platforms.append((name_e, tight_e, anchor_e, "enemy", theme, time_name))
                saved_platforms.append((name_p, tight_p, anchor_p, "player", theme, time_name))

    print(f"Saved {len(manifest['platforms'])} platforms.")

    # =========================================================================
    # 3. BUILD ARENA COMBINATIONS IN MANIFEST
    # =========================================================================
    arena_combos = [
        # Grassland
        {"theme": "grassland", "time": "day", "bg": "bg_grassland_day.png", "plat_e": "platform_grass_day_enemy.png", "plat_p": "platform_grass_day_player.png"},
        {"theme": "grassland", "time": "afternoon", "bg": "bg_grassland_afternoon.png", "plat_e": "platform_grass_afternoon_enemy.png", "plat_p": "platform_grass_afternoon_player.png"},
        {"theme": "grassland", "time": "night", "bg": "bg_grassland_night.png", "plat_e": "platform_grass_night_enemy.png", "plat_p": "platform_grass_night_player.png"},

        # Forest
        {"theme": "forest", "time": "day", "bg": "bg_forest_day.png", "plat_e": "platform_grass_day_enemy.png", "plat_p": "platform_grass_day_player.png"},
        {"theme": "forest", "time": "afternoon", "bg": "bg_forest_afternoon.png", "plat_e": "platform_grass_afternoon_enemy.png", "plat_p": "platform_grass_afternoon_player.png"},
        {"theme": "forest", "time": "night", "bg": "bg_forest_night.png", "plat_e": "platform_grass_night_enemy.png", "plat_p": "platform_grass_night_player.png"},

        # Mountain
        {"theme": "mountain", "time": "day", "bg": "bg_mountain_day.png", "plat_e": "platform_rocky_day_enemy.png", "plat_p": "platform_rocky_day_player.png"},
        {"theme": "mountain", "time": "afternoon", "bg": "bg_mountain_afternoon.png", "plat_e": "platform_rocky_afternoon_enemy.png", "plat_p": "platform_rocky_afternoon_player.png"},
        {"theme": "mountain", "time": "night", "bg": "bg_mountain_night.png", "plat_e": "platform_rocky_night_enemy.png", "plat_p": "platform_rocky_night_player.png"},

        # Ocean
        {"theme": "ocean", "time": "day", "bg": "bg_ocean_day.png", "plat_e": "platform_water_day_enemy.png", "plat_p": "platform_water_day_player.png"},
        {"theme": "ocean", "time": "afternoon", "bg": "bg_ocean_afternoon.png", "plat_e": "platform_water_afternoon_enemy.png", "plat_p": "platform_water_afternoon_player.png"},
        {"theme": "ocean", "time": "night", "bg": "bg_ocean_night.png", "plat_e": "platform_water_night_enemy.png", "plat_p": "platform_water_night_player.png"},

        # Snow
        {"theme": "snow", "time": "day", "bg": "bg_snow_day.png", "plat_e": "platform_snow_day_enemy.png", "plat_p": "platform_snow_day_player.png"},
        {"theme": "snow", "time": "afternoon", "bg": "bg_snow_afternoon.png", "plat_e": "platform_snow_afternoon_enemy.png", "plat_p": "platform_snow_afternoon_player.png"},
        {"theme": "snow", "time": "night", "bg": "bg_snow_night.png", "plat_e": "platform_snow_night_enemy.png", "plat_p": "platform_snow_night_player.png"},

        # Cave
        {"theme": "cave", "time": "day", "bg": "bg_cave_a.png", "plat_e": "platform_cave_enemy.png", "plat_p": "platform_cave_player.png"},
        {"theme": "cave", "time": "afternoon", "bg": "bg_cave_a.png", "plat_e": "platform_rocky_afternoon_enemy.png", "plat_p": "platform_rocky_afternoon_player.png"},
        {"theme": "cave", "time": "night", "bg": "bg_cave_b.png", "plat_e": "platform_cave_enemy.png", "plat_p": "platform_cave_player.png"},

        # Indoor
        {"theme": "indoor", "time": "day", "bg": "bg_indoor.png", "plat_e": "platform_indoor_enemy.png", "plat_p": "platform_indoor_player.png"},
        {"theme": "indoor", "time": "afternoon", "bg": "bg_indoor_2.png", "plat_e": "platform_indoor_enemy.png", "plat_p": "platform_indoor_player.png"},
        {"theme": "indoor", "time": "night", "bg": "bg_tower.png", "plat_e": "platform_cynthia_enemy.png", "plat_p": "platform_cynthia_player.png"},
    ]

    for c in arena_combos:
        key = f"{c['theme']}_{c['time']}"
        manifest["arenas"][key] = c

    # Write manifest.json
    manifest_path = DP_DIR / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"Saved manifest to {manifest_path}")

    # =========================================================================
    # 4. GENERATE CONTACT SHEETS
    # =========================================================================
    # A) Backgrounds Contact Sheet
    cols = 3
    num_bgs = len(saved_backgrounds)
    rows = (num_bgs + cols - 1) // cols
    cell_w, cell_h = 256, 144 + 20
    cs_bg = Image.new("RGBA", (cols * cell_w, rows * cell_h), (26, 26, 36, 255))
    draw_bg = ImageDraw.Draw(cs_bg)

    for idx, (fname, bim, th, tm) in enumerate(saved_backgrounds):
        r = idx // cols
        c = idx % cols
        x = c * cell_w
        y = r * cell_h
        cs_bg.paste(bim, (x, y))
        draw_bg.rectangle([x, y + 144, x + cell_w, y + cell_h], fill=(15, 15, 25, 255))
        draw_bg.text((x + 8, y + 147), f"{fname}", fill=(240, 240, 240, 255))

    cs_bg_path = DP_DIR / "contact_sheet_backgrounds.png"
    cs_bg.save(cs_bg_path)
    print(f"Saved {cs_bg_path}")

    # B) Platforms Contact Sheet (With Anchors)
    # Grid of platforms with their anchors drawn in red
    p_cols = 4
    num_p = len(saved_platforms)
    p_rows = (num_p + p_cols - 1) // p_cols
    p_cell_w, p_cell_h = 230, 70
    cs_plat = Image.new("RGBA", (p_cols * p_cell_w, p_rows * p_cell_h), (35, 38, 48, 255))
    draw_p = ImageDraw.Draw(cs_plat)

    for idx, (pname, pim, anch, role, th, tm) in enumerate(saved_platforms):
        r = idx // p_cols
        c = idx % p_cols
        x = c * p_cell_w
        y = r * p_cell_h
        draw_p.rectangle([x, y, x + p_cell_w - 2, y + p_cell_h - 2], outline=(60, 65, 80, 255))

        pw, ph = pim.size
        # Center platform in cell
        ox = x + (p_cell_w - pw) // 2
        oy = y + 16 + (p_cell_h - 20 - ph) // 2
        cs_plat.paste(pim, (ox, oy), pim)

        # Draw red anchor crosshair
        ax = ox + anch["x"]
        ay = oy + anch["y"]
        draw_p.line([ax - 4, ay, ax + 4, ay], fill=(255, 60, 60, 255), width=2)
        draw_p.line([ax, ay - 4, ax, ay + 4], fill=(255, 60, 60, 255), width=2)

        # Label
        draw_p.text((x + 6, y + 2), f"{pname} ({pw}x{ph})", fill=(200, 220, 240, 255))

    cs_plat_path = DP_DIR / "contact_sheet_platforms.png"
    cs_plat.save(cs_plat_path)
    print(f"Saved {cs_plat_path}")

    # C) Combined Assembled Arenas Contact Sheet
    # Shows the 7 main themes x 3 times (Day / Afternoon / Night) fully assembled!
    main_themes = ["grassland", "forest", "mountain", "ocean", "snow", "cave", "indoor"]
    times = ["day", "afternoon", "night"]

    comb_w = len(times) * 256
    comb_h = len(main_themes) * (144 + 20)
    cs_comb = Image.new("RGBA", (comb_w, comb_h), (18, 18, 24, 255))
    draw_comb = ImageDraw.Draw(cs_comb)

    for row_i, th in enumerate(main_themes):
        for col_j, tm in enumerate(times):
            key = f"{th}_{tm}"
            c = manifest["arenas"].get(key)
            if not c:
                continue

            x = col_j * 256
            y = row_i * (144 + 20)

            # Load BG
            bg_im = Image.open(DP_DIR / c["bg"]).convert("RGBA")
            scene = bg_im.copy()

            # Load platforms
            plat_e_info = manifest["platforms"].get(c["plat_e"])
            plat_p_info = manifest["platforms"].get(c["plat_p"])

            if plat_e_info:
                p_e = Image.open(DP_DIR / c["plat_e"]).convert("RGBA")
                # Enemy platform sits top-right: e.g. x=135, y=45
                scene.paste(p_e, (135, 45), p_e)

            if plat_p_info:
                p_p = Image.open(DP_DIR / c["plat_p"]).convert("RGBA")
                # Player platform sits bottom-left: e.g. x=10, y=98
                scene.paste(p_p, (10, 98), p_p)

            cs_comb.paste(scene, (x, y))
            draw_comb.rectangle([x, y + 144, x + 256, y + 144 + 20], fill=(12, 12, 18, 255))
            draw_comb.text((x + 8, y + 147), f"{th.upper()} • {tm.upper()}", fill=(255, 215, 0, 255))

    cs_comb_path = DP_DIR / "contact_sheet_assembled.png"
    cs_comb.save(cs_comb_path)
    print(f"Saved {cs_comb_path}")
    print("\nDP Battle sprite slicing completed successfully!")


if __name__ == "__main__":
    main()
