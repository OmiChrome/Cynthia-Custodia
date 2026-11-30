"""Team legality validator for Cynthia's Gauntlet.

Implements all 6 team legality rules from Section 6 of the official rulebook:
1. Exactly team_size Pokémon, all different species (no duplicates).
2. Exactly moves_per_pokemon moves each, and each move learnable by that Pokémon in Gen 4.
3. Total cost of the Pokémon <= budget cap (from mechanics configuration).
4. Base forms only (is_default_form == 1).
5. No Legendary or Mythical Pokémon.
6. No unsupported moves.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

from fastsim.config import get_mechanics
from fastsim.data import GameData, is_move_supported, load_all, get_data


def validate_team(
    team: Union[Dict[str, Any], Sequence[Dict[str, Any]]],
    data: Optional[GameData] = None,
    budget_cap: Optional[int] = None,
) -> Tuple[bool, List[str]]:
    """Validate a team against all 6 official legality rules.
    
    Args:
        team: Either a list of Pokémon dicts, or a dict containing a 'pokemon' key.
              Each member dict must have 'pokemon' (or 'species') and 'moves' (list of move identifiers).
              Example:
              [
                  {"pokemon": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "swords-dance"]},
                  ...
              ]
        data: Optional preloaded GameData instance. If None, loads from default directory.
        budget_cap: Maximum total point cost allowed (default: None, loads from mechanics configuration).

    Returns:
        (is_legal, errors):
            is_legal is True if and only if errors is empty.
            errors is a list of descriptive error strings for each rule violated.
    """
    if data is None:
        data = get_data()

    mech = get_mechanics()
    if budget_cap is None:
        budget_cap = mech.budget_cap
    team_size = mech.team_size
    moves_per_pokemon = mech.moves_per_pokemon

    errors: List[str] = []

    # Unpack team list if wrapped in a dict
    members_raw: Any
    if isinstance(team, dict):
        members_raw = team.get("pokemon")
        if members_raw is None:
            return False, ["Team dictionary is missing the 'pokemon' list."]
    elif isinstance(team, (list, tuple)):
        members_raw = team
    else:
        return False, [f"Invalid team format: expected list or dict, got {type(team).__name__}"]

    if not isinstance(members_raw, (list, tuple)):
        return False, ["Team members must be a list of Pokémon entries."]

    # Rule 1: Exactly team_size Pokémon
    if len(members_raw) != team_size:
        errors.append(f"Team must have exactly {team_size} Pokémon; found {len(members_raw)}.")

    species_seen: Set[int] = set()
    identifiers_seen: Set[str] = set()
    total_cost: int = 0

    for idx, entry in enumerate(members_raw, start=1):
        if not isinstance(entry, dict):
            errors.append(f"Slot {idx}: entry must be a dictionary.")
            continue

        # Support both 'pokemon' and 'species' keys
        p_ident = entry.get("pokemon") or entry.get("species")
        if not p_ident or not isinstance(p_ident, str):
            errors.append(f"Slot {idx}: missing or invalid Pokémon identifier.")
            continue

        p_ident = p_ident.strip().lower()

        # Check existence in dataset
        pkmn = data.pokemon.get(p_ident)
        if pkmn is None:
            errors.append(f"Slot {idx}: unknown Pokémon '{p_ident}'.")
            continue

        # Rule 1 (cont.): No duplicate species (by species_id and identifier)
        if pkmn.species_id in species_seen or p_ident in identifiers_seen:
            errors.append(f"Slot {idx}: duplicate species '{pkmn.name}' ({p_ident}) is not allowed.")
        species_seen.add(pkmn.species_id)
        identifiers_seen.add(p_ident)

        # Rule 3 accumulator: Cost
        cost = data.costs.get(p_ident, pkmn.cost)
        total_cost += cost

        # Rule 4: Base forms only
        if not pkmn.is_default_form:
            errors.append(f"Slot {idx}: '{pkmn.name}' ({p_ident}) is an alternate form; only base forms are allowed.")

        # Rule 5: No Legendary or Mythical
        if pkmn.is_legendary:
            errors.append(f"Slot {idx}: '{pkmn.name}' is a Legendary Pokémon, which is banned.")
        if pkmn.is_mythical:
            errors.append(f"Slot {idx}: '{pkmn.name}' is a Mythical Pokémon, which is banned.")

        # Rule 2: Exactly moves_per_pokemon moves, each legal in Gen 4
        moves_raw = entry.get("moves")
        if not isinstance(moves_raw, (list, tuple)):
            errors.append(f"Slot {idx} ({pkmn.name}): 'moves' must be a list of {moves_per_pokemon} moves.")
            continue

        if len(moves_raw) != moves_per_pokemon:
            errors.append(f"Slot {idx} ({pkmn.name}): must have exactly {moves_per_pokemon} moves; found {len(moves_raw)}.")

        # Check duplicate moves on same Pokémon
        normalized_moves: List[str] = []
        for m in moves_raw:
            if isinstance(m, str):
                normalized_moves.append(m.strip().lower())
            else:
                errors.append(f"Slot {idx} ({pkmn.name}): move must be a string identifier, got {type(m).__name__}.")

        if len(set(normalized_moves)) != len(normalized_moves):
            errors.append(f"Slot {idx} ({pkmn.name}): duplicate moves are not allowed on the same Pokémon.")

        pkmn_legal_moves = data.learnsets.get(p_ident, set())

        for m_ident in normalized_moves:
            move_obj = data.moves.get(m_ident)
            if move_obj is None:
                errors.append(f"Slot {idx} ({pkmn.name}): unknown move '{m_ident}'.")
                continue

            # Rule 2 (cont.): Learnset legality in Gen 4
            if m_ident not in pkmn_legal_moves:
                errors.append(f"Slot {idx} ({pkmn.name}): cannot learn move '{m_ident}' in Gen 4.")

            # Rule 6: No unsupported moves
            if not is_move_supported(move_obj):
                reasons: List[str] = []
                if move_obj.needs_special_handling:
                    reasons.append("requires special handling")
                if not move_obj.learnable_in_gen4:
                    reasons.append("not learnable in Gen 4")
                if move_obj.effect_category not in {"damage", "damage-ailment", "ailment", "net-good-stats", "damage-lower", "damage-raise", "heal", "damage-heal", "ohko"}:
                    reasons.append(f"unmodelled effect category '{move_obj.effect_category}'")
                reason_str = f" ({', '.join(reasons)})" if reasons else ""
                errors.append(f"Slot {idx} ({pkmn.name}): move '{m_ident}' is unsupported by the simulator{reason_str}.")

    # Rule 3 check: Total cost <= budget cap
    if total_cost > budget_cap:
        errors.append(f"Total team cost of {total_cost} exceeds the budget cap of {budget_cap}.")

    is_legal = (len(errors) == 0)
    return is_legal, errors


def calculate_team_cost(
    team: Union[Dict[str, Any], Sequence[Dict[str, Any]]],
    data: Optional[GameData] = None,
    budget_cap: Optional[int] = None,
) -> int:
    """Calculate total cost of a team from costs.csv."""
    if budget_cap is None:
        budget_cap = get_mechanics().budget_cap

    if data is None:
        data = get_data()

    if isinstance(team, dict):
        members = team.get("pokemon", [])
    elif isinstance(team, (list, tuple)):
        members = team
    else:
        return 0

    total = 0
    for p in members:
        ident = p.get("species") or p.get("pokemon")
        if ident:
            ident_clean = str(ident).strip().lower()
            total += data.costs.get(ident_clean, 0)
    return total
