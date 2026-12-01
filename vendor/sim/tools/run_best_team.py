import sys
sys.path.insert(0, r"C:\Projects\CynthiaXCustodia")
from engine.data import load_all
from engine.runner import evaluate
from engine.validator import validate_team

data = load_all()

teams = [
    ("Weavile + Starmie + Gengar + Gyarados + Swinub + Zubat", [
        {"species": "weavile", "moves": ["ice-punch", "night-slash", "brick-break", "aerial-ace"]},
        {"species": "starmie", "moves": ["surf", "thunderbolt", "ice-beam", "psychic"]},
        {"species": "gengar", "moves": ["shadow-ball", "thunderbolt", "energy-ball", "focus-blast"]},
        {"species": "gyarados", "moves": ["waterfall", "ice-fang", "earthquake", "bite"]},
        {"species": "swinub", "moves": ["ice-shard", "earthquake", "ice-beam", "take-down"]},
        {"species": "zubat", "moves": ["air-cutter", "bite", "wing-attack", "sludge-bomb"]}
    ]),
    ("Weavile + Starmie + Gengar + Gyarados + Swinub + Pichu", [
        {"species": "weavile", "moves": ["ice-punch", "night-slash", "brick-break", "aerial-ace"]},
        {"species": "starmie", "moves": ["surf", "thunderbolt", "ice-beam", "psychic"]},
        {"species": "gengar", "moves": ["shadow-ball", "thunderbolt", "energy-ball", "focus-blast"]},
        {"species": "gyarados", "moves": ["waterfall", "ice-fang", "earthquake", "bite"]},
        {"species": "swinub", "moves": ["ice-shard", "earthquake", "ice-beam", "take-down"]},
        {"species": "pichu", "moves": ["thunderbolt", "iron-tail", "shock-wave", "charge-beam"]}
    ]),
    ("Weavile + Gyarados + Starmie + Gengar + Swinub + Zubat (Gyarados 2nd)", [
        {"species": "weavile", "moves": ["ice-punch", "night-slash", "brick-break", "aerial-ace"]},
        {"species": "gyarados", "moves": ["waterfall", "ice-fang", "earthquake", "bite"]},
        {"species": "starmie", "moves": ["surf", "thunderbolt", "ice-beam", "psychic"]},
        {"species": "gengar", "moves": ["shadow-ball", "thunderbolt", "energy-ball", "focus-blast"]},
        {"species": "swinub", "moves": ["ice-shard", "earthquake", "ice-beam", "take-down"]},
        {"species": "zubat", "moves": ["air-cutter", "bite", "wing-attack", "sludge-bomb"]}
    ])
]

for name, t in teams:
    is_valid, errors = validate_team(t, data)
    if not is_valid:
        print(f"{name} INVALID: {errors}")
        continue
    eval_res = evaluate(t, seeds=range(100), variant="public")
    print(f"{name}: win_rate = {eval_res['win_rate']}%, avg_turns = {eval_res['avg_turns_in_wins']}")
