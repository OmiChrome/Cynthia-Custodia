from PIL import Image
import numpy as np

img = Image.open("ui/static/dp_battle/source_sheet.png")
w, h = img.size
print(f"Sheet dimensions: {w}x{h}, mode: {img.mode}")

# Let's inspect LEFT side: Backgrounds
# Columns: 0..256 (Day), 256..512 (Afternoon), 512..768 (Night)
# Let's check row boundaries by scanning vertical opacity / color along x=100
arr = np.array(img)

# Find rows in left half (x: 0..768)
# Look at y profile of non-transparent / non-white pixels
left_alpha = arr[:, :768, 3]
left_rgb = arr[:, :768, :3]
# Text is black (RGB < 50) on white/transparent background.
# Background art has colored pixels.
has_art = (left_alpha > 128) & ~((left_rgb[:, :, 0] < 50) & (left_rgb[:, :, 1] < 50) & (left_rgb[:, :, 2] < 50))
row_art_count = np.sum(has_art, axis=1)

# Print intervals where art exists
in_art = False
start_y = 0
art_rows = []
for y in range(h):
    if row_art_count[y] > 500: # large number of pixels in background row
        if not in_art:
            in_art = True
            start_y = y
    else:
        if in_art:
            in_art = False
            art_rows.append((start_y, y - 1, y - start_y))

print("\n--- Background Art Rows Detected ---")
for idx, (sy, ey, ht) in enumerate(art_rows):
    print(f"Row {idx}: y=[{sy}..{ey}] height={ht}")

# Now let's inspect the RIGHT side (x: 768..1536) for platforms
right_alpha = arr[:, 768:, 3]
right_rgb = arr[:, 768:, :3]
# In platforms, background is white or transparent
is_platform = (right_alpha > 50) & ~((right_rgb[:, :, 0] > 245) & (right_rgb[:, :, 1] > 245) & (right_rgb[:, :, 2] > 245))
# Also ignore black text labels (RGB < 40)
is_platform_art = is_platform & ~((right_rgb[:, :, 0] < 40) & (right_rgb[:, :, 1] < 40) & (right_rgb[:, :, 2] < 40))

row_plat_count = np.sum(is_platform_art, axis=1)
in_plat = False
plat_start = 0
plat_rows = []
for y in range(h):
    if row_plat_count[y] > 20:
        if not in_plat:
            in_plat = True
            plat_start = y
    else:
        if in_plat:
            in_plat = False
            if y - plat_start > 10:
                plat_rows.append((plat_start, y - 1, y - plat_start))

print("\n--- Platform Rows Detected ---")
for idx, (sy, ey, ht) in enumerate(plat_rows):
    print(f"Plat Row {idx}: y=[{sy}..{ey}] height={ht}")
