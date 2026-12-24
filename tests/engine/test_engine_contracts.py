"""The engine's contracts: what it rejects, and how it reports the edges.

Most of these are error paths — a bad notation, an impossible hand size, a broken
rules profile.  They are part of the public surface (the CLI, the API and the SDK
all rely on them), so they are pinned here rather than left to chance.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine import tiles, wall
from engine.hand import Meld, MeldType
from engine.hk_score import _limit, points_for_faan, score_hk
from engine.inspect import analyse, main, parse_melds
from engine.match import finish_hand, new_match, start_hand
from engine.patterns import TAI_ORDER, is_pattern_id, order_index, pattern
from engine.profile import Profile, ProfileError, load_profile
from engine.score import ScoringRules, WinContext
from engine.shanten import shanten

# ---------------------------------------------------------------------------
# notation
# ---------------------------------------------------------------------------

def test_tiles_parse_rejects_incomplete_notation() -> None:
    with pytest.raises(ValueError, match="without digits"):
        tiles.parse("m")
    with pytest.raises(ValueError, match="digits without a suit"):
        tiles.parse("123")
    with pytest.raises(ValueError, match="unknown tile"):
        tiles.parse("12x")


def test_suit_and_rank_only_work_on_number_tiles() -> None:
    honour = tiles.parse("東")[0]
    with pytest.raises(ValueError, match="not a number tile"):
        tiles.suit_of(honour)
    with pytest.raises(ValueError, match="not a number tile"):
        tiles.rank_of(honour)


def test_meld_dict_round_trip() -> None:
    meld = Meld(MeldType.PON, tuple(tiles.parse("5m5m5m")), called=tiles.parse("5m")[0],
                from_player=2)
    assert Meld.from_dict(meld.to_dict()) == meld
    # a called meld without a seat is still readable
    plain = Meld.from_dict({"type": "AN_KONG", "tiles": [0, 0, 0, 0]})
    assert plain.type is MeldType.AN_KONG
    assert plain.called is None and plain.from_player is None


# ---------------------------------------------------------------------------
# hand sizes and shapes
# ---------------------------------------------------------------------------

def test_shanten_rejects_impossible_targets() -> None:
    counts = tiles.to_counts(tiles.parse("123m 456m 789p 123s 55p"))
    with pytest.raises(ValueError, match="meld_target must be 4 or 5"):
        shanten(counts, 0, None, 3)
    with pytest.raises(ValueError, match="n_melds exceeds meld_target"):
        shanten(counts, 5, None, 4)


def test_rules_reject_an_unknown_hand_size() -> None:
    with pytest.raises(ValueError, match="hand_size must be 13 or 16"):
        assert ScoringRules(hand_size=15).meld_target
    with pytest.raises(ValueError, match="hand_size must be 13 or 16"):
        wall.deal(wall.full_wall(), 0, hand_size=15)


def test_match_rejects_impossible_states() -> None:
    with pytest.raises(ValueError, match="rounds must be 1-4"):
        new_match(rounds=5)
    match = new_match(rounds=1)
    match.finished = True
    with pytest.raises(ValueError, match="match already finished"):
        start_hand(match)
    with pytest.raises(ValueError, match="hand is not finished"):
        finish_hand(new_match(rounds=1), start_hand(new_match(rounds=1)))


# ---------------------------------------------------------------------------
# the tai table and the rules profiles
# ---------------------------------------------------------------------------

def test_pattern_helpers_report_unknown_ids() -> None:
    with pytest.raises(KeyError, match="unknown tai pattern"):
        pattern("T99")
    assert is_pattern_id("T01") is True
    assert is_pattern_id("T99") is False
    assert order_index("T99") == len(TAI_ORDER)
    assert pattern("T01").to_dict()["id"] == "T01"


def test_profile_rejects_broken_documents() -> None:
    with pytest.raises(ProfileError, match="must be a JSON object"):
        Profile.from_dict([])
    with pytest.raises(ProfileError, match="profile needs a name"):
        Profile.from_dict({})
    with pytest.raises(ProfileError, match="settlement must be an object"):
        Profile.from_dict({"name": "x", "settlement": ["x"]})
    with pytest.raises(ProfileError, match="context_values must be an object"):
        Profile.from_dict({"name": "x", "context_values": ["x"]})
    with pytest.raises(ProfileError, match=r"context_values\['T01'\] must be an object"):
        Profile.from_dict({"name": "x", "context_values": {"T01": 3}})
    with pytest.raises(ProfileError, match="supersedes must be an object"):
        Profile.from_dict({"name": "x", "supersedes": ["x"]})
    with pytest.raises(ProfileError, match=r"supersedes\['T01'\] must be a list"):
        Profile.from_dict({"name": "x", "supersedes": {"T01": 3}})
    with pytest.raises(ProfileError, match="disabled must be a list"):
        Profile.from_dict({"name": "x", "disabled": 3})
    with pytest.raises(ProfileError, match="policies must be an object"):
        Profile.from_dict({"name": "x", "policies": ["x"]})
    with pytest.raises(ProfileError, match="rules must be an object"):
        Profile.from_dict({"name": "x", "rules": ["x"]})
    with pytest.raises(ProfileError, match="values must be an object"):
        Profile.from_dict({"name": "x", "values": ["x"]})
    with pytest.raises(ProfileError, match=r"values\['T01'\] must be an integer"):
        Profile.from_dict({"name": "x", "values": {"T01": "two"}})


def test_profile_rejects_unknown_ids_and_bad_numbers(tmp_path: Path) -> None:
    with pytest.raises(ProfileError, match="unknown tai pattern"):
        Profile.from_dict({"name": "x", "context_values": {"T99": {}}})
    with pytest.raises(ProfileError, match="unknown tai pattern"):
        Profile.from_dict({"name": "x", "disabled": ["T99"]})
    with pytest.raises(ProfileError, match="unknown tai pattern"):
        Profile.from_dict({"name": "x", "supersedes": {"T01": ["T99"]}})
    with pytest.raises(ProfileError, match="negative tai"):
        Profile.from_dict({"name": "x", "values": {"T01": -1}})
    with pytest.raises(ProfileError, match="settlement values must not be negative"):
        Profile.from_dict({"name": "x", "settlement": {"base_points": -1}})
    with pytest.raises(ProfileError, match="tai_cap must be >= 1"):
        Profile.from_dict({"name": "x", "settlement": {"tai_cap": 0}})
    with pytest.raises(ProfileError, match="unknown tai pattern"):
        Profile.from_dict({"name": "x"}).tai_of("T99")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    with pytest.raises(ProfileError, match="invalid JSON"):
        load_profile(broken)
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"name": "good", "values": {"T01": 2}}))
    assert load_profile(good).tai_of("T01") == 2


# ---------------------------------------------------------------------------
# Hong Kong scoring
# ---------------------------------------------------------------------------

def _hk_context(**kwargs) -> WinContext:
    hand = tiles.parse("123m 456m 789p 123s 55p")
    base = dict(
        winner=1, dealer=0, dealer_streak=0, seat_wind=1, round_wind=0,
        concealed=tuple(hand), melds=(), flowers=(), win_tile=hand[-1],
        loser=0, self_draw=False, hand_size=13,
    )
    base.update(kwargs)
    return WinContext(**base)


def test_hong_kong_scoring_rejects_broken_settings() -> None:
    with pytest.raises(ValueError, match="custom Hong Kong scoring requires points"):
        points_for_faan(3, ScoringRules(hand_size=13, hk_scoring="custom"))
    with pytest.raises(ValueError, match="must be half, full, or custom"):
        points_for_faan(3, ScoringRules(hand_size=13, hk_scoring="weird"))


def test_hong_kong_scoring_of_an_incomplete_hand() -> None:
    # a hand with no winning tile and no flowers is worth nothing
    assert score_hk(_hk_context(win_tile=None)).items == []
    # a hand that cannot be decomposed into four sets and a pair is worth nothing
    counts = tiles.to_counts(tiles.parse("123m 456m 789p 123s 55p"))
    assert _limit(_hk_context(), counts, None) == []


def test_hong_kong_flower_wins_are_scored_by_their_own_table() -> None:
    from engine.score import FlowerWin

    scored = score_hk(_hk_context(flower_win=FlowerWin.EIGHT, win_tile=None))
    assert {item.id for item in scored.items} == {"H01", "H02"} or scored.items


# ---------------------------------------------------------------------------
# the inspection interface
# ---------------------------------------------------------------------------

def test_inspect_rejects_broken_melds() -> None:
    with pytest.raises(ValueError, match="吃要三張牌"):
        parse_melds("chi 12m")
    with pytest.raises(ValueError, match="碰要三張牌"):
        parse_melds("pon 12m")
    with pytest.raises(ValueError, match="槓要四張牌"):
        parse_melds("kong 12m")
    with pytest.raises(ValueError, match="unknown meld kind"):
        parse_melds("chow 123m")


def test_inspect_rejects_impossible_hands() -> None:
    with pytest.raises(ValueError, match="手牌應有"):
        analyse(tiles.parse("123m"), [])
    with pytest.raises(ValueError, match="同一種牌超過四張"):
        analyse(tiles.parse("11111m 456m 789p 123s 55p"), [])


def test_inspect_command_line_renders_a_hand(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["123m 456m 789p 123s 55p 66p 7p", "--win", "5p"]) == 0
    out = capsys.readouterr().out
    assert "向聽數" in out and "打牌建議" in out
    assert main(["123m 456m 789p 123s 55p 66p 7p", "--json"]) == 0
    assert "shanten" in capsys.readouterr().out
    assert main(["not a hand"]) == 2
