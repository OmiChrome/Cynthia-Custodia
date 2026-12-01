# Generic Kaggle job: unpack the private code dataset, run JOB_CMD, leave results in /kaggle/working/out.
import glob, os, subprocess, sys, tarfile, time
JOB_CMD = r"""__JOB_CMD__"""
W = "/kaggle/working"; REPO = W + "/repo"; OUT = W + "/out"
os.makedirs(REPO, exist_ok=True); os.makedirs(OUT, exist_ok=True)
src = glob.glob("/kaggle/input/**/code.tgz", recursive=True)
print("code archives:", src, flush=True)
with tarfile.open(src[0]) as t:
    t.extractall(REPO)
os.makedirs(REPO + "/results", exist_ok=True)
t0 = time.time()
rc = subprocess.call(JOB_CMD, shell=True, cwd=REPO)
print(f"[job] rc={rc} elapsed={time.time()-t0:.0f}s", flush=True)
subprocess.call(f"cp -r {REPO}/results {OUT}/ 2>/dev/null; cp -r {REPO}/reports {OUT}/ 2>/dev/null; true", shell=True)
