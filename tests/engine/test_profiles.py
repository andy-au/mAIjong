"""Rules-profile tests: the standard tai table, and the profile machinery itself.

`tests/engine/test_score.py` is the frozen regression baseline of the upstream tai
table (the "maijong-compat" profile).  This module covers the platform's default
profile ("taiwan-standard") and the loading/validation of profiles in general.
"""

from __future__ import annotations

import json

import pytest

from engine import tiles
from engine.hand import Meld, MeldType
from engine.profile import (
    DEFAULT_PROFILE,
    Profile,
    ProfileError,
    available_profiles,
    get_profile,
    load_profile,
)
from engine.score import ScoringRules, WinContext, flower_items, score_hand, settle

P = tiles.parse
EAST, SOUTH, WEST, NORTH = 0, 1, 2, 3

STANDARD = get_profile(DEFAULT_PROFILE)
COMPAT = get_profile("maijong-compat")


def meld(kind: MeldType, text: str) -> Meld:
    ts = tuple(P(text))
    return Meld(kind, ts, called=ts[0] if kind is not MeldType.AN_KONG else None)


def ctx(
    concealed: str,
    win: str | None,
    *,
    melds: tuple[Meld, ...] = (),
    flowers: str = "",
    seat: int = SOUTH,
    round_wind: int = EAST,
    winner: int = 1,
    dealer: int = 0,
    streak: int = 0,
    **kw,
) -> WinContext:
    hand = P(concealed)
    win_tile = None
    if win is not None:
        win_tile = P(win)[0]
        hand.append(win_tile)
    self_draw = kw.pop("self_draw", False)
    loser = kw.pop("loser", None if self_draw else 2)
    return WinContext(
        winner=winner,
        dealer=dealer,
        dealer_streak=streak,
        seat_wind=seat,
        round_wind=round_wind,
        concealed=tuple(sorted(hand)),
        melds=melds,
        flowers=tuple(P(flowers)) if flowers else (),
        win_tile=win_tile,
        loser=loser,
        self_draw=self_draw,
        tile_from_other=kw.pop("tile_from_other", not self_draw),
        **kw,
    )


def ids(c: WinContext, profile=STANDARD) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in score_hand(c, profile).items:
        out[i.id] = out.get(i.id, 0) + i.tai
    return out


# ---------------------------------------------------------------- the profiles


def test_both_profiles_are_available():
    assert DEFAULT_PROFILE == "taiwan-standard"
    names = available_profiles()
    assert "taiwan-standard" in names and "maijong-compat" in names


def test_default_profile_is_used_when_none_is_given():
    c = ctx("東東東 西西西 中中中 白白白 發發 北北", "北", seat=WEST)
    assert score_hand(c).items == score_hand(c, STANDARD).items


def test_profiles_differ_where_the_rules_differ():
    # 字一色: 16 台 in the standard table, 8 in the compat table
    c = ctx("東東東 西西西 中中中 白白白 發發 北北", "北", seat=WEST)
    assert ids(c)["T23"] == 16
    assert ids(c, COMPAT)["T23"] == 8


# ---------------------------------------------------------------- the standard table


def test_standard_all_honors_is_sixteen():
    c = ctx("東東東 西西西 中中中 白白白 發發 北北", "北", seat=WEST)
    got = ids(c)
    assert got["T23"] == 16
    assert "T29" not in got  # 字一色 replaces 碰碰胡


def test_standard_earth_ting_is_eight_and_replaces_declared_ting():
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", self_draw=True,
            declared_ting=True, earth_ting=True)
    got = ids(c)
    # 地聽 (8 tai) replaces 宣告聽牌 and 門清 — being tenpai from the start says
    # more than having announced it.
    assert got == {"T18": 8, "T04": 1}
    assert "T03" not in got
    assert "T05" not in got


def test_standard_heavenly_replaces_menzen_tsumo():
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", heavenly=True, self_draw=True,
            winner=0, dealer=0)
    assert ids(c) == {"T15": 24}
    # the compat profile keeps the upstream behaviour (天胡 stacks with 門清自摸)
    assert ids(c, COMPAT) == {"T15": 24, "T06": 3}


def test_standard_pinghu_allows_chi():
    exposed = ctx("456m 789p 234s 67s 55p", "8s", melds=(meld(MeldType.CHI, "123m"),))
    assert ids(exposed) == {"T30": 2}
    assert ids(exposed, COMPAT).get("T30") == 2
    concealed = ctx("123m 456m 789p 234s 67s 55p", "8s")
    assert ids(concealed)["T30"] == 2


def test_standard_pinghu_rejects_three_waits():
    # 6667 waits on 5, 7 and 8, even if 5 or 8 makes five sequences.
    for win in ("5s", "7s", "8s"):
        assert "T30" not in ids(ctx("123m 456m 123p 789p 6667s", win))
        exposed = ctx("456m 123p 789p 6667s", win, melds=(meld(MeldType.CHI, "123m"),))
        assert "T30" not in ids(exposed)


