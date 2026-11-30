from PIL import Image
import numpy as np

img = Image.open("ui/static/dp_battle/source_sheet.png").convert("RGBA")

# Let's test Row 0 (Grass) Day (col 0):
# Label is at y=0..16
# Enemy platform: y in 20..60, x in 768..1024
# Player platform: y in 60..96, x in 768..1024

def extract_tight_platform(crop_img):
    arr = np.array(crop_img)
    # White background: R > 250, G > 250, B > 250
    is_white = (arr[:, :, 0] > 250) & (arr[:, :, 1] > 250) & (arr[:, :, 2] > 250)
    arr[is_white, 3] = 0 # set alpha to 0
    
    # Also ignore black text (if any accidentally included)
    is_black_txt = (arr[:, :, 0] < 30) & (arr[:, :, 1] < 30) & (arr[:, :, 2] < 30)
    # Text in DP sheet is only in the top label row, but let's be safe
    
    # Non-zero alpha mask
    active = arr[:, :, 3] > 0
    ys, xs = np.where(active)
    if len(xs) == 0:
        return None, 0, 0, 0, 0
    min_x, max_x = xs.min(), xs.max()
    min_y, max_y = ys.min(), ys.max()
    
    clean_im = Image.fromarray(arr)
    tight = clean_im.crop((min_x, min_y, max_x + 1, max_y + 1))
    return tight, min_x, min_y, max_x + 1, max_y + 1

crop_e = img.crop((768, 20, 1024, 60))
tight_e, *box_e = extract_tight_platform(crop_e)
tight_e.save("ui/static/dp_battle/debug/sample_grass_enemy.png")

crop_p = img.crop((768, 60, 1024, 96))
tight_p, *box_p = extract_tight_platform(crop_p)
tight_p.save("ui/static/dp_battle/debug/sample_grass_player.png")

print(f"Enemy tight crop: size={tight_e.size}")
print(f"Player tight crop: size={tight_p.size}")
