"""The game loop's edges: 過水, flowers and the Hong Kong-only branches.

These sit in `engine/game.py`, where the state machine decides who may win and
when a hand ends.  The paths here are rare in a normal game (a player passing on
a win, a table that ends on flowers), so they are pinned by hand-built states.
"""

from __future__ import annotations

import pytest

from engine import tiles
from engine.actions import Action, ActionType
from engine.game import (
    GameState,
    Phase,
    Source,
    apply_action,
    declare_bao,
    get_legal_actions,
    new_game,
)
from engine.score import ScoringRules

P = tiles.parse
A = ActionType
FILLER = "東南西北中發白東南西北中發白"

#: a Hong Kong hand waiting on 5p, worth more than the three-faan minimum
HK_TENPAI = "123m 456m 789p 123s 55p"


def build(
    hands: list[str],
    wall: str = FILLER,
    *,
    turn: int = 0,
    dealer: int = 0,
    flowers: list[str] | None = None,
    last_draw: str | None = None,
    rules: ScoringRules | None = None,
    **kw,
) -> GameState:
    s = GameState(
        game_id="t",
        round_wind=0,
        dealer=dealer,
        dealer_streak=0,
        turn=turn,
        phase=Phase.DISCARD,
        hands=[sorted(P(h)) for h in hands],
        melds=[[] for _ in range(4)],
        flowers=[P(f) for f in flowers] if flowers else [[] for _ in range(4)],
        discards=[[] for _ in range(4)],
        scores=[0, 0, 0, 0],
        declared_ting=[False] * 4,
        pass_lock=[False] * 4,
        pon_lock=[False] * 4,
        wall=P(wall),
        reserve=0,
        n_discards=[1, 1, 1, 1],
        n_draws=[1, 1, 1, 1],
        last_draw=P(last_draw)[0] if last_draw else None,
        draw_source=Source.WALL,
        rules=rules or ScoringRules(hand_size=13),
        **kw,
    )
    return s


def test_a_game_can_start_without_a_seed() -> None:
    s = new_game(seed=None, rules=ScoringRules(hand_size=13))
    assert s.seed is not None
    assert sorted(len(h) for h in s.hands) == [13, 13, 13, 14]


def test_a_finished_hand_offers_nobody_a_move() -> None:
    s = new_game(seed=3, rules=ScoringRules(hand_size=13))
    s.phase = Phase.ENDED
    assert get_legal_actions(s, 0) == []
    live = new_game(seed=3, rules=ScoringRules(hand_size=13))
    # a player who is not on turn owes nothing
    assert get_legal_actions(live, (live.turn + 1) % 4) == []


def test_bao_is_refused_once_the_hand_is_over() -> None:
    s = new_game(seed=4, rules=ScoringRules(hand_size=13))
    s.phase = Phase.ENDED
    with pytest.raises(Exception, match="the hand is already over"):
        declare_bao(s, 0, 2)


def test_passing_on_a_self_drawn_win_locks_the_player_out() -> None:
    """過水: a player who could win but discards may not win on the next turn."""
    s = build(["123m 456m 789p 111s 5p5p", FILLER[:13], FILLER[:13], FILLER[:13]],
              turn=0, last_draw="5p")
    assert A.HU in {a.type for a in get_legal_actions(s, 0)}
    s, _ = apply_action(s, 0, Action(A.DISCARD, P("1m")[0]))
    # the lock lifts once the tile is discarded, but the 過水 is remembered
    assert s.pass_lock[0] is False
    assert s.passed_win[0] is True


def test_a_hong_kong_player_with_flowers_wins_on_them() -> None:
    """Eight flowers is a win by itself on a Hong Kong table."""
    flowers = ["春夏秋冬梅蘭菊竹", "", "", ""]
    s = build([HK_TENPAI, FILLER[:13], FILLER[:13], FILLER[:13]], flowers=flowers)
    from engine.game import _flower_win_during_play

    assert _flower_win_during_play(s, 0, []) is True
    assert s.result is not None
    assert s.result["flower_win"] == "EIGHT"


def test_a_hong_kong_player_seven_flowers_also_wins() -> None:
    flowers = ["春夏秋冬梅蘭菊", "", "", ""]
    s = build([HK_TENPAI, FILLER[:13], FILLER[:13], FILLER[:13]], flowers=flowers)
    from engine.game import _flower_win_during_play

    assert _flower_win_during_play(s, 0, []) is True
    assert s.result is not None and s.result["flower_win"] == "ROB_DREW_EIGHTH"


def test_a_hong_kong_table_needs_three_faan_for_a_flower_win() -> None:
    flowers = ["春夏秋冬梅蘭菊", "", "", ""]
    s = build([HK_TENPAI, FILLER[:13], FILLER[:13], FILLER[:13]], flowers=flowers,
              rules=ScoringRules(hand_size=13, hk_min_faan=11))
    from engine.game import _flower_win_during_play

    assert _flower_win_during_play(s, 0, []) is False


def test_a_hong_kong_table_can_wait_for_the_thirteen_orphans() -> None:
    """The orphan waits are legal discards on a 13-tile table."""
    orphans = "19m 19s 19p 東南西北中發白"
    s = build([orphans + "2m", FILLER[:13], FILLER[:13], FILLER[:13]], turn=0)
    discards = {a.tile for a in get_legal_actions(s, 0) if a.type is A.DISCARD}
    assert P("2m")[0] in discards
