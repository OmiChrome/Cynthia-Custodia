"""Quick local A/B: python tools/pol_quick.py N [policy_file] -> wins on policy (Giratina) / aggressive / patient vs baseline."""
import sys, json
sys.path.insert(0, '.'); sys.path.insert(0, 'tools')
from variants_ext import run_any
n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
pf = sys.argv[2] if len(sys.argv) > 2 else 'submission/policy.py'
t = json.load(open('submission/team.json'))['pokemon']
for v in ['public', 'aggressive', 'patient']:
    w = sum(run_any(t, f'pol:{pf}|{v}', 900000 + s, 'fast')['winner'] == 'a' for s in range(n))
    print(v if v != 'public' else 'giratina', 'policy', w, '/', n)
