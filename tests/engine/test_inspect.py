"""The hand inspector: the core of the validation interfaces."""

from __future__ import annotations

import pytest

from engine import tiles
from engine.hand import MeldType
from engine.inspect import analyse, main, parse_melds


def hand(text: str) -> list[int]:
    return tiles.parse(text)


def test_a_tenpai_hand_lists_its_waits():
    """A hand of 3n+1 tiles that waits on two kinds."""
    result = analyse(hand("123m 456m 789m 123p 55p 99s"))
    assert result["shanten"] == 0
    assert {w["tile"] for w in result["waits"]} == {tiles.parse("9s")[0],
                                                    tiles.parse("5p")[0]}
    for w in result["waits"]:
        assert w["live"] == 2  # two copies of each kind are in the hand


def test_a_hand_of_3n2_tiles_is_ranked_by_discard():
    """A hand before a discard: the best discards come first."""
    result = analyse(hand("123m 456m 789m 123p 11p 55p 9s"))
    assert result["shanten"] == 0
    best = result["discards"][0]
    assert best["shanten_after"] == 0
    assert best["waits"]
    assert best["live"] > 0
    # the ranking is by shanten, then by the number of live effective tiles
    shantens = [d["shanten_after"] for d in result["discards"]]
    assert shantens == sorted(shantens)


def test_the_inspector_knows_what_the_melds_hold():
    """A pon of a kind takes its copies out of the wall.

    The 1m of the hand would pair with the 1m of the pon, but the pon already
    holds three of the four copies, so the wall has none left: the hand waits
    on the 2m instead (1m2m3m plus a pair of 3m).
    """
    melds = parse_melds("pon 1m")
    result = analyse(hand("1m 3m 3m 3m 4m 4m 4m 5m 5m 5m 6m 6m 6m"), melds)
    assert result["shanten"] == 0
    assert {w["tile"] for w in result["waits"]} == {tiles.parse("2m")[0]}


def test_the_tai_of_a_win_follows_the_profile():
    """The same hand is worth more under one profile than under the other."""
    # an all-honors hand, one tile short of the win: 字一色 is 16 台 under the
    # standard profile and 8 台 under the compat one.
    concealed = hand("東東東 南南南 西西西 北北北 中中中 發")
    win_tile = tiles.parse("發")[0]
    standard = analyse(concealed, win_tile=win_tile, profile="taiwan-standard")
    compat = analyse(concealed, win_tile=win_tile, profile="maijong-compat")
    assert standard["profile"] == "taiwan-standard"
    assert compat["profile"] == "maijong-compat"
    assert standard["win"]["tai"] > compat["win"]["tai"]
    assert any(i["id"] == "T23" for i in standard["win"]["items"])
    assert any(i["id"] == "T23" for i in compat["win"]["items"])


def test_a_hand_of_the_wrong_size_is_refused():
    with pytest.raises(ValueError):
        analyse(hand("123m 456m"))
    with pytest.raises(ValueError):
        analyse(hand("1m 1m 1m 1m 1m"))  # five copies of a kind


def test_melds_are_parsed():
    melds = parse_melds("chi 123m\npon 5p\nkong 9s")
    assert [m.type for m in melds] == [MeldType.CHI, MeldType.PON, MeldType.AN_KONG]
    assert melds[0].tiles == (0, 1, 2)
    with pytest.raises(ValueError):
        parse_melds("peng 5p")


def test_the_command_line_prints_the_hand(capsys):
    assert main(["123m 456m 789m 123p 55p 99s"]) == 0
    out = capsys.readouterr().out
    assert "向聽數：0" in out
    assert "聽" in out


def test_the_command_line_reports_a_bad_hand(capsys):
    assert main(["123m"]) == 2
    assert "錯誤" in capsys.readouterr().out
