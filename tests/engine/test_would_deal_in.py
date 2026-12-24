"""`engine.game.would_deal_in` must agree with the engine's own HU gate.

Modified in this fork: the learned danger model is trained on labels built from
`would_deal_in`, so the function has to be exactly the question "may this opponent
really take this discard" — not a close relative of it.  The test plays real hands and
compares, discard by discard, what the engine offers (a HU action) with what
`would_deal_in` says.
"""

from __future__ import annotations

import pytest

from ai.simulate import make_agent
from engine.actions import ActionType
from engine.game import (
    Phase,
    acting_players,
    apply_action,
    get_legal_actions,
    new_game,
    would_deal_in,
)
from engine.score import ScoringRules


def _play(seed: int, hand_size: int) -> tuple[int, int]:
    """Play one hand; return (discards seen, HU offers seen)."""
    rules = ScoringRules(hand_size=hand_size)
    # the opponents never declare: more of them are silently ready, so more discards
    # are actually dangerous
    agents = [make_agent("rulex:declare=never", seed * 4 + p) for p in range(4)]
    s = new_game(seed=seed, rules=rules)
    discards = 0
    offers = 0
    while s.phase is not Phase.ENDED:
        p = acting_players(s)[0]
        legal = get_legal_actions(s, p)
        action = agents[p].act(s, p, legal)
        if action.type is ActionType.DISCARD:
            before = s
            discards += 1
            s, _ = apply_action(s, p, action)
            if s.phase is not Phase.RESPONSE:
                continue
            for q, options in s.pending_responses.items():
                hu_offered = any(o.type is ActionType.HU for o in options)
                if hu_offered:
                    offers += 1
                said = would_deal_in(before, q, p, action.tile)
                assert said == hu_offered, (
                    f"seed {seed}: would_deal_in says {said} for seat {q} on the discard "
                    f"of seat {p}, the engine offers the HU: {hu_offered}")
        else:
            s, _ = apply_action(s, p, action)
    return discards, offers


@pytest.mark.parametrize("hand_size", [13, 16])
def test_the_label_agrees_with_the_engine_on_real_hands(hand_size):
    discards = 0
    offers = 0
    for seed in range(30):
        d, o = _play(seed, hand_size)
        discards += d
        offers += o
    assert discards > 100
    assert offers > 0, "no deal-in was ever offered — the test would be vacuous"
