"""AI configuration and personality profiles for Cynthia and default player policies."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import json
from typing import Any, Dict, List, Optional


@dataclass
class AIConfig:
    """Configurable parameters for Cynthia AI and player policies."""

    level: int = 1
    search_depth: int = 0
    node_budget: int = 500
    time_budget_ms: float = 50.0
    p_predict: float = 0.0
    switch_threshold: float = 2.0
    switch_cooldown: int = 3
    aggression: float = 1.0  # weight on damage vs HP preservation (higher = favors damage)
    status_weight: float = 1.0  # weight on applying status ailments
    priority_weight: float = 1.0  # weight on priority moves
    endgame_closer_weight: float = 1.0  # weight on preserving sweepers / closers
    closer_species: str = "garchomp"  # species to preserve for endgame sweep
    danger_threshold: float = 0.6
    weak_offense_threshold: float = 0.4
    style: str = "balanced"  # balanced, offensive, defensive, status, speed, aggressive, patient
    stall_penalty: float = 0.5  # penalty for repetitive stall loops
    lead_order: List[int] = field(default_factory=lambda: [0, 1, 2, 3, 4, 5])
    shuffle_lead: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> AIConfig:
        """Create AIConfig from a dictionary, ignoring unknown fields."""
        valid_keys = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)

    @classmethod
    def from_json_file(cls, path: Path | str) -> AIConfig:
        """Load AIConfig from JSON file."""
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data)


# Presets for Cynthia variants and policies
PRESET_BALANCED = AIConfig(level=1, style="balanced")
PRESET_OFFENSIVE = AIConfig(level=1, style="offensive", aggression=1.5, switch_threshold=3.5, switch_cooldown=5)
PRESET_DEFENSIVE = AIConfig(level=1, style="defensive", aggression=0.7, switch_threshold=1.5, switch_cooldown=2)
PRESET_STATUS = AIConfig(level=1, style="status", status_weight=1.6, aggression=0.8)
PRESET_SPEED = AIConfig(level=1, style="speed", priority_weight=1.6)

# Baseline player policy preset (level 1 for now, will advance to weaker depth at higher levels)
PRESET_BASELINE = AIConfig(level=1, style="balanced", search_depth=0, p_predict=0.0)
