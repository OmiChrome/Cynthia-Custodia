"""Policy loader and subprocess sandbox for Cynthia's Gauntlet.

Participants may submit a ``policy.py`` file containing:

    def choose_move(state: dict) -> dict:
        # state  — the observation dict from Battle.observation()
        # return {"action": "move",   "index": 0..3}
        #     or {"action": "switch", "index": 0..5}

This module handles:
- AST-based static scanning for forbidden imports, builtins, and attributes
- Loading a policy callable (in-process or isolated subprocess-sandboxed)
- Graceful fallback to the baseline policy on crash / timeout / illegal action
- Dry-run CLI validation (``python -m engine.policy --check policy.py``)

Subprocess protocol (one line JSON in, one line JSON out per turn):
  stdin  <- json.dumps(observation) + "\\n"
  stdout -> json.dumps({"ok": True, "action": ...} | {"ok": False, "reason": ...}) + "\\n"
"""

from __future__ import annotations

import ast
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from engine.baseline_policy import choose_move as baseline_choose_move

# ---------------------------------------------------------------------------
# Forbidden patterns (AST-level scan)
# ---------------------------------------------------------------------------

_FORBIDDEN_MODULES: Set[str] = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "requests",
    "urllib",
    "http",
    "ftplib",
    "smtplib",
    "multiprocessing",
    "threading",
    "_thread",
    "concurrent",
    "asyncio",
    "importlib",
    "ctypes",
    "cffi",
    "pickle",
    "marshal",
    "shelve",
    "pathlib",
    "shutil",
    "io",
    "tempfile",
    "glob",
    "builtins",
    "inspect",
    "traceback",
    "gc",
    "types",
    "code",
    "codeop",
    "pty",
    "signal",
    "fcntl",
    "mmap",
    "sqlite3",
    "ssl",
    "webbrowser",
    "socketserver",
    "xmlrpc",
    "platform",
    "getpass",
    "runpy",
    "pkgutil",
    "zipimport",
    "venv",
    "ensurepip",
}

_FORBIDDEN_NAMES: Set[str] = {
    "open",
    "eval",
    "exec",
    "compile",
    "__import__",
    "globals",
    "locals",
    "vars",
    "dir",
    "getattr",
    "setattr",
    "delattr",
    "breakpoint",
    "input",
    "__builtins__",
}

_FORBIDDEN_ATTRS: Set[str] = {
    "__builtins__",
    "__subclasses__",
    "__globals__",
    "__code__",
    "__closure__",
    "__import__",
    "__loader__",
    "__spec__",
    "__dict__",
    "__mro__",
    "__bases__",
    "system",
    "popen",
}

# Per-turn timeout in seconds (sandbox mode)
_TURN_TIMEOUT: float = 1.0

# Maximum cumulative wall-clock seconds a sandboxed policy process may spend
_MAX_TOTAL_TIMEOUT: float = 600.0


# ---------------------------------------------------------------------------
# AST Source Scanning
# ---------------------------------------------------------------------------

def scan_policy_source(source: str) -> List[str]:
    """Return a list of violation messages found in *source* via AST inspection.

    Returns an empty list when the source is clean.
    """
    violations: List[str] = []
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"Syntax error at line {exc.lineno}: {exc.msg}"]

    seen: Set[str] = set()

    def _add(msg: str) -> None:
        if msg not in seen:
            seen.add(msg)
            violations.append(msg)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _FORBIDDEN_MODULES:
                    _add(f"Forbidden import: '{alias.name}'")
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".")[0]
                if root in _FORBIDDEN_MODULES:
                    _add(f"Forbidden import from: '{node.module}'")
            elif node.level and node.level > 0:
                _add("Forbidden relative import")
        elif isinstance(node, ast.Name):
            if node.id in _FORBIDDEN_NAMES:
                _add(f"Forbidden builtin/name: '{node.id}'")
        elif isinstance(node, ast.Attribute):
            if node.attr in _FORBIDDEN_ATTRS:
                _add(f"Forbidden attribute access: '.{node.attr}'")

    return violations


