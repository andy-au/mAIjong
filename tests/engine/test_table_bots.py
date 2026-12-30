"""Replay a failure with TABLE_HANDS=N pytest -x -k table_bots."""
import os
from collections import Counter

import pytest

from ai.agents import create_agent
from engine.game import Phase, acting_players, apply_action, get_legal_actions, new_game
from engine.score import ScoringRules
from engine.tiles import full_wall
from tests.engine.test_game_random import tile_census


@pytest.mark.parametrize("seed", range(int(os.getenv("TABLE_HANDS", "4"))))
@pytest.mark.parametrize("size", [13, 16])
def test_table_bots(size, seed):
    flowers = size == 16 or seed % 2 == 0
    rules = ScoringRules(hand_size=size, hk_flowers=flowers, hk_min_faan=3,
                         hk_closed_faan=bool(seed % 2), migi_rounds=seed % 3 if size == 16 else 0)
    game = new_game(seed=seed, rules=rules, dealer=seed % 4)
    bots = [create_agent(2 + i % 3, seed=seed * 4 + i, hand_size=size) for i in range(4)]
    expected = Counter(t for t in full_wall() if flowers or t < 34)
    for step in range(600):
        assert tile_census(game) == expected, step
        assert sum(game.scores) == 0
        if game.phase is Phase.ENDED:
            assert game.result and game.result["kind"] in ("HU", "DRAW")
            return
        actors = acting_players(game)
        assert actors, step
        seat = list(actors)[step % len(actors)]
        legal = get_legal_actions(game, seat)
        assert legal
        action = bots[seat].act(game, seat, legal)
        assert action in legal
        game, _ = apply_action(game, seat, action)
    pytest.fail("Hand still running after 600 decisions")
