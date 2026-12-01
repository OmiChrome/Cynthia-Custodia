import subprocess
import time

edge_exe = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'

# Let's take a screenshot with a tall window size (1440 x 1800) so we see the full page top to bottom!
cmd = [
    edge_exe,
    '--headless',
    '--disable-gpu',
    '--window-size=1440,1800',
    r'--screenshot=C:\Projects\CynthiaXCustodia\ui\screenshot_arena_full.png',
    'http://127.0.0.1:8000/#arena'
]
res = subprocess.run(cmd, capture_output=True)
print("Arena full page captured, code:", res.returncode)
