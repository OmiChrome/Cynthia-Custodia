# Mechanics (S2 Stage 1), partial report

Status: Tasks 1 and 2 done with acceptance numbers. Tasks 3-6 NOT started. Stopped because a
collection run (`tools/mech_collect.py` on a second seed block) was denied by the auto-mode
permission classifier; not retried.

## Task 1: pilot replica (`tools/pilot_model.py`)
Oracle: vendor `engine.baseline_policy.choose_move` vs `pilot_decide(obs)`, on observations
recorded from fastsim battles (`tools/mech_collect.py`, seeds 0-19, 3 baselines + 3 random legal
teams, 8 official variants, `obs_smoke.pkl`, local only, gitignored).
- N = 16,722 pilot decisions, 100.0% agreement on (action, index).
- Forced replacements: 4,390 of 4,390 agree.
- fastsim-recorded action equals vendor action on 16,722 of 16,722.
- Per variant: all 8 variants 100%.
Command: `python3 tools/mech_oracle.py pilot --pkl checkpoints/mech/obs_smoke.pkl`

Not yet tested: a second, held-out seed block and more teams (blocked, see above).

## Task 2: Cynthia switch replica (`tools/cynthia_model.py`)
Oracle: vendor `CynthiaBot` (cooldown set to the recorded pre-call value) vs `cynthia_decide`.
- N = 15,351 decisions (3,432 vendor switches), all 8 variants.
- Switch/no-switch and switch target agree: 15,351 / 15,351 (100.0%).
- Cooldown after the call agrees: 15,351 / 15,351.
Command: `python3 tools/mech_oracle.py cynthia --pkl checkpoints/mech/obs_smoke.pkl`
Non-switch move choice is not replicated (out of scope for this task).

## Rules for the search (so far)
- The pilot's decision is argmax over its moves (+ one tactical switch) of
  min over Cynthia's known moves of a 100-HP-model position value; ties go to the lowest move slot
  (moves before switches). Slot order is therefore part of the team.
- Phantom KO: a Cynthia mon not hit in the simulated turn counts as fainted. This drives voluntary
  pilot switches (the exploit report's finding #2).

## Open
Tasks 3 (phantom-KO rules), 4 (move-order rule), 5 (lead analysis), 6 (+2 priority) not started.
