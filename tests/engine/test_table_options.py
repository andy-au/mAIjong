"""Optional Taiwanese table rules affect legal wins and actual payments."""

import pytest

from engine import tiles
from engine.actions import Action, ActionType
from engine.game import IllegalAction, Source, apply_action, get_legal_actions, new_game
from engine.hu import is_ligu_complete
from engine.score import ScoringRules

LIGU = "11m 22m 33m 44p 55p 66s 東東 中中中"


def hand(rules: ScoringRules, text: str):
    game = new_game(seed=3, rules=rules)
    game.hands[0] = sorted(tiles.parse(text))
    game.turn = 0
    game.dealer = 0
    game.last_draw = tiles.parse("中")[0]
    game.draw_source = Source.WALL
    game.n_discards = [0] * 4
    game.n_draws = [0] * 4
    return game


def test_ligu_is_a_real_optional_win_with_configured_payment() -> None:
    counts = tiles.to_counts(tiles.parse(LIGU))
    assert is_ligu_complete(counts)
    off = hand(ScoringRules(), LIGU)
    assert Action(ActionType.HU) not in get_legal_actions(off, 0)

    on = hand(ScoringRules(base_points=200, tai_points=30, ligu=True), LIGU)
    assert Action(ActionType.HU) in get_legal_actions(on, 0)
    won, _ = apply_action(on, 0, Action(ActionType.HU))
    assert won.result is not None
    items = {item["id"]: item["tai"] for item in won.result["tai_breakdown"]}
    assert items["T41"] == 8
    tai = won.result["tai_by_payer"]["1"]
    assert won.result["payments"][1] == -(200 + tai * 30)


def test_ligu_wait_can_be_declared() -> None:
    waiting = LIGU.replace("中中中", "中中 9s")
    off = hand(ScoringRules(), waiting)
    ligu_without_migi = hand(ScoringRules(ligu=True), waiting)
    on = hand(ScoringRules(migi_rounds=1, ligu=True), waiting)
    ready = Action(ActionType.TING, tiles.parse("9s")[0])
    assert ready not in get_legal_actions(off, 0)
    assert ready not in get_legal_actions(ligu_without_migi, 0)
    assert ready in get_legal_actions(on, 0)


def test_ligu_can_win_on_another_players_discard() -> None:
    game = new_game(seed=7, rules=ScoringRules(ligu=True))
    winning_tile = tiles.parse("中")[0]
    game.hands[0] = sorted([*game.hands[0][:-1], winning_tile])
    game.hands[1] = sorted(tiles.parse(LIGU.replace("中中中", "中中")))
    game.turn = 0
    game.last_draw = winning_tile
    game, _ = apply_action(game, 0, Action(ActionType.DISCARD, winning_tile))
    assert Action(ActionType.HU) in get_legal_actions(game, 1)
    game, _ = apply_action(game, 1, Action(ActionType.HU))
    for seat in list(game.pending_responses):
        if seat != 1:
            game, _ = apply_action(game, seat, Action(ActionType.PASS))
    assert game.result is not None and game.result["winner"] == 1
    assert "T41" in {item["id"] for item in game.result["tai_breakdown"]}


def test_migi_first_or_first_two_circuits() -> None:
    waiting = "123m 456m 789m 111p 57s 東東 9p"
    ready = Action(ActionType.TING, tiles.parse("9p")[0])
    first = hand(ScoringRules(migi_rounds=1), waiting)
    assert ready in get_legal_actions(first, 0)
    off = hand(ScoringRules(), waiting)
    assert ready not in get_legal_actions(off, 0)
    with pytest.raises(IllegalAction):
        apply_action(off, 0, ready)
    declared, _ = apply_action(first, 0, ready)
    assert declared.migi[0]

    after_one = hand(ScoringRules(migi_rounds=1), waiting)
    after_one.n_discards = [1] * 4
    assert ready not in get_legal_actions(after_one, 0)

    second = hand(ScoringRules(migi_rounds=2), waiting)
    second.n_discards = [1] * 4
    declared, _ = apply_action(second, 0, ready)
    assert declared.migi[0]

    after_two = hand(ScoringRules(migi_rounds=2), waiting)
    after_two.n_discards = [2] * 4
    assert ready not in get_legal_actions(after_two, 0)

    called = hand(ScoringRules(migi_rounds=2), waiting)
    called.any_call = True
    assert ready not in get_legal_actions(called, 0)


def test_migi_prices_at_eight_tai_instead_of_deal_ready() -> None:
    game = hand(ScoringRules(migi_rounds=1), "123m 456m 789m 111p 567s 東東")
    game.last_draw = tiles.parse("6s")[0]
    game.n_discards[0] = 1
    game.n_draws[0] = 1
    game.declared_ting[0] = True
    game.migi[0] = True
    game.deal_tenpai[0] = True
    won, _ = apply_action(game, 0, Action(ActionType.HU))
    assert won.result is not None
    ids = {item["id"]: item["tai"] for item in won.result["tai_breakdown"]}
    assert ids["T42"] == 8
    assert "T18" not in ids and "T39" not in ids and "T03" not in ids

