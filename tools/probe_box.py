"""Probe a machine: cores, RAM, and vendor-sim battle throughput with all cores for ~DUR seconds."""
import json, multiprocessing as mp, os, platform, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vendor", "sim"))
DUR = float(os.environ.get("PROBE_SECONDS", "90"))
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TEAM = os.path.join(ROOT, "baselines", "meomeow.json")

def work(args):
    wid, deadline = args
    os.chdir(os.path.join(ROOT, "vendor", "sim"))  # engine.data.load_all reads ./cynthia_data
    if os.environ.get("PROBE_ENGINE", "vendor") == "fast":
        sys.path.insert(0, ROOT)
        from fastsim.runner import run_battle
    else:
        from engine.runner import run_battle
    run_battle(json.load(open(TEAM)), seed=1, variant="public")  # warm-up (data load) outside the timed loop
    team = json.load(open(TEAM)); n = 0; s = 900000 + wid * 100000
    v = ["public", "aggressive", "patient"]
    while time.time() < deadline:
        run_battle(team, seed=s + n, variant=v[n % 3]); n += 1
    return n

if __name__ == "__main__":
    info = {"nproc_cpu_count": os.cpu_count(), "affinity": len(os.sched_getaffinity(0)),
            "python": sys.version.split()[0], "machine": platform.machine(), "proc": platform.processor()}
    try:
        info["mem_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
    except Exception: pass
    try:
        info["cpu_model"] = [l.split(":")[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")][0]
    except Exception: pass
    info["engine"] = os.environ.get("PROBE_ENGINE", "vendor")
    print("BOX", json.dumps(info), flush=True)
    for k in sorted({1, info["affinity"]}):
        dl = time.time() + DUR
        t0 = time.time()
        with mp.Pool(k) as p:
            ns = p.map(work, [(i, dl) for i in range(k)])
        el = time.time() - t0
        print("THROUGHPUT", json.dumps({"workers": k, "battles": sum(ns), "sec": round(el, 1),
              "battles_per_sec": round(sum(ns) / el, 2), "per_core": round(sum(ns) / el / k, 2)}), flush=True)
