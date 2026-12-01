/**
 * Cynthia's Gauntlet — In-Browser Pyodide WebAssembly Simulation Bridge.
 * Allows full battle simulations, team validation, and 1,000-seed tournament runs
 * directly inside the browser on static hosting like GitHub Pages!
 */
window.PyEngine = (function () {
  let pyodideInstance = null;
  let initPromise = null;
  let statusListeners = [];

  function notifyStatus(status, detail) {
    statusListeners.forEach(fn => fn(status, detail));
  }

  function onStatusChange(fn) {
    statusListeners.push(fn);
  }

  async function init() {
    if (pyodideInstance) return pyodideInstance;
    if (initPromise) return initPromise;

    initPromise = (async () => {
      try {
        notifyStatus("loading", "Loading WebAssembly Python engine...");

        // 1. Dynamically load Pyodide CDN script if needed
        if (typeof loadPyodide === "undefined") {
          await new Promise((resolve, reject) => {
            const script = document.createElement("script");
            script.src = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js";
            script.onload = resolve;
            script.onerror = () => reject(new Error("Failed to load Pyodide from CDN"));
            document.head.appendChild(script);
          });
        }

        // 2. Initialize Pyodide runtime
        notifyStatus("initializing", "Initializing Python runtime...");
        const pyodide = await loadPyodide({
          indexURL: "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/"
        });

        // 3. Load engine source & data bundle
        notifyStatus("unpacking", "Loading Cynthia battle engine & datasets...");
        const res = await fetch("static/engine_bundle.json");
        if (!res.ok) {
          throw new Error(`Failed to fetch engine_bundle.json (HTTP ${res.status})`);
        }
        const bundle = await res.json();

        // 4. Create virtual directory structure and write files
        const dirs = ["/engine", "/config", "/variants", "/cynthia_data"];
        dirs.forEach(d => {
          try { pyodide.FS.mkdirTree(d); } catch (e) {}
        });

        for (const [relPath, content] of Object.entries(bundle)) {
          const absPath = "/" + relPath;
          const parentDir = absPath.substring(0, absPath.lastIndexOf("/"));
          try { pyodide.FS.mkdirTree(parentDir); } catch (e) {}
          pyodide.FS.writeFile(absPath, content, { encoding: "utf8" });
        }

        // 5. Initialize Python battle runner bridge
        notifyStatus("compiling", "Compiling simulation routines...");
        pyodide.runPython(`
import os, sys
os.chdir("/")  # engine loads cynthia_data/ via a relative path
sys.path.insert(0, "/")
import json
from engine.runner import run_battle, evaluate, parse_team, _get_data
from engine.validator import validate_team, calculate_team_cost
from engine.config import get_mechanics

_PARTICIPANT_POLICY = None

def py_validate(team_json_str):
    # Mirror ui/server.py POST /api/validate exactly
    payload = json.loads(team_json_str)
    team_input = payload.get("team") or payload if isinstance(payload, dict) else payload
    cap = get_mechanics().budget_cap
    try:
        data = _get_data()
        team = parse_team(team_input)
        is_legal, errors = validate_team(team, data=data)
        cost = calculate_team_cost(team, data=data)
        return json.dumps({
            "is_legal": is_legal,
            "errors": errors,
            "cost": cost,
            "budget_cap": cap,
        })
    except Exception as e:
        return json.dumps({"is_legal": False, "errors": [str(e)], "cost": 0, "budget_cap": cap})

def py_load_policy(source_str):
    """Load a participant choose_move in-process for browser use.

    Returns a JSON envelope {ok, errors}. The loaded callable is stored in
    _PARTICIPANT_POLICY. Note: in-browser there is no security boundary to
    protect (the user runs their own code in their own browser), so this
    performs the same AST scan as the server when available and then execs
    the source directly.
    """
    global _PARTICIPANT_POLICY
    _PARTICIPANT_POLICY = None
    try:
        from engine.policy import scan_policy_source
        violations = scan_policy_source(source_str)
        if violations:
            return json.dumps({"ok": False, "errors": violations})
    except Exception:
        pass  # scanner unavailable in this runtime; in-browser exec is not a security boundary
    ns = {"__name__": "participant_policy"}
    try:
        exec(compile(source_str, "participant_policy.py", "exec"), ns)
    except Exception as e:
        return json.dumps({"ok": False, "errors": [f"{type(e).__name__}: {e}"]})
    fn = ns.get("choose_move")
    if not callable(fn):
        return json.dumps({"ok": False, "errors": ["Missing top-level choose_move(state) function."]})
    _PARTICIPANT_POLICY = fn
    return json.dumps({"ok": True, "errors": []})

_POLICY_CACHE = {}

def _policy_for(payload):
    """Return (policy_fn, error) for the payload's policy_code (cached by source)."""
    global _PARTICIPANT_POLICY
    code = payload.get("policy_code")
    if not code or not str(code).strip():
        return None, None
    cached = _POLICY_CACHE.get(code)
    if cached is not None:
        return cached, None
    env = json.loads(py_load_policy(code))
    if not env.get("ok"):
        return None, "Policy rejected: " + "; ".join(env.get("errors", []))
    fn = _PARTICIPANT_POLICY
    _POLICY_CACHE[code] = fn
    return fn, None

def py_battle(payload_str):
    payload = json.loads(payload_str)
    team = payload.get("team", [])
    seed = payload.get("seed", 0)
    policy_fn, policy_err = _policy_for(payload)
    if policy_err:
        return json.dumps({"error": policy_err})
    res = run_battle(team, seed=seed, debug=True, variant="public", policy=policy_fn)
    return json.dumps(res)

def py_evaluate(payload_str):
    payload = json.loads(payload_str)
    team = payload.get("team", [])
    seeds = payload.get("seeds")
    if not seeds:
        seeds = list(range(1000))
    policy_fn, policy_err = _policy_for(payload)
    if policy_err:
        return json.dumps({"error": policy_err})
    res = evaluate(team, seeds=seeds, variant="public", policy=policy_fn)
    return json.dumps(res)
`);

        pyodideInstance = pyodide;
        notifyStatus("ready", "WebAssembly Battle Engine Ready");
        return pyodide;
      } catch (err) {
        console.warn("[PyEngine] WebAssembly engine init failed:", err);
        notifyStatus("error", err.message);
        throw err;
      }
    })();

    return initPromise;
  }

  async function validate(team) {
    const py = await init();
    const resultJson = py.globals.get("py_validate")(JSON.stringify(team));
    return JSON.parse(resultJson);
  }

  async function battle(team, seed, policyCode = null) {
    const py = await init();
    const payload = JSON.stringify({ team, seed, policy_code: policyCode });
    const resultJson = py.globals.get("py_battle")(payload);
    return JSON.parse(resultJson);
  }

  async function evaluateChunk(team, seeds, policyCode = null) {
    const py = await init();
    const payload = JSON.stringify({ team, seeds, policy_code: policyCode });
    const resultJson = py.globals.get("py_evaluate")(payload);
    return JSON.parse(resultJson);
  }

  async function evaluate(team, seeds, policyCode = null) {
    return evaluateChunk(team, seeds, policyCode);
  }

  return {
    init,
    validate,
    battle,
    evaluate,
    evaluateChunk,
    onStatusChange,
    isReady: () => !!pyodideInstance,
  };
})();
