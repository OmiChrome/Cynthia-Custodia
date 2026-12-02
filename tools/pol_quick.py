"""Quick local A/B of submission/policy.py vs baseline (fastsim). python tools/pol_quick.py [n] [ENABLE]"""
import sys, json, importlib.util
sys.path.insert(0, '.'); sys.path.insert(0, 'vendor/sim')
spec = importlib.util.spec_from_file_location('pol', 'submission/policy.py'); pol = importlib.util.module_from_spec(spec); spec.loader.exec_module(pol)
from fastsim.runner import run_battle
n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
if len(sys.argv) > 2: pol.PARAMS["ENABLE"] = int(sys.argv[2])
t = json.load(open('submission/team.json'))['pokemon']
for v in ['policy', 'aggressive', 'patient']:
    w = sum(run_battle(t, seed=900000 + s, variant=('public' if v == 'policy' else v), policy=pol.choose_move)['winner'] == 'a' for s in range(n))
    w0 = sum(run_battle(t, seed=900000 + s, variant=v)['winner'] == 'a' for s in range(n))
    print(v, 'policy', w, 'base', w0)
