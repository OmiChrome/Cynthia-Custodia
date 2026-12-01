"""Phase 4 forced-lead variants: exactness vs public on natural-lead seeds, and fast == vendor."""
import hashlib, json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
from variants_ext import run_any, _fast_public, CYNTHIA_PUBLIC  # noqa: E402

TEAM = json.load(open(REPO / "submission" / "team.json"))["pokemon"]


def _h(r):
    return hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()


def test_forced_equals_public_on_natural_lead_seeds():
    n = 0
    for s in range(30):
        lead = _fast_public().team_for_seed(s)[0]["species"]
        a = run_any(TEAM, "public", s, "fast", debug=True)
        b = run_any(TEAM, f"public_lead:{lead}", s, "fast", debug=True)
        assert _h(a) == _h(b), (s, lead)
        n += 1
    assert n == 30


def test_fast_equals_vendor_forced_lead():
    for mon in CYNTHIA_PUBLIC:
        for s in (11, 12):
            a = run_any(TEAM, f"public_lead:{mon}", s, "fast", debug=True)
            b = run_any(TEAM, f"public_lead:{mon}", s, "vendor", debug=True)
            assert _h(a) == _h(b), (mon, s)


def test_forced_lead_really_leads():
    for mon in CYNTHIA_PUBLIC:
        r = run_any(TEAM, f"public_lead:{mon}", 5, "fast", debug=True)
        start = r["log"][0]  # battle_start lists Cynthia's team in slot order; slot 0 is her lead
        assert start["type"] == "battle_start" and start["team_b"][0]["species"] == mon
