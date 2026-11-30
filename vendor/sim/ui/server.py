"""Local HTTP server for Cynthia's Gauntlet practice simulator.

Runs using standard library http.server only. No external dependencies.
Endpoints:
- POST /api/validate : Validate a team.json payload
- POST /api/battle   : Run a single battle and return replay log
- POST /api/evaluate : Run evaluation across multiple seeds (default 100)
- GET  /sprites/...  : Serve front/back and frame1/frame2 Pokémon sprites with fallbacks
- GET  /static/...   : Serve static CSS, JS, and font assets
- GET  /             : Serve UI index.html
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import threading
import time
import uuid
from http import HTTPStatus
from http.server import HTTPServer, ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
os.chdir(ROOT_DIR)
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.config import get_mechanics
from engine.data import load_all
from engine.runner import evaluate, parse_team, run_battle
from engine.validator import calculate_team_cost, validate_team

UI_DIR = ROOT_DIR / "ui"
STATIC_DIR = UI_DIR / "static"

# Sprite directory hierarchy (Platinum -> HGSS -> Diamond/Pearl)
SPRITE_DIRS = [
    ROOT_DIR / "pokemon" / "main-sprites" / "platinum",
    ROOT_DIR / "pokemon" / "main-sprites" / "heartgold-soulsilver",
    ROOT_DIR / "pokemon" / "main-sprites" / "diamond-pearl",
]

# Ensure MIME types
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("image/png", ".png")
mimetypes.add_type("image/svg+xml", ".svg")

# Preload data
_DATA = load_all()

# Whitelists and helpers for Pokedex API
VALID_TYPES = {
    "",
    "all",
    "normal",
    "fire",
    "water",
    "grass",
    "electric",
    "ice",
    "fighting",
    "poison",
    "ground",
    "flying",
    "psychic",
    "bug",
    "rock",
    "ghost",
    "dragon",
    "steel",
    "dark",
}
VALID_GENS = {"", "all", "1", "2", "3", "4"}


def get_gen(pokemon_id: int) -> int:
    if pokemon_id <= 151:
        return 1
    elif pokemon_id <= 251:
        return 2
    elif pokemon_id <= 386:
        return 3
    else:
        return 4


def get_move_sort_power(m: Any) -> int:
    if m.power is not None:
        return m.power
    if m.effect_category == "ohko":
        return 200
    if m.identifier in ("seismic-toss", "night-shade", "super-fang"):
        return 50
    if m.identifier == "dragon-rage":
        return 40
    if m.identifier == "sonic-boom":
        return 20
    return 0


def get_power_display(m: Any) -> Any:
    if m.power is not None:
        return m.power
    if m.effect_category == "ohko":
        return "OHKO"
    if m.identifier in ("seismic-toss", "night-shade"):
        return "50"
    if m.identifier == "dragon-rage":
        return "40"
    if m.identifier == "sonic-boom":
        return "20"
    if m.identifier == "super-fang":
        return "50%"
    return None


def compute_eligible_pokemon(data: Any) -> list[dict[str, Any]]:
    eligible = []
    for pkmn in data.pokemon.values():
        if not pkmn.is_default_form:
            continue
        if pkmn.is_legendary or pkmn.is_mythical:
            continue
        learnable = data.learnsets.get(pkmn.identifier, set())
        supported_moves = [m for m in learnable if data.is_move_supported(m)]
        if len(supported_moves) < 4:
            continue

        gen = get_gen(pkmn.pokemon_id)
        cost = data.costs.get(pkmn.identifier, pkmn.cost)
        stats = {
            "hp": pkmn.hp,
            "atk": pkmn.attack,
            "def": pkmn.defense,
            "spa": pkmn.sp_atk,
            "spd": pkmn.sp_def,
            "spe": pkmn.speed,
        }
        eligible.append({
            "id": pkmn.pokemon_id,
            "identifier": pkmn.identifier,
            "name": pkmn.name,
            "gen": gen,
            "types": list(pkmn.types),
            "base_stats": stats,
            "stats": stats,
            "cost": cost,
            "supported_move_count": len(supported_moves),
        })

    eligible.sort(key=lambda p: p["id"])
    return eligible


_ELIGIBLE_POKEMON = compute_eligible_pokemon(_DATA)


class SimulatorRequestHandler(SimpleHTTPRequestHandler):
    """Custom request handler supporting API endpoints and static files."""

    def _send_json(self, data: Any, status: int = 200) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self) -> None:
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        path = self.path.split("?")[0]

        # Async evaluation job status (progress polling)
        if path == "/api/evaluate_status":
            from urllib.parse import parse_qs
            qs = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            job_id = (qs.get("job") or [""])[0]
            with _EVAL_JOBS_LOCK:
                job = _EVAL_JOBS.get(job_id)
                if job is None:
                    self._send_json({"error": "unknown_job"}, status=404)
                    return
                state = dict(job)
            if state["status"] == "done":
                state["result"] = _merge_eval_chunks(state.get("per_seed", []), state.get("variant", "public"))
                state.pop("per_seed", None)
            elif state["status"] == "running" and state.get("per_seed"):
                # progressive partial summary
                state["partial"] = _merge_eval_chunks(state.get("per_seed", []), state.get("variant", "public"))
                partial = state["partial"]
                state.pop("per_seed", None)
                partial.pop("per_seed", None)
            self._send_json(state)
            return

        # Root and HTML pages
        if path in ("/", "/index.html"):
            index_path = UI_DIR / "index.html"
            if index_path.is_file():
                content = index_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return

        if path == "/arena_preview.html":
            preview_path = UI_DIR / "arena_preview.html"
            if preview_path.is_file():
                content = preview_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return

        # Static assets (/static/...)
        if path.startswith("/static/"):
            rel_path = path[len("/static/"):]
            file_path = STATIC_DIR / rel_path
            if file_path.is_file():
                mime, _ = mimetypes.guess_type(str(file_path))
                if not mime:
                    mime = "application/octet-stream"
                content = file_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(content)))
                if rel_path.startswith("fonts/") or file_path.suffix in [".woff", ".woff2", ".ttf", ".otf", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico"]:
                    self.send_header("Cache-Control", "public, max-age=86400")
                elif file_path.suffix in [".js", ".css"]:
                    self.send_header("Cache-Control", "public, max-age=60")
                else:
                    self.send_header("Cache-Control", "public, max-age=60")
                self.end_headers()
                self.wfile.write(content)
                return
            else:
                self.send_error(404, f"Static asset not found: {rel_path}")
                return

        # Sprites with multi-generation and frame fallback (/sprites/...)
        if path.startswith("/sprites/"):
            subpath = path[len("/sprites/"):].lstrip("/")
            # Attempt to find sprite in Platinum -> HGSS -> Diamond/Pearl
            found_path = None
            for base_dir in SPRITE_DIRS:
                candidate = base_dir / subpath
                if candidate.is_file():
                    found_path = candidate
                    break

            # If not found and was a frame2 request, fallback to frame1
            if not found_path and "frame2/" in subpath:
                subpath_f1 = subpath.replace("frame2/", "")
                for base_dir in SPRITE_DIRS:
                    candidate = base_dir / subpath_f1
                    if candidate.is_file():
                        found_path = candidate
                        break

            if found_path and found_path.is_file():
                content = found_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(content)
                return
            else:
                self.send_error(404, f"Sprite not found: {subpath}")
                return

        # Export Evaluate CSV (/api/export/evaluate.csv)
        if path == "/api/export/evaluate.csv" or path.startswith("/api/export/evaluate.csv"):
            import csv
            import io
            from urllib.parse import parse_qs, urlparse
            query = parse_qs(urlparse(self.path).query)
            try:
                start_seed = int(query.get("start", [0])[0])
            except (ValueError, TypeError):
                start_seed = 0
            try:
                count = int(query.get("count", [1000])[0])
            except (ValueError, TypeError):
                count = 1000

            team_file = ROOT_DIR / "config" / "team.json"
            if team_file.is_file():
                with open(team_file, "r", encoding="utf-8") as f:
                    team_data = json.load(f)
            else:
                team_data = [
                    {"species": "hariyama", "moves": ["close-combat", "earthquake", "iron-head", "strength"]},
                    {"species": "kadabra", "moves": ["psychic", "energy-ball", "shadow-ball", "signal-beam"]},
                    {"species": "sealeo", "moves": ["ice-beam", "surf", "earthquake", "signal-beam"]},
                    {"species": "plusle", "moves": ["thunderbolt", "signal-beam", "iron-tail", "headbutt"]},
                    {"species": "murkrow", "moves": ["drill-peck", "dark-pulse", "psychic", "heat-wave"]},
                    {"species": "primeape", "moves": ["close-combat", "earthquake", "gunk-shot", "overheat"]},
                ]
            eval_res = evaluate(team_data, seeds=range(start_seed, start_seed + count), variant="public")
            out = io.StringIO()
            writer = csv.writer(out)
            writer.writerow(["Seed", "Result", "Turns", "Winner", "Player_First_Faint", "Cynthia_First_Faint", "Player_Survivors_HP", "End_Reason"])
            for row in eval_res.get("per_seed", []):
                surv = row.get("survivors_hp", {}).get("a", {}) if row.get("survivors_hp") else {}
                surv_str = "; ".join(f"{sp}:{hp}" for sp, hp in surv.items())
                writer.writerow([
                    row.get("seed"),
                    row.get("result"),
                    row.get("turns"),
                    row.get("winner"),
                    row.get("first_faint_a") or "None",
                    row.get("first_faint_b") or "None",
                    surv_str or "None",
                    row.get("end_reason"),
                ])
            csv_bytes = out.getvalue().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="evaluate_{count}_seeds.csv"')
            self.send_header("Content-Length", str(len(csv_bytes)))
            self.end_headers()
            self.wfile.write(csv_bytes)
            return

        # Export Battle JSON (/api/export/battle.json?seed=N)
        if path == "/api/export/battle.json":
            from urllib.parse import parse_qs, urlparse
            query = parse_qs(urlparse(self.path).query)
            seed = int(query.get("seed", [42])[0])
            variant = query.get("variant", ["public"])[0]

            team_file = ROOT_DIR / "config" / "team.json"
            if team_file.is_file():
                with open(team_file, "r", encoding="utf-8") as f:
                    team_data = json.load(f)
            else:
                team_data = [
                    {"species": "hariyama", "moves": ["close-combat", "earthquake", "iron-head", "strength"]},
                    {"species": "kadabra", "moves": ["psychic", "energy-ball", "shadow-ball", "signal-beam"]},
                    {"species": "sealeo", "moves": ["ice-beam", "surf", "earthquake", "signal-beam"]},
                    {"species": "plusle", "moves": ["thunderbolt", "signal-beam", "iron-tail", "headbutt"]},
                    {"species": "murkrow", "moves": ["drill-peck", "dark-pulse", "psychic", "heat-wave"]},
                    {"species": "primeape", "moves": ["close-combat", "earthquake", "gunk-shot", "overheat"]},
                ]

            battle_res = run_battle(team_data, seed=seed, variant=variant, debug=True)
            json_bytes = json.dumps(battle_res, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="battle_seed_{seed}.json"')
            self.send_header("Content-Length", str(len(json_bytes)))
            self.end_headers()
            self.wfile.write(json_bytes)
            return

        # Pokedex API (/api/pokedex)
        if path == "/api/pokedex":
            from urllib.parse import parse_qs, urlparse
            query = parse_qs(urlparse(self.path).query)

            # Validate offset
            offset_raw = query.get("offset", ["0"])[0]
            try:
                offset = int(offset_raw)
                if offset < 0:
                    self._send_json({"error": "offset must be a non-negative integer"}, status=400)
                    return
            except ValueError:
                self._send_json({"error": "offset must be an integer"}, status=400)
                return

            # Validate limit
            limit_raw = query.get("limit", ["40"])[0]
            try:
                limit = int(limit_raw)
                if limit <= 0:
                    self._send_json({"error": "limit must be a positive integer"}, status=400)
                    return
                if limit > 100:
                    limit = 100
            except ValueError:
                self._send_json({"error": "limit must be an integer"}, status=400)
                return

            # Validate q
            q = query.get("q", [""])[0]
            if len(q) > 30:
                self._send_json({"error": "q must be at most 30 characters"}, status=400)
                return
            q_clean = q.strip().lower()

            # Validate type
            type_param = query.get("type", [""])[0].strip().lower()
            if type_param not in VALID_TYPES:
                self._send_json({"error": f"Invalid type parameter: {type_param}"}, status=400)
                return

            # Validate gen
            gen_param = query.get("gen", [""])[0].strip().lower()
            if gen_param not in VALID_GENS:
                self._send_json({"error": f"Invalid gen parameter: {gen_param}"}, status=400)
                return

            # Filter
            filtered = _ELIGIBLE_POKEMON
            if q_clean:
                filtered = [p for p in filtered if q_clean in p["identifier"] or q_clean in p["name"].lower()]
            if type_param and type_param != "all":
                filtered = [p for p in filtered if type_param in p["types"]]
            if gen_param and gen_param != "all":
                gen_int = int(gen_param)
                filtered = [p for p in filtered if p["gen"] == gen_int]

            total = len(filtered)
            items = filtered[offset : offset + limit]
            next_offset = (offset + limit) if (offset + limit) < total else None

            self._send_json({
                "pokemon": items,
                "results": items,
                "items": items,
                "total": total,
                "offset": offset,
                "limit": limit,
                "next_offset": next_offset,
            })
            return

        # Pokedex Pokémon Moves API (/api/pokedex/<identifier>/moves)
        if path.startswith("/api/pokedex/") and path.endswith("/moves"):
            parts = [p for p in path.strip("/").split("/") if p]
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "pokedex" and parts[3] == "moves":
                identifier = parts[2].strip().lower()
                if identifier not in _DATA.pokemon:
                    self._send_json({"error": "Unknown Pokémon"}, status=404)
                    return

                legal_moves = _DATA.learnsets.get(identifier, set())
                supp_moves = [
                    _DATA.moves[m]
                    for m in legal_moves
                    if _DATA.is_move_supported(m) and m in _DATA.moves
                ]
                supp_moves.sort(key=lambda m: (-get_move_sort_power(m), m.name.lower()))

                moves_data = [
                    {
                        "identifier": m.identifier,
                        "name": m.name,
                        "type": m.type,
                        "category": m.category,
                        "power": get_power_display(m),
                        "accuracy": m.accuracy,
                        "pp": m.pp,
                        "priority": m.priority,
                    }
                    for m in supp_moves
                ]
                self._send_json(moves_data)
                return

        # Fallback to default static file handler
        super().do_GET()

    def do_POST(self) -> None:
        content_len = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_len).decode("utf-8")
        try:
            req_data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON payload"}, status=400)
            return

        path = self.path.split("?")[0]

        if path == "/api/validate":
            team_input = req_data.get("team") or req_data
            cap = get_mechanics().budget_cap
            try:
                team = parse_team(team_input)
                is_legal, errors = validate_team(team, data=_DATA)
                cost = calculate_team_cost(team, data=_DATA)
                if not is_legal:
                    print(f"[/api/validate NOT LEGAL] errors: {errors}, cost: {cost}/{cap}", flush=True)
                self._send_json({
                    "is_legal": is_legal,
                    "errors": errors,
                    "cost": cost,
                    "budget_cap": cap,
                })
            except Exception as e:
                print(f"[/api/validate EXCEPTION] {e}", flush=True)
                self._send_json({"is_legal": False, "errors": [str(e)], "cost": 0, "budget_cap": cap})
            return

        elif path == "/api/check_policy":
            policy_code = req_data.get("policy_code")
            if not policy_code or not str(policy_code).strip():
                self._send_json({"error": "Missing 'policy_code'"}, status=400)
                return
            from engine.policy import check_policy_source
            try:
                res = check_policy_source(str(policy_code), sandbox=True)
                self._send_json(res)
            except Exception as e:
                self._send_json({"valid": False, "errors": [f"Check failed: {e}"]}, status=500)
            return

        elif path == "/api/battle":
            team_input = req_data.get("team")
            if team_input is None:
                default_team_path = ROOT_DIR / "examples" / "team_example.json"
                if default_team_path.exists():
                    with open(default_team_path, "r", encoding="utf-8") as f:
                        team_input = json.load(f)
            seed = int(req_data.get("seed", 42))
            raw_variant = req_data.get("variant")

            # Optional participant policy (Python source string)
            policy_fn = None
            policy_code = req_data.get("policy_code")
            if policy_code:
                from engine.policy import load_policy_from_source
                try:
                    policy_fn = load_policy_from_source(str(policy_code), sandbox=True)
                except (ValueError, AttributeError) as exc:
                    self._send_json({"error": f"Policy rejected: {exc}"}, status=400)
                    return

            if policy_fn is not None and (raw_variant is None or str(raw_variant) == "public"):
                variant = "policy"
            else:
                variant = str(raw_variant or "public")

            try:
                res = run_battle(team_input, seed=seed, variant=variant, policy=policy_fn, debug=True)
                if isinstance(res, dict) and res.get("error"):
                    print(f"[/api/battle ERROR] {res.get('error')}: {res.get('errors')}", flush=True)
                self._send_json(res)
            except Exception as e:
                import traceback
                traceback.print_exc()
                self._send_json({"error": str(e)}, status=500)
            finally:
                if policy_fn is not None and hasattr(policy_fn, "close"):
                    policy_fn.close()
            return

        elif path == "/api/evaluate":
            team_input = req_data.get("team")
            if team_input is None:
                default_team_path = ROOT_DIR / "examples" / "team_example.json"
                if default_team_path.exists():
                    with open(default_team_path, "r", encoding="utf-8") as f:
                        team_input = json.load(f)
            seeds = req_data.get("seeds")
            if seeds is None:
                seeds = list(range(1000))
            elif isinstance(seeds, list):
                seeds = [int(s) for s in seeds]
            elif isinstance(seeds, int):
                seeds = list(range(seeds))
            raw_variant = req_data.get("variant")

            # Optional participant policy (Python source string)
            policy_fn = None
            policy_code = req_data.get("policy_code")
            if policy_code:
                from engine.policy import load_policy_from_source
                try:
                    policy_fn = load_policy_from_source(str(policy_code), sandbox=True)
                except (ValueError, AttributeError) as exc:
                    self._send_json({"error": f"Policy rejected: {exc}"}, status=400)
                    return

            if policy_fn is not None and (raw_variant is None or str(raw_variant) == "public"):
                variant = "policy"
            else:
                variant = str(raw_variant or "public")

            try:
                use_async = bool(req_data.get("async"))
                if use_async:
                    job_id = uuid.uuid4().hex[:12]
                    with _EVAL_JOBS_LOCK:
                        # keep only the 4 most recent jobs
                        for old in sorted(_EVAL_JOBS.keys())[:-4]:
                            if _EVAL_JOBS[old].get("status") in ("done", "error"):
                                _EVAL_JOBS.pop(old, None)
                        _EVAL_JOBS[job_id] = {
                            "status": "running", "completed": 0, "total": len(seeds),
                            "per_seed": [], "started": time.time(), "variant": variant,
                        }
                    worker = threading.Thread(
                        target=_run_eval_job,
                        args=(job_id, team_input, seeds, variant, str(policy_code) if policy_code else None),
                        daemon=True,
                    )
                    worker.start()
                    self._send_json({"job_id": job_id, "total": len(seeds), "async": True})
                    return

                use_parallel = len(seeds) >= 200 and req_data.get("parallel", True)
                if use_parallel:
                    # Validate first so an illegal team returns a clean error
                    try:
                        parsed_team = parse_team(team_input)
                        is_legal, errors = validate_team(parsed_team, data=_DATA)
                        if not is_legal:
                            self._send_json({"error": "illegal_team", "is_legal": False, "errors": errors})
                            return
                    except Exception as e:
                        self._send_json({"error": f"illegal_team: {e}", "is_legal": False, "errors": [str(e)]})
                        return
                    from concurrent.futures import ProcessPoolExecutor
                    import math as _math
                    n_workers = min(8, os.cpu_count() or 2, max(1, _math.ceil(len(seeds) / 50)))
                    chunk_size = _math.ceil(len(seeds) / n_workers)
                    chunks = [(team_input, seeds[i:i + chunk_size], variant, str(policy_code) if policy_code else None)
                              for i in range(0, len(seeds), chunk_size)]
                    with ProcessPoolExecutor(max_workers=n_workers) as pool:
                        chunk_results = list(pool.map(_evaluate_chunk, chunks))
                        per_seed_all = [r for chunk in chunk_results for r in chunk]
                    res = _merge_eval_chunks(per_seed_all, variant)
                else:
                    res = evaluate(team_input, seeds=seeds, variant=variant, policy=policy_fn)
                    if isinstance(res, dict) and "variant" not in res:
                        res["variant"] = variant
                self._send_json(res)
            except Exception as e:
                import traceback
                traceback.print_exc()
                self._send_json({"error": str(e)}, status=500)
            finally:
                if policy_fn is not None and hasattr(policy_fn, "close"):
                    policy_fn.close()
            return

        self.send_error(404, "Unknown endpoint")


# Async evaluation jobs (job_id -> state dict), guarded by a lock
_EVAL_JOBS: Dict[str, Dict[str, Any]] = {}
_EVAL_JOBS_LOCK = threading.Lock()


def _run_eval_job(job_id: str, team_input: Any, seeds: list, variant: str, policy_code: Optional[str]) -> None:
    """Background thread for async evaluation: runs seed chunks in a process pool."""
    import math as _math
    from concurrent.futures import ProcessPoolExecutor, as_completed
    try:
        # Validate team up-front
        parsed_team = parse_team(team_input)
        is_legal, errors = validate_team(parsed_team, data=_DATA)
        if not is_legal:
            with _EVAL_JOBS_LOCK:
                _EVAL_JOBS[job_id]["status"] = "error"
                _EVAL_JOBS[job_id]["error"] = "illegal_team"
                _EVAL_JOBS[job_id]["errors"] = errors
            return

        n_workers = min(8, os.cpu_count() or 2, max(1, _math.ceil(len(seeds) / 50)))
        chunk_size = _math.ceil(len(seeds) / n_workers)
        chunks = [(team_input, seeds[i:i + chunk_size], variant, policy_code)
                  for i in range(0, len(seeds), chunk_size)]
        per_seed: list = []
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            futures = {pool.submit(_evaluate_chunk, c): len(c[1]) for c in chunks}
            for fut in as_completed(futures):
                chunk_rows = fut.result()
                with _EVAL_JOBS_LOCK:
                    per_seed.extend(chunk_rows)
                    _EVAL_JOBS[job_id]["completed"] = min(len(per_seed), len(seeds))
                    _EVAL_JOBS[job_id]["per_seed"] = per_seed
        with _EVAL_JOBS_LOCK:
            _EVAL_JOBS[job_id]["status"] = "done"
            _EVAL_JOBS[job_id]["per_seed"] = per_seed
    except Exception as e:
        with _EVAL_JOBS_LOCK:
            _EVAL_JOBS[job_id]["status"] = "error"
            _EVAL_JOBS[job_id]["error"] = str(e)


def _evaluate_chunk(args: tuple) -> list:
    """Worker for parallel /api/evaluate: run one chunk of seeds, return per_seed list.

    Module-level so it is picklable under the Windows 'spawn' start method.
    """
    team_input, seeds, variant, policy_code = args
    from engine.runner import evaluate
    from engine.policy import load_policy_from_source

    policy_fn = None
    if policy_code:
        try:
            policy_fn = load_policy_from_source(str(policy_code), sandbox=True)
        except (ValueError, AttributeError):
            policy_fn = None
    try:
        res = evaluate(team_input, seeds=seeds, variant=variant, policy=policy_fn)
        return res.get("per_seed", [])
    finally:
        if policy_fn is not None and hasattr(policy_fn, "close"):
            policy_fn.close()


def _merge_eval_chunks(per_seed: list, variant: str) -> Dict[str, Any]:
    """Combine per-seed results from worker chunks into the evaluate() response shape."""
    from collections import Counter
    per_seed = sorted(per_seed, key=lambda r: r.get("seed", 0))
    wins_turns = [r["turns"] for r in per_seed if r.get("result") == "win"]
    losses = [r["seed"] for r in per_seed if r.get("result") != "win"]
    total = len(per_seed)
    faints_a = [r.get("first_faint_a") for r in per_seed if r.get("first_faint_a")]
    first_faint_a_summary = None
    if faints_a:
        common_sp, count = Counter(faints_a).most_common(1)[0]
        first_faint_a_summary = {"species": common_sp, "count": count, "percent": round(count / total * 100.0, 1) if total else 0.0}
    return {
        "win_rate": round((len(wins_turns) / total * 100.0) if total else 0.0, 3),
        "total_battles": total,
        "wins": len(wins_turns),
        "losses": losses,
        "avg_turns_in_wins": round((sum(wins_turns) / len(wins_turns)) if wins_turns else 0.0, 2),
        "per_seed": per_seed,
        "first_faint_a_summary": first_faint_a_summary,
        "variant": variant,
    }


def run_server(port: int = 8000) -> None:
    # Cloud deployment (Render et al.): honor $PORT and bind all interfaces
    env_port = os.environ.get("PORT")
    if env_port:
        try:
            port = int(env_port)
        except ValueError:
            pass
    host = os.environ.get("HOST", "0.0.0.0")
    server_address = (host, port)
    httpd = ThreadingHTTPServer(server_address, SimulatorRequestHandler)
    print(f"Cynthia's Gauntlet Simulator UI running at: http://{host}:{port}/", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
        httpd.server_close()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    run_server(port)