def _has_choose_move_ast(source: str) -> bool:
    """Return True if *source* defines a top-level ``choose_move`` function."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    return any(
        isinstance(node, ast.FunctionDef) and node.name == "choose_move"
        for node in tree.body
    )


# ---------------------------------------------------------------------------
# In-process policy (development / local testing)
# ---------------------------------------------------------------------------

class _InProcessPolicy:
    """Wraps a directly imported ``choose_move`` callable with fallback tracking."""

    def __init__(self, policy_path: Path, cleanup_path: Optional[Path] = None) -> None:
        self._policy_path = policy_path
        self._cleanup_path = cleanup_path
        self.last_fallback_reason: Optional[str] = None

        spec = importlib.util.spec_from_file_location("_participant_policy", policy_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load policy module from '{policy_path}'.")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        if not hasattr(module, "choose_move") or not callable(module.choose_move):
            raise AttributeError(f"Policy file '{policy_path}' has no callable 'choose_move' function.")

        self._user_fn = module.choose_move

    def __call__(self, obs: Dict[str, Any]) -> Dict[str, Any]:
        self.last_fallback_reason = None
        try:
            result = self._user_fn(obs)
            if not isinstance(result, dict):
                self.last_fallback_reason = f"invalid_return: expected dict, got {type(result).__name__}"
                return baseline_choose_move(obs)
            return result
        except Exception as exc:
            self.last_fallback_reason = f"exception: {type(exc).__name__}: {exc}"
            return baseline_choose_move(obs)

    def close(self) -> None:
        if self._cleanup_path is not None:
            try:
                self._cleanup_path.unlink(missing_ok=True)
            except Exception:
                pass
            self._cleanup_path = None

    def __del__(self) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Subprocess-sandboxed policy
# ---------------------------------------------------------------------------

class _SubprocessPolicy:
    """Wraps a participant policy running in an isolated child process.

    The child process reads JSON observations from stdin and writes JSON
    envelopes ``{"ok": True, "action": ...}`` or ``{"ok": False, "reason": ...}``
    to stdout, one line per turn.  A fresh process is spawned on the first call
    and reused across turns.  If it crashes, times out, or fails to return a
    dict, the baseline policy is used for that turn and the process restarts.
    """

    _HARNESS = """\
import json as _json
import sys as _sys

def _run_policy_loop():
    for _line in _sys.stdin:
        _line = _line.strip()
        if not _line:
            continue
        try:
            _obs = _json.loads(_line)
            _act = choose_move(_obs)
            if not isinstance(_act, dict):
                _payload = {"ok": False, "reason": "invalid_return: expected dict"}
            else:
                _payload = {"ok": True, "action": _act}
        except Exception as _exc:
            _payload = {"ok": False, "reason": f"exception: {type(_exc).__name__}: {_exc}"}
        print(_json.dumps(_payload), flush=True)

