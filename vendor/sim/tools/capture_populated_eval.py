import subprocess
import time

edge_exe = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'

# Let's take a screenshot of evaluate view after clicking Run 100 Seeds
js_script = """
setTimeout(async () => {
    const btn = document.getElementById('btnRunEval100');
    if (btn) btn.click();
}, 500);
"""

# Or we can just use the evaluate view with virtual-time-budget
cmd = [
    edge_exe,
    '--headless',
    '--disable-gpu',
    '--window-size=1440,1100',
    '--virtual-time-budget=8000',
    r'--screenshot=C:\Projects\CynthiaXCustodia\ui\screenshot_evaluate_populated.png',
    'http://127.0.0.1:8000/#evaluate'
]
res = subprocess.run(cmd, capture_output=True)
print("Populated eval captured.")
