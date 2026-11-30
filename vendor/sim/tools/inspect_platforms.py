from PIL import Image
import numpy as np

img = Image.open("ui/static/dp_battle/source_sheet.png")
arr = np.array(img)
h, w, _ = arr.shape

# Right half is x >= 768
right_arr = arr[:, 768:, :]

# Let's inspect rows on the right
# What is the background color? Usually white (255, 255, 255) with alpha=255 or 0.
# Let's check non-white, non-transparent pixels.
alpha = right_arr[:, :, 3]
rgb = right_arr[:, :, :3]

# Identify pixels that are NOT white background (e.g. RGB < 240 or alpha < 240)
# Also note that text labels are near black (RGB < 30)
# Let's find labels on the right side first!
is_text = (alpha > 128) & (rgb[:, :, 0] < 50) & (rgb[:, :, 1] < 50) & (rgb[:, :, 2] < 50)

# Check vertical distribution of text labels on right side
text_row_count = np.sum(is_text, axis=1)

# Find connected components or bounding boxes for platforms
# A platform has colored pixels (max(R,G,B) - min(R,G,B) > 10 or luminance < 240)
is_art = (alpha > 100) & ~((rgb[:, :, 0] > 240) & (rgb[:, :, 1] > 240) & (rgb[:, :, 2] > 240))
# exclude pure text lines
art_without_text = is_art & ~is_text

# Let's scan y-ranges of platforms
art_rows = np.sum(art_without_text, axis=1) > 20
in_block = False
start_y = 0
blocks = []
for y in range(h):
    if art_rows[y]:
        if not in_block:
            in_block = True
            start_y = y
    else:
        if in_block:
            in_block = False
            if y - start_y > 8: # ignore noise
                blocks.append((start_y, y - 1))

print(f"Total platform y-blocks found: {len(blocks)}")
for i, (sy, ey) in enumerate(blocks):
    # Find x bounds in this y range
    sub = art_without_text[sy:ey+1, :]
    x_active = np.where(np.sum(sub, axis=0) > 0)[0]
    if len(x_active) > 0:
        min_x = x_active[0] + 768
        max_x = x_active[-1] + 768
        print(f"Block {i:02d}: y=[{sy}..{ey}] (h={ey-sy+1}) x=[{min_x}..{max_x}] (w={max_x-min_x+1})")
