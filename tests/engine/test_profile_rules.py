"""The game-level rule switches that a rules profile carries.

Added in this fork: a profile may switch the game rules, not only the tai table —
最低台數 (`min_tai`), 一炮多聞 (`double_ron`), 過水 (`guoshui_blocks_self_draw`)
and 八仙過海 (`baxian_standalone_win`).
"""

from __future__ import annotations

import json

import pytest

from engine import tiles
from engine.actions import Action, ActionType
from engine.game import GameState, Phase, Source, apply_action, get_legal_actions
from engine.profile import get_profile
from engine.score import ScoringRules

P = tiles.parse
A = ActionType
FILLER = "東南西北中發白東南西北中發白"
# tenpai 16-tile hand waiting on 6s (kanchan), worth 門清 + 平胡
TENPAI_6S = "123m 456m 789m 111p 57s 東東"


@pytest.fixture
def make_profile(tmp_path, monkeypatch):
    """Create a rules profile on disk and make it loadable by name."""
    import engine.profile as profile_module

    def make(name: str, **data) -> str:
        payload = {"name": name, **data}
        (tmp_path / f"{name}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        monkeypatch.setenv("MAIJONG_PROFILE_DIR", str(tmp_path))
        profile_module._CACHE.clear()
        get_profile(name)  # fail fast on a malformed profile
        return name

    yield make
    profile_module._CACHE.clear()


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
    return GameState(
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
        rules=rules or ScoringRules(),
        **kw,
    )


def act(s: GameState, p: int, t: ActionType, tile: str | None = None) -> GameState:
    a = Action(t, P(tile)[0] if tile else None)
    s, _ = apply_action(s, p, a)
    return s


def legal_types(s: GameState, p: int) -> set[ActionType]:
    return {a.type for a in get_legal_actions(s, p)}


# ------------------------------------------------------------------ 最低台數


def test_min_tai_blocks_a_hand_that_is_too_small(make_profile):
    name = make_profile("min-tai", rules={"min_tai": 3})
    s = build(
        ["123m 456m 789m 111p 東東 6s", TENPAI_6S, FILLER[:16], FILLER[:16]],
        rules=ScoringRules(100, 50, None, name),
    )
    s = act(s, 0, A.DISCARD, "6s")
    # the hand is worth 門清 + 中洞 = 2 台, below the 3 台 minimum
    assert A.HU not in legal_types(s, 1)


def test_min_tai_allows_a_hand_that_reaches_it(make_profile):
    name = make_profile("min-tai", rules={"min_tai": 2})
    s = build(
        ["123m 456m 789m 111p 東東 6s", TENPAI_6S, FILLER[:16], FILLER[:16]],
        rules=ScoringRules(100, 50, None, name),
    )
    s = act(s, 0, A.DISCARD, "6s")
    assert A.HU in legal_types(s, 1)


def test_zero_min_tai_lets_every_hand_win(make_profile):
    name = make_profile("no-min-tai", rules={"min_tai": 0})
    s = build(
        ["123m 456m 789m 111p 東東 6s", TENPAI_6S, FILLER[:16], FILLER[:16]],
        rules=ScoringRules(100, 50, None, name),
    )
    s = act(s, 0, A.DISCARD, "6s")
    assert A.HU in legal_types(s, 1)


# ------------------------------------------------------------------ 一炮多聞


def test_double_ron_lets_every_player_win(make_profile):
    name = make_profile("double-ron", rules={"double_ron": True})
    s = build(
        ["123m 456m 789m 111p 東東 6s", TENPAI_6S, TENPAI_6S, FILLER[:16]],
        rules=ScoringRules(100, 50, None, name),
    )
    s = act(s, 0, A.DISCARD, "6s")
    assert s.phase is Phase.RESPONSE and set(s.pending_responses) == {1, 2}
    s = act(s, 1, A.HU)
    s = act(s, 2, A.HU)
    assert s.result["winners"] == [1, 2]
    assert s.result["winner"] == 1  # the closest winner keeps the upstream shape
    # both winners are paid by the discarder
    assert s.result["payments"][0] < 0
    assert s.result["payments"][1] > 0 and s.result["payments"][2] > 0


def test_without_double_ron_the_closest_player_wins(make_profile):
    name = make_profile("single-ron", rules={"double_ron": False})
    s = build(
        ["123m 456m 789m 111p 東東 6s", TENPAI_6S, TENPAI_6S, FILLER[:16]],
        rules=ScoringRules(100, 50, None, name),
    )
    s = act(s, 0, A.DISCARD, "6s")
    s = act(s, 1, A.HU)
    s = act(s, 2, A.HU)
    assert s.result["winner"] == 1
    assert "winners" not in s.result


# ------------------------------------------------------------------ 過水


def test_guoshui_blocks_a_later_self_draw(make_profile):
    name = make_profile("guoshui", rules={"guoshui_blocks_self_draw": True})
    s = build(
        ["123m 456m 789m 111p 東東 6s", TENPAI_6S, FILLER[:16], FILLER[:16]],
        wall="6s" + FILLER,
        rules=ScoringRules(100, 50, None, name),
    )
    s = act(s, 0, A.DISCARD, "6s")
    s = act(s, 1, A.PASS)
    assert s.passed_win[1] and s.turn == 1
    # seat 1 drew the 6s that completes their hand, but 過水 forbids it
    assert s.last_draw == P("6s")[0]
    assert A.HU not in legal_types(s, 1)


def test_without_the_switch_a_self_draw_after_guoshui_is_allowed(make_profile):
    name = make_profile("no-guoshui", rules={"guoshui_blocks_self_draw": False})
    s = build(
        ["123m 456m 789m 111p 東東 6s", TENPAI_6S, FILLER[:16], FILLER[:16]],
        wall="6s" + FILLER,
        rules=ScoringRules(100, 50, None, name),
    )
    s = act(s, 0, A.DISCARD, "6s")
    s = act(s, 1, A.PASS)
    assert s.last_draw == P("6s")[0]
    assert A.HU in legal_types(s, 1)


# ------------------------------------------------------------------ 八仙過海


def test_baxian_standalone_win_can_be_switched_off(make_profile):
    name = make_profile("no-baxian", rules={"baxian_standalone_win": False})
    s = build(
        ["9s 123m 456m 789m 111p 東東 中", FILLER[:16], FILLER[:16], FILLER[:16]],
        wall="竹 東 北",
        flowers=["春夏秋冬梅蘭菊", "", "", ""],
        turn=3,
        rules=ScoringRules(100, 50, None, name),
    )
    s.hands[3] = sorted(P("1s 123m 456m 789m 111p 東東 中"))
    s = act(s, 3, A.DISCARD, "1s")
    # seat 0 draws the 8th flower, but 八仙過海 is not a win by itself here
    assert s.result is None or s.result.get("kind") != "HU"
    assert len(s.flowers[0]) == 8


def test_baxian_is_a_win_by_default():
    s = build(
        ["9s 123m 456m 789m 111p 東東 中", FILLER[:16], FILLER[:16], FILLER[:16]],
        wall="竹 東 北",
        flowers=["春夏秋冬梅蘭菊", "", "", ""],
        turn=3,
    )
    s.hands[3] = sorted(P("1s 123m 456m 789m 111p 東東 中"))
    s = act(s, 3, A.DISCARD, "1s")
    assert s.result and s.result["flower_win"] == "EIGHT"
