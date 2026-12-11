"""Level 1: random play, with an optional legal-win preference."""

from __future__ import annotations

import random

from engine.actions import Action, ActionType
from engine.game import GameState


class RandomAgent:
    name = "random"

    def __init__(self, seed: int | None = None, *, take_wins: bool = False) -> None:
        self.rng = random.Random(seed)
        self.take_wins = take_wins

    def act(self, state: GameState, seat: int, legal: list[Action]) -> Action:
        if self.take_wins:
            win = next((a for a in legal if a.type is ActionType.HU), None)
            if win is not None:
                return win
        return self.rng.choice(legal)
