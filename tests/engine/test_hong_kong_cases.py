"""Hong Kong 13-tile reference cases: one hand per fan, and how each is paid.

The fan table follows the Hong Kong rules (三番起糊 / 封頂 / 半辣上).  Every
case here is a concrete hand, so a change in the scorer shows up as a diff on
the case instead of a quiet drift.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from engine import tiles
from engine.game import GameState, declare_bao, new_game
from engine.hand import Meld, MeldType
from engine.score import FlowerWin, ScoringRules, WinContext, score_hand, settle

HK = ScoringRules(hand_size=13)


def context(text: str, melds: tuple[Meld, ...] = (), **kw) -> WinContext:
    """A Hong Kong win context for the given hand (win tile included)."""
    hand = tiles.parse(text)
    base = dict(
        winner=1, dealer=0, dealer_streak=0, seat_wind=1, round_wind=0,
        concealed=tuple(hand), melds=melds, flowers=(),
        win_tile=hand[-1], loser=0, self_draw=False, hand_size=13,
    )
    base.update(kw)
    return WinContext(**base)  # type: ignore[arg-type]


def fan_ids(ctx: WinContext) -> list[str]:
    return sorted(i.id for i in score_hand(ctx).items)


# ---------------------------------------------------------------------------
# 判例: one hand per fan
# ---------------------------------------------------------------------------

CASES: list[tuple[str, str, dict, list[str]]] = [
    # name, hand, context overrides, expected fan ids
    ("平糊", "123m 456m 789p 123s 55p", {}, ["H01", "H03", "H10"]),
    ("正花", "123m 456m 789p 123s 55p", {"flowers": (35,)}, ["H01", "H02", "H10"]),
    ("花槓", "123m 456m 789p 123s 55p",
     {"flowers": (34, 35, 36, 37)}, ["H01", "H02", "H10", "H11"]),
    ("自摸", "123m 456m 789p 123s 55p", {"self_draw": True},
     ["H01", "H03", "H04", "H10"]),
    ("搶槓", "123m 456m 789p 123s 55p", {"rob_kong": True},
     ["H01", "H03", "H08", "H10"]),
    # 海底撈月 is winning on the last tile drawn, so it comes with 自摸.
    ("海底撈月", "123m 456m 789p 123s 55p", {"last_tile": True, "self_draw": True},
     ["H01", "H03", "H04", "H09", "H10"]),
    ("三元牌", "中中中 123m 456m 789p 55s", {}, ["H03", "H05", "H10"]),
    ("門風刻", "南南南 123m 456m 789p 55s", {}, ["H03", "H06", "H10"]),
    ("圈風刻", "東東東 123m 456m 789p 55s", {}, ["H03", "H07", "H10"]),
    ("混一色", "123m 456m 789m 中中中 東東", {}, ["H03", "H05", "H10", "H13"]),
    ("對對糊", "111m 222m 333p 444p 55s", {"win_tile": tiles.parse("3p")[0]},
     ["H03", "H10", "H14"]),
    ("小三元", "中中中 發發發 白白 123m 456m", {},
     ["H03", "H05", "H05", "H10", "H13", "H15"]),
    ("花么", "111m 999m 999p 中中中 東東", {},
     ["H03", "H05", "H10", "H14", "H16", "H19"]),
    ("四暗刻", "111m 222m 333m 444m 55s", {"self_draw": True},
     ["H03", "H04", "H10", "H14", "H19"]),
    ("清一色", "111m 222m 333m 444m 55m", {},
     ["H03", "H10", "H14", "H18", "H19"]),
    # limit hands: priced on their own
    # 大三元 stacks with the fans it already contains (5 + 3 x 1).
    ("大三元", "中中中 發發發 白白白 123m 東東", {},
     ["H03", "H05", "H05", "H05", "H10", "H13", "H17"]),
    ("全番子", "東東東 南南南 中中中 發發發 白白", {}, ["H20"]),
    ("大四喜", "東東東 南南南 西西西 北北北 55m", {}, ["H21"]),
    ("清么九", "111m 999m 111p 999p 11s", {}, ["H23"]),
    ("十三么", "119m 19s 19p 東南西北中發白", {}, ["H27"]),
    ("九子連環", "11123456789995m", {}, ["H28"]),
]


@pytest.mark.parametrize("name,hand,overrides,expected", CASES,
                         ids=[c[0] for c in CASES])
def test_reference_case(name: str, hand: str, overrides: dict, expected: list[str]) -> None:
    ctx = context(hand, **overrides)
    assert fan_ids(ctx) == expected, name


def test_limit_hands_are_scored_alone() -> None:
    """A 封頂 hand is priced by itself; the other fans do not stack on top."""
    for hand in ("東東東 南南南 西西西 北北北 55m",  # 大四喜
                 "東東東 南南南 中中中 發發發 白白",  # 全番子
                 "119m 19s 19p 東南西北中發白",  # 十三么
                 "11123456789995m"):  # 九子連環
        items = score_hand(context(hand)).items
        assert len(items) == 1, hand
        assert items[0].tai >= 10, hand


def test_eighteen_arhats_needs_four_kongs() -> None:
    """十八羅漢 is four kongs plus a pair."""
    melds = tuple(Meld(MeldType.AN_KONG, (t, t, t, t))
                   for t in tiles.parse("1m 2m 3m 4m"))
    ctx = context("55m", melds=melds)
    assert fan_ids(ctx) == ["H22"]


def test_flower_win_cases() -> None:
    """七花 / 八花 are flower wins, priced on their own."""
    seven = context("123m 456m 789p 123s 55p", flowers=tuple(range(34, 41)),
                    win_tile=None, flower_win=FlowerWin.ROB_HELD_SEVEN, loser=None)
    assert fan_ids(seven) == ["H29"]
    assert score_hand(seven).tai == 3
    eight = replace(seven, flowers=tuple(range(34, 42)),
                    flower_win=FlowerWin.EIGHT)
    assert score_hand(eight).tai == 10


def test_heavenly_earthly_and_human_wins_are_limit_hands() -> None:
    heaven = context("123m 456m 789p 123s 55p", heavenly=True)
    assert fan_ids(heaven) == ["H24"]
    human = context("123m 456m 789p 123s 55p", earthly=True)
    assert fan_ids(human) == ["H26"]
    earth = context("123m 456m 789p 123s 55p", human=True, deal_tenpai=True)
    assert fan_ids(earth) == ["H25"]


# ---------------------------------------------------------------------------
# payment: self draw, 全銃, 半銃, 搶槓
# ---------------------------------------------------------------------------

def test_self_draw_takes_one_share_from_each_of_the_other_three() -> None:
    ctx = context("123m 456m 789p 123s 55p", self_draw=True)
    st = settle(ctx, HK)
    assert st.payments == [-16, 48, -16, -16]
    assert st.payers == [0, 2, 3]


def test_full_rob_takes_two_shares_from_the_discarder() -> None:
    ctx = context("123m 456m 789p 123s 55p")
    st = settle(ctx, HK)
    assert st.payments == [-16, 16, 0, 0]
    assert st.payers == [0]


def test_half_rob_spreads_the_discard_win_over_three_players() -> None:
    """半銃: the discarder pays two shares, the other two pay one each."""
    rules = replace(HK, hk_discard_mode="half")
    ctx = context("123m 456m 789p 123s 55p")
    st = settle(ctx, rules)
    assert st.payments == [-16, 32, -8, -8]
    assert st.payers == [0, 2, 3]


def test_robbing_a_kong_is_paid_by_the_player_who_added_it() -> None:
    """搶槓 counts as a discard win, so the kong adder pays."""
    ctx = context("123m 456m 789p 123s 55p", rob_kong=True)
    assert "H08" in fan_ids(ctx)
    assert settle(ctx, HK).payments == [-32, 32, 0, 0]


def test_a_discard_win_without_a_discarder_is_rejected() -> None:
    ctx = context("123m 456m 789p 123s 55p", loser=None)
    with pytest.raises(ValueError, match="discarder"):
        settle(ctx, HK)


def test_an_unknown_discard_mode_is_rejected() -> None:
    rules = replace(HK, hk_discard_mode="halfway")
    with pytest.raises(ValueError, match="full or half"):
        settle(context("123m 456m 789p 123s 55p"), rules)


# ---------------------------------------------------------------------------
# 包牌責任
# ---------------------------------------------------------------------------

def test_bao_pays_the_whole_self_draw() -> None:
    """A player who covers someone else pays the whole win; the other two pay nothing."""
    ctx = context("123m 456m 789p 123s 55p", self_draw=True, bao_by=3)
    st = settle(ctx, HK)
    assert st.payments == [0, 48, 0, -48]
    assert st.payers == [3]


def test_bao_does_not_cover_a_discard_win_by_default() -> None:
    """The Hong Kong rule book limits 包 to a self draw."""
    ctx = context("123m 456m 789p 123s 55p", bao_by=3)
    st = settle(ctx, HK)
    assert st.payments == [-16, 16, 0, 0]
    assert st.payers == [0]


def test_bao_can_cover_a_discard_win_on_a_table_that_asks_for_it() -> None:
    rules = replace(HK, hk_bao_covers_discard=True)
    ctx = context("123m 456m 789p 123s 55p", bao_by=3)
    st = settle(ctx, rules)
    assert st.payments == [0, 16, 0, -16]


def test_bao_covers_a_half_rob_win_completely() -> None:
    rules = replace(HK, hk_discard_mode="half", hk_bao_covers_discard=True)
    ctx = context("123m 456m 789p 123s 55p", bao_by=3)
    st = settle(ctx, rules)
    assert st.payments == [0, 32, 0, -32]


# ---------------------------------------------------------------------------
# declare_bao
# ---------------------------------------------------------------------------

def _game_with_tenpai_seat(seed: int = 42) -> GameState:
    game = new_game(seed, rules=HK)
    # seat 2 waits on 5s; seat 1 waits on nothing
    game.hands[2] = sorted(tiles.parse("123m 456m 789p 123s 5s"))
    game.hands[1] = sorted(tiles.parse("123m 456m 789p 12s 56s"))
    return game


def test_declare_bao_needs_a_player_who_is_waiting() -> None:
    game = _game_with_tenpai_seat()
    covered = declare_bao(game, 0, 2)
    assert covered.bao == {2: 0}
    with pytest.raises(ValueError, match="not waiting"):
        declare_bao(game, 0, 1)


def test_declare_bao_rejects_duplicates_and_impossible_offers() -> None:
    game = _game_with_tenpai_seat()
    covered = declare_bao(game, 0, 2)
    with pytest.raises(ValueError, match="already covered"):
        declare_bao(covered, 1, 2)
    with pytest.raises(ValueError, match="your own win"):
        declare_bao(game, 2, 2)
    sixteen = new_game(42, rules=ScoringRules(hand_size=16))
    with pytest.raises(ValueError, match="13-tile"):
        declare_bao(sixteen, 0, 2)
    off = replace(HK, hk_bao=False)
    with pytest.raises(ValueError, match="does not allow"):
        declare_bao(new_game(42, rules=off), 0, 2)


def test_declare_bao_leaves_the_original_state_untouched() -> None:
    game = _game_with_tenpai_seat()
    covered = declare_bao(game, 0, 2)
    assert game.bao == {}
    assert covered.bao == {2: 0}
