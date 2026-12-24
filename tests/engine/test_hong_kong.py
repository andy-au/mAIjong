"""Hong Kong 13-tile rules: shape, three-faan minimum and settlement."""

from __future__ import annotations

from dataclasses import replace

import pytest

from ai.agents import create_agent
from ai.agents.rule_agent import RuleAgent, _with_orphan_paths
from engine import tiles
from engine.actions import Action, ActionType
from engine.game import (
    Phase,
    Source,
    _check_deal_flower_win,
    _discard,
    _flower_win_during_play,
    acting_players,
    apply_action,
    get_legal_actions,
    new_game,
)
from engine.hk_score import points_for_faan
from engine.hu import is_thirteen_orphans, thirteen_orphans_waits
from engine.match import finish_hand, new_match
from engine.score import FlowerWin, ScoringRules, WinContext, score_hand, settle
from engine.shanten import shanten


def context(text: str, *, self_draw: bool = False, flowers: tuple[int, ...] = (),
            win_tile: int | None = None) -> WinContext:
    hand = tiles.parse(text)
    return WinContext(
        winner=1, dealer=0, dealer_streak=0, seat_wind=1, round_wind=0,
        concealed=tuple(hand), melds=(), flowers=flowers,
        win_tile=win_tile if win_tile is not None else hand[-1],
        loser=None if self_draw else 0, self_draw=self_draw, hand_size=13,
    )


def test_deal_and_four_meld_shape() -> None:
    game = new_game(42, rules=ScoringRules(hand_size=13))
    assert sorted(len(h) for h in game.hands) == [13, 13, 13, 14]
    assert game.reserve == 0
    hand = tiles.to_counts(tiles.parse("123m 456m 789p 123s 55p"))
    assert shanten(hand, meld_target=4) == -1
    assert shanten(hand, meld_target=5) != -1


def test_last_three_wall_tiles_do_not_use_taiwan_call_restriction() -> None:
    tile = tiles.parse("5m")[0]
    for size, can_pon in ((13, True), (16, False)):
        game = new_game(42, rules=ScoringRules(hand_size=size))
        player = game.dealer
        next_player = (player + 1) % 4
        game.hands[player] = [tile]
        game.hands[next_player] = [tile, tile]
        game.wall = game.wall[:game.reserve + 3]
        _discard(game, player, tile, False, [])
        assert (Action(ActionType.PON) in game.pending_responses.get(next_player, [])) == can_pon


def test_thirteen_orphans_wait_and_limit() -> None:
    before = tiles.to_counts(tiles.parse("19m 19s 19p 東南西北中發白"))
    assert thirteen_orphans_waits(before) == sorted(
        tiles.parse("19m 19s 19p 東南西北中發白"))
    complete = tiles.to_counts(tiles.parse("119m 19s 19p 東南西北中發白"))
    assert is_thirteen_orphans(complete)
    score = score_hand(context("119m 19s 19p 東南西北中發白"))
    assert [(i.id, i.tai) for i in score.items] == [("H27", 13)]
    assert settle(context("119m 19s 19p 東南西北中發白"),
                  ScoringRules(hand_size=13)).payments == [-256, 256, 0, 0]


def test_three_faan_minimum_and_payment_table() -> None:
    low = context("123m 456m 789p 111s 55s")
    assert score_hand(low).tai == 2
    with pytest.raises(ValueError, match="at least 3 faan"):
        settle(low, ScoringRules(hand_size=13))
    three = context("123m 456m 789p 123s 55p")
    assert score_hand(three).tai == 3
    assert settle(three, ScoringRules(hand_size=13)).payments == [-16, 16, 0, 0]
    draw = context("123m 456m 789p 123s 55p", self_draw=True)
    assert settle(draw, ScoringRules(hand_size=13)).payments == [-16, 48, -16, -16]


def test_configurable_minimum_cap_and_point_progression() -> None:
    hand = context("123m 456m 789p 123s 55p")
    rules = ScoringRules(hand_size=13, hk_min_faan=4, hk_max_faan=6,
                         hk_min_points=10)
    with pytest.raises(ValueError, match="at least 4 faan"):
        settle(hand, rules)
    assert [points_for_faan(n, rules) for n in (4, 5, 6)] == [10, 15, 20]
    full = replace(rules, hk_scoring="full")
    assert [points_for_faan(n, full) for n in (4, 5, 6)] == [10, 20, 40]
    custom = replace(rules, hk_scoring="custom",
                     hk_custom_points=tuple(n * 7 for n in range(1, 14)))
    assert points_for_faan(6, custom) == 42
    high = context("11123456789995m", self_draw=True)
    assert settle(high, rules).payments == [-20, 60, -20, -20]
    default = ScoringRules(hand_size=13)
    assert [points_for_faan(n, default) for n in range(3, 11)] == [
        8, 16, 24, 32, 48, 64, 96, 128]


