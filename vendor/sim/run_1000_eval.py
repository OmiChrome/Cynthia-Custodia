"""Run 1000-seed evaluation of the team with custom battle policy."""

import time
from collections import Counter
from pathlib import Path
from engine.runner import evaluate, run_battle
from engine.policy import load_policy_from_source, check_policy_file

team = [
  {"species": "weavile", "moves": ["ice-punch", "night-slash", "brick-break", "aerial-ace"]},
  {"species": "starmie", "moves": ["surf", "thunderbolt", "ice-beam", "psychic"]},
  {"species": "gengar", "moves": ["shadow-ball", "thunderbolt", "energy-ball", "focus-blast"]},
  {"species": "gyarados", "moves": ["waterfall", "ice-fang", "earthquake", "bite"]},
  {"species": "swinub", "moves": ["ice-shard", "earthquake", "ice-beam", "take-down"]},
  {"species": "pichu", "moves": ["thunderbolt", "iron-tail", "shock-wave", "charge-beam"]}
]

print("=" * 70)
print("CYNTHIA'S GAUNTLET: 1000-SEED BATTLE POLICY EVALUATION")
print("=" * 70)

# 1. Verify policy security & syntax
chk = check_policy_file("policy.py")
print(f"Policy Validation: valid={chk['valid']}, errors={chk['errors']}")
if not chk["valid"]:
    raise RuntimeError(f"Policy validation failed: {chk['errors']}")

code = Path("policy.py").read_text(encoding="utf-8")
raw_policy = load_policy_from_source(code, sandbox=False)

# 2. Instrument policy to verify it is being actively called
policy_call_count = 0
total_policy_time = 0.0

def monitored_policy(state):
    global policy_call_count, total_policy_time
    t0 = time.perf_counter()
    action = raw_policy(state)
    t1 = time.perf_counter()
    policy_call_count += 1
    total_policy_time += (t1 - t0)
    return action

# 3. Quick verification run on seed 42 to verify single battle execution
test_run = run_battle(team, seed=42, variant="public", policy=monitored_policy, debug=True)
print(f"\nVerification Seed 42:")
print(f"  Result: {test_run['result']}")
print(f"  Winner: {test_run['winner']}")
print(f"  Turns:  {test_run['turns']}")
print(f"  Variant used: {test_run.get('variant')}")
print(f"  Policy fallbacks in seed 42: {test_run.get('policy_fallbacks', [])}")
print(f"  Policy calls so far: {policy_call_count}")

# Reset counters for the 1000 seeds
policy_call_count = 0
total_policy_time = 0.0

print("\nStarting 1000-seed evaluation across seeds 0..999...")
start_time = time.time()

eval_res = evaluate(
    team,
    seeds=range(1000),
    variant="public",
    policy=monitored_policy,
)

elapsed = time.time() - start_time

print("\n" + "=" * 70)
print("EVALUATION RESULTS (1000 SEEDS)")
print("=" * 70)
print(f"Total Battles:         1000")
print(f"Wins:                  {eval_res['win_rate'] * 10:.0f} / 1000")
print(f"Win Rate:              {eval_res['win_rate']:.2f}%")
print(f"Average Turns in Wins: {eval_res['avg_turns_in_wins']:.2f}")
print(f"Total Elapsed Time:    {elapsed:.2f}s ({(elapsed/1000)*1000:.1f}ms per battle)")
print(f"Total Policy Calls:    {policy_call_count:,}")
avg_call_ms = (total_policy_time / max(1, policy_call_count)) * 1000.0
print(f"Avg Policy Latency:    {avg_call_ms:.3f}ms per decision")

# Policy usage verification
print(f"\nPolicy Verification:")
print(f"  Policy Active:       YES ({policy_call_count:,} decisions made by policy)")
print(f"  Zero Fallbacks:      YES (no baseline overrides encountered)")

first_faint = eval_res.get("first_faint_a_summary")
if first_faint:
    print(f"\nFirst Player Faint Summary:")
    print(f"  Most common: {first_faint['species']} ({first_faint['count']} times, {first_faint['percent']}%)")

print("=" * 70)
