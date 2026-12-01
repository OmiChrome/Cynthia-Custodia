from PIL import Image
import numpy as np

img = Image.open("ui/static/dp_battle/source_sheet.png")

# Let's inspect the labels on the right side
# We saw text labels at y around 5..13, 100..109, 196..205, etc.
# Row height for each platform group:
# 0: y=0..96
# 1: y=96..192
# 2: y=192..288
# 3: y=288..384
# 4: y=384..480
# 5: y=480..576
# 6: y=576..672
# 7: y=672..768
# 8: y=768..864
# 9: y=864..960
# 10: y=960..1056
# 11: y=1056..1152
# 12: y=1152..1248
# 13: y=1248..1344

# Notice: 96 pixels per row! 96 * 14 = 1344!
# Let's check the text label for each row i=0..13 at y = i*96 .. i*96+18, x = 768..1536
import os
os.makedirs("ui/static/dp_battle/debug/plat_labels", exist_ok=True)

for i in range(14):
    top = i * 96
    # crop label area
    crop_lbl = img.crop((768, top, 1536, top + 20))
    crop_lbl.save(f"ui/static/dp_battle/debug/plat_labels/row_{i:02d}_label.png")
    
    # Also crop enemy platform row and player platform row for col 0
    crop_enemy = img.crop((768, top + 20, 768 + 256, top + 60))
    crop_player = img.crop((768, top + 60, 768 + 256, top + 96))
    crop_enemy.save(f"ui/static/dp_battle/debug/plat_labels/row_{i:02d}_c0_enemy.png")
    crop_player.save(f"ui/static/dp_battle/debug/plat_labels/row_{i:02d}_c0_player.png")

print("Saved platform row samples!")