"""

    def __init__(
        self,
        policy_path: Path,
        timeout: float = _TURN_TIMEOUT,
        max_total_timeout: float = _MAX_TOTAL_TIMEOUT,
        cleanup_path: Optional[Path] = None,
    ) -> None:
        self._policy_path = policy_path
        self._timeout = timeout
        self._max_total_timeout = max_total_timeout
        self._cleanup_path = cleanup_path
        self._proc: Optional[subprocess.Popen[str]] = None
        self._total_elapsed: float = 0.0
        self.last_fallback_reason: Optional[str] = None

    def _spawn(self) -> None:
        """Start (or restart) the isolated child process."""
        self._kill_proc()
        source = self._policy_path.read_text(encoding="utf-8")
        combined = self._HARNESS + source + "\n\n_run_policy_loop()\n"

        self._proc = subprocess.Popen(
            [sys.executable, "-I", "-c", combined],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd=tempfile.gettempdir(),
            text=True,
            bufsize=1,
        )

    def _close_pipes(self) -> None:
        if self._proc is not None:
            for pipe in (self._proc.stdin, self._proc.stdout):
                if pipe is not None:
                    try:
                        pipe.close()
                    except Exception:
                        pass

    def _kill_proc(self) -> None:
        if self._proc is not None:
            try:
                self._proc.kill()
                self._proc.wait(timeout=2)
            except Exception:
                pass
            self._close_pipes()
            self._proc = None

    def __call__(self, obs: Dict[str, Any]) -> Dict[str, Any]:
        """Send *obs* to the child process and return its action (or fallback)."""
        self.last_fallback_reason = None

        if self._total_elapsed >= self._max_total_timeout:
            self.last_fallback_reason = "total_timeout"
            self._kill_proc()
            return baseline_choose_move(obs)

        if self._proc is None or self._proc.poll() is not None:
            try:
                self._spawn()
            except Exception as exc:
                self.last_fallback_reason = f"spawn_error: {exc}"
                return baseline_choose_move(obs)

        t0 = time.monotonic()
        try:
            line_in = json.dumps(obs) + "\n"
            self._proc.stdin.write(line_in)  # type: ignore[union-attr]
            self._proc.stdin.flush()          # type: ignore[union-attr]

            result_holder: List[Optional[str]] = [None]

            def _read() -> None:
                try:
                    result_holder[0] = self._proc.stdout.readline()  # type: ignore[union-attr]
                except Exception:
                    result_holder[0] = None

            reader = threading.Thread(target=_read, daemon=True)
            reader.start()
            reader.join(self._timeout)
            self._total_elapsed += time.monotonic() - t0

            if reader.is_alive():
                self.last_fallback_reason = "timeout"
                self._kill_proc()
                return baseline_choose_move(obs)

            line_out = result_holder[0]
            if line_out is None or not line_out.strip():
                self.last_fallback_reason = "eof_or_crash"
                self._kill_proc()
                return baseline_choose_move(obs)

            envelope = json.loads(line_out.strip())
            if not isinstance(envelope, dict) or not envelope.get("ok"):
                self.last_fallback_reason = (
                    envelope.get("reason", "policy_error")
                    if isinstance(envelope, dict)
                    else "invalid_envelope"
                )
                return baseline_choose_move(obs)

            action = envelope.get("action")
            if not isinstance(action, dict):
                self.last_fallback_reason = "invalid_return: expected dict"
                return baseline_choose_move(obs)

            return action

        except Exception as exc:
            self._total_elapsed += time.monotonic() - t0
            self.last_fallback_reason = f"ipc_error: {exc}"
            self._kill_proc()
            return baseline_choose_move(obs)

    def close(self) -> None:
        """Terminate the child process and remove any temporary source file."""
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                self._kill_proc()
            if self._proc is not None:
                self._close_pipes()
                self._proc = None

        if self._cleanup_path is not None:
            try:
                self._cleanup_path.unlink(missing_ok=True)
            except Exception:
                pass
            self._cleanup_path = None

    def __del__(self) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_policy_callable(
    policy_path: Optional[Path],
    sandbox: bool = True,
) -> Callable[[Dict[str, Any]], Dict[str, Any]]:
    """Return a ``choose_move(obs) -> action`` callable."""
    if policy_path is None:
        return baseline_choose_move

    policy_path = Path(policy_path)
    if not policy_path.is_file():
        raise FileNotFoundError(f"Policy file not found: {policy_path}")

    source = policy_path.read_text(encoding="utf-8")
    violations = scan_policy_source(source)
    if violations:
        raise ValueError(
            "Policy rejected — forbidden patterns found:\n" + "\n".join(f"  * {v}" for v in violations)
        )
    if not _has_choose_move_ast(source):
        raise AttributeError(f"Policy file '{policy_path}' defines no top-level 'choose_move(state)' function.")

    if sandbox:
        return _SubprocessPolicy(policy_path)
    return _InProcessPolicy(policy_path)


def load_policy_from_source(
    source: str,
    sandbox: bool = True,
) -> Callable[[Dict[str, Any]], Dict[str, Any]]:
    """Load a policy from a Python *source* string (e.g. uploaded via the API)."""
    violations = scan_policy_source(source)
    if violations:
        raise ValueError(
            "Policy rejected — forbidden patterns found:\n" + "\n".join(f"  * {v}" for v in violations)
        )
    if not _has_choose_move_ast(source):
        raise AttributeError("Policy source defines no top-level 'choose_move(state)' function.")

    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".py",
        prefix="gauntlet_policy_",
        encoding="utf-8",
        delete=False,
    ) as tmp:
        tmp.write(source)
        tmp_path = Path(tmp.name)

    if sandbox:
        return _SubprocessPolicy(tmp_path, cleanup_path=tmp_path)
    return _InProcessPolicy(tmp_path, cleanup_path=tmp_path)


def check_policy_file(policy_path: Path, sandbox: bool = True) -> Dict[str, Any]:
    """Validate a participant policy file against security rules and sample states."""
    policy_path = Path(policy_path)
    if not policy_path.is_file():
        return {"valid": False, "errors": [f"Policy file not found: {policy_path}"]}

    return check_policy_source(policy_path.read_text(encoding="utf-8"), sandbox=sandbox)


def check_policy_source(source: str, sandbox: bool = True) -> Dict[str, Any]:
    """Validate participant policy *source* against security rules and sample states."""
    violations = scan_policy_source(source)
    if violations:
        return {"valid": False, "errors": violations}
    if not _has_choose_move_ast(source):
        return {"valid": False, "errors": ["Missing top-level 'choose_move(state)' function."]}

    sample_normal = {
        "turn": 1,
        "active_pokemon": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "stats": {"hp": 145, "atk": 130, "def": 90, "spa": 135, "spd": 90, "spe": 110},
            "current_hp": 145,
            "max_hp": 145,
            "hp_percent": 100.0,
            "status": None,
            "stat_stages": {"attack": 0, "defense": 0, "sp_atk": 0, "sp_def": 0, "speed": 0, "accuracy": 0, "evasion": 0},
            "moves": [
                {"identifier": "aura-sphere", "pp": 20, "max_pp": 20, "power": 90, "accuracy": None, "type": "fighting", "category": "special"},
                {"identifier": "shadow-ball", "pp": 15, "max_pp": 15, "power": 80, "accuracy": 100, "type": "ghost", "category": "special"},
            ],
        },
        "bench": [
            {"index": 1, "species": "garchomp", "types": ["dragon", "ground"], "stats": {"hp": 183, "atk": 150, "def": 115, "spa": 100, "spd": 105, "spe": 122}, "current_hp": 183, "max_hp": 183, "hp_percent": 100.0, "status": None, "fainted": False, "stat_stages": {}, "moves": []}
        ],
        "opponent_active": {
            "species": "giratina-altered",
            "types": ["ghost", "dragon"],
            "hp_percent": 100.0,
            "status": None,
            "stat_stages": {},
            "known_moves": [],
        },
        "opponent_remaining_count": 6,
        "legal_actions": [{"action": "move", "index": 0}, {"action": "move", "index": 1}, {"action": "switch", "index": 1}],
        "battle_history": [],
    }
    sample_switch = dict(sample_normal, legal_actions=[{"action": "switch", "index": 1}])
    sample_struggle = dict(sample_normal, legal_actions=[{"action": "struggle"}])

    errors: List[str] = []
    latencies_ms: List[float] = []
    policy_fn = load_policy_from_source(source, sandbox=sandbox)
    try:
        for label, obs in [("normal", sample_normal), ("forced_switch", sample_switch), ("struggle", sample_struggle)]:
            t0 = time.monotonic()
            act = policy_fn(obs)
            latencies_ms.append(round((time.monotonic() - t0) * 1000.0, 2))
            reason = getattr(policy_fn, "last_fallback_reason", None)
            if reason:
                errors.append(f"{label} turn triggered fallback: {reason}")
            elif act not in obs["legal_actions"]:
                if not (label == "struggle" and act.get("action") == "move"):
                    errors.append(f"{label} turn returned illegal action: {act}")
    finally:
        if hasattr(policy_fn, "close"):
            policy_fn.close()

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "latencies_ms": latencies_ms,
        "max_latency_ms": max(latencies_ms, default=0.0),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Validate a participant policy.py file")
    parser.add_argument("--check", type=str, required=True, help="Path to policy.py to validate")
    parser.add_argument("--no-sandbox", action="store_true", default=False, help="Run checks in-process instead of sandbox")
    args = parser.parse_args()

    res = check_policy_file(Path(args.check), sandbox=not args.no_sandbox)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["valid"] else 1)
