"""Battle telemetry: a recording-only side-channel for fastsim (Stage 0, infra).

Contract (checked by tests/test_infra.py and by the 20k-battle parity run with --telemetry):
  * Inactive by default. Every hook is a no-op unless a Recorder is active (see `recording()`).
  * Never draws from the battle RNG and never changes a value the engine or the pilot uses.
    Counterfactual values are computed on copies with the pure position_value().
  * Records only decisions of side 'a' (our pilot). Cynthia's SearchAgent has tel_side=None.
    Switch events are recorded for both sides (Battle.step), so Cynthia's switches are counted too.

Summary row (one dict per battle) is built from the debug=True battle log plus the recorder.
Derived from the log: kills, damage, crits, misses, faints, PP exhaustion, struggles, timeouts.
Derived from the recorder: pilot tie events, voluntary switches and whether the phantom-KO
read (exploits.md section 2) triggered them.

Phantom-KO: the observation has no opponent current_hp, so position_value() reads 0 for Cynthia's
active mon whenever our simulated move did not land (the key is only set in simulate_turn_outcome
after our damage). `phantom_triggered` for a voluntary switch = the switch would NOT have been the
best candidate if the opponent had been at full HP (the counterfactual value on a copy).
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

# The active recorder (None = telemetry off). Hooks read this module attribute directly.
_CUR: Optional["Recorder"] = None

TIE_LIST_CAP = 40  # compact tie list cap per battle (the count is always exact)


class Recorder:
    """Per-battle recording state. Created by recording(); one battle per recorder."""

    __slots__ = ("roster_a", "roster_b", "lead_a", "lead_b", "vol", "ties", "pending", "started")

    def __init__(self) -> None:
        self.roster_a: List[str] = []
        self.roster_b: List[str] = []
        self.lead_a: Optional[str] = None
        self.lead_b: Optional[str] = None
        self.vol: List[Dict[str, Any]] = []       # every step switch: {side, turn, species, phantom}
        self.ties: List[Dict[str, Any]] = []      # {turn, kind, our, tied: [[slot, name], ...], chosen}
        self.pending: Optional[Dict[str, Any]] = None  # last side-a decision: {turn, kind, phantom}
        self.started = False

    # ----- hooks called from fastsim.battle ------------------------------------------------
    def on_battle_start(self, battle: Any) -> None:
        self.started = True
        self.roster_a = [p.species for p in battle.teams["a"]]
        self.roster_b = [p.species for p in battle.teams["b"]]
        self.lead_a = self.roster_a[0]
        self.lead_b = self.roster_b[0]

    def on_step_switch(self, turn: int, side: str, species: str) -> None:
        """A voluntary switch resolved in Battle.step() (phase 1). Never a replacement."""
        phantom = None
        p = self.pending
        if side == "a" and p is not None and p["turn"] == turn and p["kind"] == "switch":
            phantom = p.get("phantom")
        self.vol.append({"side": side, "turn": turn, "species": species, "phantom": phantom})

    # ----- hooks called from fastsim.ai_search (side 'a' only) ----------------------------
    def on_pilot_decision(self, turn: int, our: str, action: Dict[str, Any], info: Optional[Dict[str, Any]]) -> None:
        kind = "switch" if action.get("action") == "switch" else "move"
        phantom = None
        if info is not None:
            for t in info.get("ties", []):
                self.ties.append({"turn": turn, "our": our, **t})
            if kind == "switch" and info.get("cands") is not None:
                phantom = _phantom_flag(info["cands"], action)
        self.pending = {"turn": turn, "kind": kind, "phantom": phantom}

    def on_replace_tie(self, turn: int, our: str, tied: List[List[Any]], chosen: int) -> None:
        self.ties.append({"turn": turn, "our": our, "kind": "replace", "tied": tied, "chosen": chosen})


def _phantom_flag(cands: List[Dict[str, Any]], action: Dict[str, Any]) -> Optional[bool]:
    """cands: [{kind, idx, val, cf}] from SearchAgent._search_root (cf = switch value with the
    opponent at full HP, only for switches). True iff the chosen switch loses to the best move
    without the phantom credit (C_switch < best move value)."""
    chosen = None
    best_move = None
    for c in cands:
        if c["kind"] == "switch":
            if action.get("action") == "switch" and c["idx"] == action.get("index"):
                chosen = c
        elif best_move is None or c["val"] > best_move:
            best_move = c["val"]
    if chosen is None or chosen.get("cf") is None:
        return None
    if best_move is None:
        return False
    return bool(chosen["cf"] < best_move)


@contextmanager
def recording():
    """Activate a fresh Recorder for one battle. Nested use restores the previous recorder."""
    global _CUR
    prev = _CUR
    rec = Recorder()
    _CUR = rec
    try:
        yield rec
    finally:
        _CUR = prev


def active() -> Optional[Recorder]:
    return _CUR


# ---------------------------------------------------------------------------- summary
def sampled_for_log(team_hash: str, variant: str, seed: int) -> bool:
    """Deterministic 2% sample of battles whose full event log is stored (plan: %50 == 0)."""
    return int(hashlib.sha1(f"{team_hash}|{variant}|{seed}".encode()).hexdigest(), 16) % 50 == 0


def _new_mon(sp: str) -> Dict[str, Any]:
    return {"species": sp, "dmg_dealt": 0, "dmg_taken": 0, "recoil": 0, "turns_active": 0, "kos": 0,
            "faint_turn": None, "killer_species": None, "killer_move": None, "hp_left": 0}


def summarize(res: Dict[str, Any], rec: Recorder, team_hash: str, variant: str, seed: int, run: str) -> Dict[str, Any]:
    """One summary row from a debug=True battle result and its recorder. Pure: reads only."""
    log = res["log"]
    mons = {"a": {sp: _new_mon(sp) for sp in rec.roster_a}, "b": {sp: _new_mon(sp) for sp in rec.roster_b}}
    active = {"a": rec.lead_a, "b": rec.lead_b}
    cur: Dict[str, set] = {"a": set(), "b": set()}  # on-field set of the current turn
    last_ts = 0
    last_hit: Dict[tuple, tuple] = {}                # (side, species) -> (attacker_side|None, attacker_sp|None, move)
    c = {"our_crits": 0, "our_misses": 0, "her_crits": 0, "her_misses": 0, "pp_exhausted": 0,
         "struggle_a": 0, "struggle_b": 0, "timeout": 0}

    def flush() -> None:
        for side in ("a", "b"):
            for sp in cur[side]:
                mons[side][sp]["turns_active"] += 1

    for ev in log:
        t = ev.get("type")
        if t == "turn_start":
            flush()
            last_ts = ev["turn"]
            cur = {"a": {active["a"]}, "b": {active["b"]}}
        elif t == "switch":
            side, sp = ev["side"], ev["pokemon"]
            active[side] = sp
            if ev["turn"] == last_ts:  # phase-1 voluntary switch (replacements precede turn_start)
                cur[side].add(sp)
        elif t == "damage":
            side, sp = ev["side"], ev["pokemon"]  # side = defender side
            hb = ev.get("hp_before")
            removed = (hb - ev["hp_after"]) if hb is not None else ev["amount"]
            m = mons[side].get(sp)
            if "attacker_species" in ev:  # attack by the other side
                a_side = "b" if side == "a" else "a"
                if m is not None:
                    m["dmg_taken"] += removed
                am = mons[a_side].get(ev["attacker_species"])
                if am is not None:
                    am["dmg_dealt"] += removed
                last_hit[(side, sp)] = (a_side, ev["attacker_species"], ev.get("move_identifier"))
                if ev.get("crit"):
                    c["her_crits" if a_side == "b" else "our_crits"] += 1
            else:  # self recoil (Move recoil / Struggle recoil)
                if m is not None:
                    m["recoil"] += ev["amount"]
                last_hit[(side, sp)] = (None, None, "struggle-recoil" if "Struggle" in str(ev.get("note", "")) else "recoil")
        elif t == "faint":
            side, sp = ev["side"], ev["pokemon"]
            m = mons[side].get(sp)
            if m is not None:
                m["faint_turn"] = ev["turn"]
                a_side, a_sp, mv = last_hit.get((side, sp), (None, None, None))
                if a_side is None:
                    m["killer_species"], m["killer_move"] = "self", mv
                else:
                    m["killer_species"], m["killer_move"] = a_sp, mv
                    am = mons[a_side].get(a_sp)
                    if am is not None:
                        am["kos"] += 1
        elif t == "miss":
            c["our_misses" if ev["side"] == "a" else "her_misses"] += 1
        elif t == "move_used":
            if ev["side"] == "a" and ev.get("pp_left") == 0:
                c["pp_exhausted"] += 1
        elif t == "struggle":
            c["struggle_a" if ev["side"] == "a" else "struggle_b"] += 1
    flush()

    hp = res.get("survivors_hp", {})
    for side in ("a", "b"):
        for sp, m in mons[side].items():
            m["hp_left"] = int(hp.get(side, {}).get(sp, 0))
    kos_a = sum(m["kos"] for m in mons["a"].values())
    kos_b = sum(m["kos"] for m in mons["b"].values())

    vol_a = [v for v in rec.vol if v["side"] == "a"]
    vol_b = [v for v in rec.vol if v["side"] == "b"]
    ties = rec.ties
    tie_list = [[t["turn"], t["our"], t["kind"], t.get("tied"), t.get("chosen")] for t in ties[:TIE_LIST_CAP]]
    win = 1 if res["winner"] == "a" else 0
    return {
        "team_hash": team_hash, "variant": variant, "seed": int(seed), "run": run,
        "win": win, "turns": int(res["turns"]), "end_reason": res["end_reason"],
        "cynthia_lead": rec.lead_b, "our_lead": rec.lead_a,
        "kos_a": kos_a, "kos_b": kos_b,
        "mons_a": json.dumps([mons["a"][sp] for sp in rec.roster_a], separators=(",", ":")),
        "mons_b": json.dumps([mons["b"][sp] for sp in rec.roster_b], separators=(",", ":")),
        "our_crits": c["our_crits"], "our_misses": c["our_misses"],
        "her_crits": c["her_crits"], "her_misses": c["her_misses"],
        "vol_switches": len(vol_a),
        "vol_switches_phantom": sum(1 for v in vol_a if v["phantom"]),
        "vol_switches_b": len(vol_b),
        "tie_count": len(ties),
        "tie_list": json.dumps(tie_list, separators=(",", ":")),
        "pp_exhausted": c["pp_exhausted"],
        "struggle_uses": c["struggle_a"], "struggle_uses_b": c["struggle_b"],
        "timeout": 1 if res["end_reason"] == "turn_limit_reached" else 0,
        "hp_left_a": sum(m["hp_left"] for m in mons["a"].values()),
        "hp_left_b": sum(m["hp_left"] for m in mons["b"].values()),
    }


def log_jsonl_line(res: Dict[str, Any], team_hash: str, variant: str, seed: int) -> str:
    """Full debug event log of one battle as one JSON line (compressed by the caller, per chunk)."""
    return json.dumps({"team_hash": team_hash, "variant": variant, "seed": int(seed),
                       "win": 1 if res["winner"] == "a" else 0, "turns": res["turns"],
                       "end_reason": res["end_reason"], "log": res["log"]},
                      separators=(",", ":"), sort_keys=True) + "\n"


# ---------------------------------------------------------------------------- counterfactual
def counterfactual_value(next_st: Dict[str, Any], ai_config: Any, data: Any, config: Any) -> float:
    """position_value of next_st with the opponent at full HP when its current_hp key is missing
    (the phantom read). Equals position_value(next_st) when the key exists. Pure."""
    from fastsim.ai_search import position_value
    opp = next_st.get("opponent_active", {})
    if "current_hp" in opp:
        return position_value(next_st, ai_config, data=data, config=config)
    st = dict(next_st)
    st["opponent_active"] = dict(opp, current_hp=opp.get("max_hp", 100))
    return position_value(st, ai_config, data=data, config=config)
