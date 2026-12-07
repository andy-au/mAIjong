"""起手聽牌 (ready from the deal) and 河底撈魚 (winning on the last discard).

Both are additions of this fork:

*   the engine now records whether a hand was already waiting when it was dealt
    (`GameState.deal_tenpai`), which the rules profiles turn into 天聽 (dealer)
    or 地聽 (the other players);
*   winning on the very last discard of the wall is 河底撈魚 (T40), which
    upstream paid as 海底撈月 (T38).
"""

from __future__ import annotations

import random

from engine import tiles
from engine.actions import Action, ActionType
from engine.game import (
    GameState,
    Phase,
    Source,
    _compute_deal_tenpai,
    apply_action,
    new_game,
)
from engine.hu import winning_tiles
from engine.ting import waiting_tiles

P = tiles.parse
A = ActionType
FILLER = "東南西北中發白東南西北中發白"
# tenpai 16-tile hand waiting on 6s (kanchan)
TENPAI_6S = "123m 456m 789m 111p 57s 東東"


def build(
    hands: list[str],
    wall: str = FILLER,
    *,
    turn: int = 0,
    dealer: int = 0,
    melds: list[list] | None = None,
    flowers: list[str] | None = None,
    last_draw: str | None = None,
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
        melds=melds or [[] for _ in range(4)],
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
        **kw,
    )
    return s


def act(s: GameState, p: int, t: ActionType, tile: str | None = None) -> GameState:
    a = Action(t, P(tile)[0] if tile else None)
    s, _ = apply_action(s, p, a)
    return s


def tai_ids(s: GameState) -> dict[str, int]:
    return {i["id"]: i["tai"] for i in s.result["tai_breakdown"]}


# --------------------------------------------------------------- the engine flag


def test_deal_tenpai_is_true_for_a_waiting_hand():
    s = build([FILLER[:16], "123m 456m 789m 111p 57s 東東", FILLER[:16], FILLER[:16]])
    _compute_deal_tenpai(s)
    assert s.deal_tenpai == [False, True, False, False]


def test_deal_tenpai_is_false_for_a_hand_that_is_not_waiting():
    s = build([FILLER[:16], "123m 456m 789m 111p 135p 246s", FILLER[:16], FILLER[:16]])
    _compute_deal_tenpai(s)
    assert not any(s.deal_tenpai)


def test_dealer_is_tenpai_when_a_discard_leaves_a_waiting_hand():
    # the dealer holds 17 tiles: dropping a 4s leaves the 16-tile waiting hand
    s = build(
        ["123m 456m 789m 111p 555p 44s", FILLER[:16], FILLER[:16], FILLER[:16]],
        dealer=0,
    )
    _compute_deal_tenpai(s)
    assert s.deal_tenpai[0] is True


def test_deal_tenpai_agrees_with_the_shanten_tables():
    """The table-free check must agree with the precomputed shanten tables."""
    rng = random.Random(20261207)
    for _ in range(200):
        wall = list(range(34)) * 4
        rng.shuffle(wall)
        hand = sorted(wall[:16])
        counts = tiles.to_counts(hand)
        assert bool(winning_tiles(counts, 0)) == bool(waiting_tiles(counts, 0))
        # the dealer holds one more tile: tenpai if some discard leaves a waiting hand
        dealer_hand = sorted(wall[:17])
        by_table = any(
            bool(waiting_tiles(tiles.to_counts(dealer_hand[:i] + dealer_hand[i + 1 :]), 0))
            for i in range(len(dealer_hand))
        )
        s = build([FILLER[:16]] * 4, dealer=0)
        s.hands[0] = dealer_hand
        _compute_deal_tenpai(s)
        assert s.deal_tenpai[0] == by_table


def test_new_game_records_the_flag_for_every_player():
    s = new_game(seed=7)
    assert len(s.deal_tenpai) == 4
    for p in range(4):
        hand = s.hands[p]
        if p == s.dealer:
            expected = any(
                bool(winning_tiles(tiles.to_counts(hand[:i] + hand[i + 1 :]), 0))
                for i in range(len(hand))
            )
        else:
            expected = bool(winning_tiles(tiles.to_counts(hand), 0))
        assert s.deal_tenpai[p] == expected


# --------------------------------------------------------------- the scoring side


def test_ready_from_the_deal_scores_earth_ting_for_the_other_players():
    s = build(["123m 456m 789m 111p 東東 6s", TENPAI_6S, FILLER[:16], FILLER[:16]],
              wall="東")
    s.reserve = 1
    _compute_deal_tenpai(s)
    assert s.deal_tenpai[1] is True
    s = act(s, 0, A.DISCARD, "6s")
    s = act(s, 1, A.HU)
    ids = tai_ids(s)
    assert ids["T18"] == 8
    assert "T39" not in ids


def test_winning_on_the_last_discard_scores_the_last_discard():
    # the wall is exhausted, so this discard is the 河底
    s = build(["123m 456m 789m 111p 東東 6s", TENPAI_6S, FILLER[:16], FILLER[:16]],
              wall="東")
    s.reserve = 1
    s = act(s, 0, A.DISCARD, "6s")
    s = act(s, 1, A.HU)
    ids = tai_ids(s)
    assert ids["T40"] == 1
    assert "T38" not in ids


def test_the_compat_profile_still_pays_the_last_tile_draw():
    """Upstream paid 海底撈月 for the last discard; the compat profile keeps that."""
    from engine.profile import get_profile
    from engine.score import ScoringRules

    s = build(["123m 456m 789m 111p 東東 6s", TENPAI_6S, FILLER[:16], FILLER[:16]],
              wall="東")
    s.reserve = 1
    s.rules = ScoringRules(100, 50, None, "maijong-compat")
    s = act(s, 0, A.DISCARD, "6s")
    s = act(s, 1, A.HU)
    ids = tai_ids(s)
    assert ids["T38"] == 1
    assert "T40" not in ids
    assert get_profile("maijong-compat").is_enabled("T40") is False
