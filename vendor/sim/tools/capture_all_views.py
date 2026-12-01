import os
import subprocess
import time

edge_exe = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'

views = [
    ('arena', 'http://127.0.0.1:8000/#arena', 'ui/screenshot_arena.png'),
    ('team', 'http://127.0.0.1:8000/#team', 'ui/screenshot_team.png'),
    ('evaluate', 'http://127.0.0.1:8000/#evaluate', 'ui/screenshot_evaluate.png'),
    ('log', 'http://127.0.0.1:8000/#log', 'ui/screenshot_log.png'),
    ('rules', 'http://127.0.0.1:8000/#rules', 'ui/screenshot_rules.png'),
]

for name, url, rel_path in views:
    abs_path = os.path.abspath(rel_path)
    if os.path.exists(abs_path):
        os.remove(abs_path)
    cmd = [
        edge_exe,
        '--headless',
        '--disable-gpu',
        f'--screenshot={abs_path}',
        '--window-size=1440,900',
        url
    ]
    res = subprocess.run(cmd, capture_output=True)
    exists = os.path.exists(abs_path)
    size = os.path.getsize(abs_path) if exists else 0
    print(f"[{name}] {rel_path} -> Exists: {exists}, Size: {size} bytes")

print("All captures completed.")
