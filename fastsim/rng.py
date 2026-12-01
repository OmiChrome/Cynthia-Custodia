"""Seeded Random Number Generator wrapper for Cynthia's Gauntlet.

Ensures complete determinism. All battle engine randomness must flow through
a single BattleRNG instance. Never use Python's global random module.
"""

from __future__ import annotations

import random
from typing import Sequence, TypeVar

T = TypeVar("T")


class BattleRNG:
    """Deterministic RNG wrapper encapsulating a random.Random instance."""

    def __init__(self, seed: int | None = None) -> None:
        self._seed = seed
        self._rng = random.Random(seed)

    @property
    def seed(self) -> int | None:
        return self._seed

    def random(self) -> float:
        """Return a random float in [0.0, 1.0)."""
        return self._rng.random()

    def randint(self, a: int, b: int) -> int:
        """Return a random integer N such that a <= N <= b."""
        return self._rng.randint(a, b)

    def choice(self, seq: Sequence[T]) -> T:
        """Choose a random element from a non-empty sequence."""
        if not seq:
            raise IndexError("Cannot choose from an empty sequence")
        return self._rng.choice(seq)

    def chance(self, percent: float | int) -> bool:
        """Return True with probability percent/100.
        
        For integer percentages, uses randint(1, 100) <= percent
        matching Gen 4 1..100 probability rolls.
        """
        if percent <= 0:
            return False
        if percent >= 100:
            return True
        if isinstance(percent, int):
            return self._rng.randint(1, 100) <= percent
        return (self._rng.random() * 100.0) < percent

    def clone(self) -> BattleRNG:
        """Create an independent copy with the exact same RNG state."""
        new_rng = BattleRNG(self._seed)
        new_rng._rng.setstate(self._rng.getstate())
        return new_rng