def test_flowers_and_closed_faan_can_be_disabled_independently() -> None:
    rules = ScoringRules(hand_size=13, hk_flowers=False, hk_closed_faan=False)
    game = new_game(42, rules=rules)
    assert len(game.wall) + sum(map(len, game.hands)) == 136
    assert not any(t >= 34 for t in game.wall)
    assert all(not flowers for flowers in game.flowers)
    hand = context("123m 456m 789p 123s 55p")
    assert score_hand(replace(hand, hk_flowers=False, hk_closed_faan=False)).tai == 1
    assert score_hand(replace(hand, hk_flowers=True, hk_closed_faan=False)).tai == 2
    assert score_hand(replace(hand, hk_flowers=False, hk_closed_faan=True)).tai == 2
    with pytest.raises(ValueError, match="at least 3 faan"):
        settle(hand, rules)


def test_flower_win_respects_configured_minimum() -> None:
    game = new_game(42, rules=ScoringRules(hand_size=13, hk_min_faan=4))
    player = game.dealer
    game.flowers[player] = list(range(34, 41))
    _check_deal_flower_win(game)
    assert game.deferred_flower is None
    assert not _flower_win_during_play(game, player, [])
    game.flowers[player].append(41)
    _check_deal_flower_win(game)
    assert game.deferred_flower is not None
    game.rules = replace(game.rules, hk_min_faan=11, hk_max_faan=13)
    game.deferred_flower = None
    _check_deal_flower_win(game)
    assert game.deferred_flower is None


def test_hong_kong_faan_patterns_and_cap() -> None:
    half_flush = score_hand(context("123m 456m 789m 中中中 東東"))
    assert {i.id for i in half_flush.items} >= {"H13", "H05"}
    all_triplets = score_hand(context("111m 222m 333p 444p 55s"))
    assert any(i.id == "H14" and i.tai == 3 for i in all_triplets.items)
    gates = score_hand(context("11123456789995m", self_draw=True))
    assert [(i.id, i.tai) for i in gates.items] == [("H28", 13)]
    assert settle(context("11123456789995m", self_draw=True),
                  ScoringRules(hand_size=13)).payments == [-128, 384, -128, -128]


def test_hong_kong_flowers_and_robbing_kong() -> None:
    hand = context("123m 456m 789p 123s 55p", flowers=(34, 35, 36, 37))
    ids = [i.id for i in score_hand(hand).items]
    assert ids.count("H02") == 1 and ids.count("H11") == 1
    flower = replace(hand, flowers=tuple(range(34, 42)), win_tile=None,
                     flower_win=FlowerWin.EIGHT, loser=None)
    assert settle(flower, ScoringRules(hand_size=13)).payments == [-128, 384, -128, -128]
    robbed = replace(context("123m 456m 789p 123s 55p"), rob_kong=True)
    assert any(i.id == "H08" for i in score_hand(robbed).items)
    # 搶槓 is a discard win: the player who added the kong pays (4 faan -> 2 x 16).
    assert settle(robbed, ScoringRules(hand_size=13)).payments == [-32, 32, 0, 0]


def test_game_does_not_offer_under_three_faan_win() -> None:
    game = new_game(5, rules=ScoringRules(hand_size=13))
    game.hands[game.dealer] = sorted(tiles.parse("123m 456m 789p 111s 55s"))
    game.last_draw = tiles.parse("5s")[0]
    game.n_discards[game.dealer] = 1
    game.draw_source = Source.WALL
    game.flowers[game.dealer] = [35]  # a non-matching flower removes 無花
    assert Action(ActionType.HU) not in get_legal_actions(game, game.dealer)


def test_hong_kong_dealer_rotates_after_draw_or_win() -> None:
    match = new_match(rounds=1, rules=ScoringRules(hand_size=13))
    for _ in range(4):
        game = new_game(10, dealer=match.dealer, rules=match.rules)
        game.phase = Phase.ENDED
        game.result = {"kind": "DRAW", "payments": [0] * 4}
        match = finish_hand(match, game)
    assert match.finished and match.dealer_streak == 0


def test_rule_ai_can_pursue_thirteen_orphans_and_finish_games() -> None:
    hand = tiles.to_counts(tiles.parse("19m 19s 19p 東南西北中發白 2m"))
    table = {t: (4, []) for t in range(34) if hand[t]}
    _with_orphan_paths(hand, table)
    assert table[tiles.parse("2m")[0]][0] == 0
    assert set(table[tiles.parse("2m")[0]][1]) == set(
        tiles.parse("19m 19s 19p 東南西北中發白"))
    assert isinstance(create_agent(5, hand_size=13), RuleAgent)
    for seed in range(5):
        game = new_game(seed, rules=ScoringRules(hand_size=13))
        bots = [create_agent(3, seed + p, hand_size=13) for p in range(4)]
        for _ in range(400):
            if game.phase is Phase.ENDED:
                break
            p = acting_players(game)[0]
            game, _ = apply_action(game, p, bots[p].act(game, p, get_legal_actions(game, p)))
        assert game.phase is Phase.ENDED
        assert sum(game.scores) == 0