def test_standard_flowers_do_not_stack_but_the_flag_allows_it():
    items = flower_items(tuple(P("春夏秋冬梅")), EAST, STANDARD)
    assert [(i.id, i.tai) for i in items] == [("T11", 2), ("T10", 1)]
    stacking = Profile.from_dict(
        {
            "name": "stack-flowers",
            "values": STANDARD.to_dict()["values"],
            "policies": {"huagang_stacks_zhenghua": True},
        }
    )
    stacked = flower_items(tuple(P("春夏秋冬梅")), EAST, stacking)
    assert [(i.id, i.tai) for i in stacked] == [("T11", 2), ("T10", 1), ("T10", 1)]


def test_settlement_follows_the_rules_profile():
    c = ctx("東東東 西西西 中中中 白白白 發發 北北", "北", seat=WEST, winner=1, dealer=0)
    standard = settle(c, ScoringRules(100, 50, None, "taiwan-standard"))
    compat = settle(c, ScoringRules(100, 50, None, "maijong-compat"))
    assert standard.tai_by_payer[2] == compat.tai_by_payer[2] + 8


# ------------------------------------------------------- ready from the deal


def test_standard_deal_tenpai_gives_earth_ting_to_the_others():
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", deal_tenpai=True)
    got = ids(c)
    assert got["T18"] == 8
    assert "T05" not in got  # 地聽 replaces 門清
    # the compat profile has no 起手聽牌 rule
    assert "T18" not in ids(c, COMPAT)


def test_standard_deal_tenpai_gives_heavenly_ting_to_the_dealer():
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", deal_tenpai=True, winner=0, dealer=0)
    got = ids(c)
    assert got["T39"] == 16
    assert "T18" not in got
    # upstream has no 天聽 at all
    assert "T39" not in ids(c, COMPAT)


def test_heavenly_ting_replaces_heavenly_hand():
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", deal_tenpai=True, winner=0, dealer=0,
            heavenly=True)
    assert ids(c) == {"T15": 24, "T30": 2}


def test_earthly_hand_replaces_earth_ting():
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", deal_tenpai=True, earthly=True)
    assert ids(c) == {"T16": 16, "T30": 2}


# ------------------------------------------------------- the last discard


def test_standard_last_discard_is_the_last_discard():
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", river_tile=True, last_tile=True)
    got = ids(c)
    assert got["T40"] == 1
    assert "T38" not in got  # 河底撈魚 replaces 海底撈月
    # upstream paid 海底撈月 for it
    assert ids(c, COMPAT) == {"T05": 1, "T30": 2, "T38": 1}


def test_standard_self_draw_of_the_last_tile_is_the_last_tile_draw():
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", last_tile=True)
    got = ids(c)
    assert got["T38"] == 1
    assert "T40" not in got


# ---------------------------------------------------------------- the machinery


def test_unknown_pattern_id_is_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"name": "bad", "values": {"T99": 3}}), encoding="utf-8")
    with pytest.raises(ProfileError):
        load_profile(path)


def test_unknown_policy_is_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps({"name": "bad", "policies": {"no_such_policy": True}}), encoding="utf-8"
    )
    with pytest.raises(ProfileError):
        load_profile(path)


def test_supersede_cycles_are_rejected(tmp_path):
    path = tmp_path / "cycle.json"
    path.write_text(
        json.dumps(
            {
                "name": "cycle",
                "supersedes": {"T05": ["T06"], "T06": ["T05"]},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ProfileError):
        load_profile(path)


def test_unknown_profile_name_is_rejected():
    with pytest.raises(ProfileError):
        get_profile("no-such-profile")


def test_disabled_pattern_does_not_count(tmp_path):
    path = tmp_path / "no-pinghu.json"
    path.write_text(
        json.dumps({"name": "no-pinghu", "disabled": ["T30"]}), encoding="utf-8"
    )
    profile = load_profile(path)
    c = ctx("123m 456m 789p 234s 67s 55p", "8s")
    assert ids(c, profile) == {"T05": 1}


def test_value_override_changes_the_tai(tmp_path):
    path = tmp_path / "cheap.json"
    path.write_text(json.dumps({"name": "cheap", "values": {"T30": 8}}), encoding="utf-8")
    profile = load_profile(path)
    c = ctx("123m 456m 789p 234s 67s 55p", "8s")
    assert ids(c, profile)["T30"] == 8


def test_context_value_applies_only_in_its_context():
    # the compat table pays 自摸 2 台 while 地聽 is in force
    c = ctx("123m 456m 789p 234s 67s 55p", "8s", self_draw=True,
            declared_ting=True, earth_ting=True)
    assert ids(c, COMPAT)["T04"] == 2
    assert ids(c, STANDARD)["T04"] == 1
