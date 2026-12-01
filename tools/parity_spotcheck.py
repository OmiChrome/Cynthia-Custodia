# Usage: python tools/parity_spotcheck.py <seeds_per_cell>   (orchestrator check, 2026-11-30: 15 -> 720 battles, 0 mismatches)
# Orchestrator's independent parity spot-check: new random legal teams + reversed-move-order baselines,
# seeds 777000.., all 8 variants, full debug log compared.
import hashlib, json, os, random, sys, time
R="/home/user/Cynthia-Custodia"; sys.path.insert(0,R); sys.path.insert(0,R+"/vendor/sim")
os.chdir(R+"/vendor/sim")
from engine.runner import run_battle as vrb
from fastsim.runner import run_battle as frb
from engine.data import load_all
from engine.validator import validate_team
data=load_all(); rng=random.Random(4242)
species=[s for s in data.learnsets if data.learnsets[s]]
teams=[]
while len(teams)<4:
    t=[]
    for s in rng.sample(species,6):
        mv=[m for m in data.learnsets[s] if data.is_move_supported(m)]
        if len(mv)<4: break
        t.append({"species":s,"moves":rng.sample(sorted(mv),4)})
    if len(t)==6 and validate_team(t,data=data)[0]: teams.append(t)
for f in ("meomeow","datasage"):
    t=json.load(open(f"{R}/baselines/{f}.json"))["pokemon"]
    teams.append([{"species":p["species"],"moves":list(reversed(p["moves"]))} for p in t])
V=["public","offensive","defensive","speed","status","policy","aggressive","patient"]
h=lambda r: hashlib.sha256(json.dumps(r,sort_keys=True,default=str).encode()).hexdigest()
n=mm=0; tv=tf=0
for ti,t in enumerate(teams):
    for v in V:
        for s in range(777000, 777000+int(sys.argv[1])):
            a=time.perf_counter(); x=vrb(t,seed=s,variant=v,debug=True); b=time.perf_counter(); y=frb(t,seed=s,variant=v,debug=True); c=time.perf_counter()
            tv+=b-a; tf+=c-b; n+=1
            if h(x)!=h(y): mm+=1; print("MISMATCH", ti, v, s)
print(f"spot-check: {n} battles, {mm} mismatches, vendor {tv/n*1000:.1f} ms, fast {tf/n*1000:.1f} ms (debug=True)")
