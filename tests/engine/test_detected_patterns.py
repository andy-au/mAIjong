"""The patterns of a hand, over every one of its readings.

`engine.score.detected_patterns` unions the patterns of every decomposition
and every placement of the winning tile.  The differential test against the
reference library compares exactly that union, so the union has to be at least
as wide as the priciest reading and has to keep the readings the priciest one
leaves out.
"""

from __future__ import annotations

import random

from engine.profile import get_profile
from engine.score import WinContext, detected_patterns, score_hand

PROFILE = get_profile("maijong-compat")


def ctx(concealed: list[int], win: int) -> WinContext:
    return WinContext(
        winner=1,
        dealer=0,
        dealer_streak=0,
        seat_wind=1,
        round_wind=0,
        concealed=tuple(concealed + [win]),
        melds=(),
        flowers=(),
        win_tile=win,
        loser=2,
        self_draw=False,
        tile_from_other=True,
    )


def random_winning_hand(rng: random.Random) -> tuple[list[int], int] | None:
    """A random complete hand (five groups and a pair) and its winning tile."""
    used = [0] * 34
    hand: list[int] = []
    for _ in range(5):
        for _try in range(100):
            if rng.random() < 0.5:
                kind = rng.randrange(34)
                if used[kind] + 3 > 4:
                    continue
                used[kind] += 3
                hand.extend([kind] * 3)
                break
            base = rng.choice([r for r in range(27) if r % 9 <= 6])
            if any(used[base + i] >= 4 for i in range(3)):
                continue
            for i in range(3):
                used[base + i] += 1
            hand.extend([base, base + 1, base + 2])
            break
        else:
            return None
    for _try in range(100):
        kind = rng.randrange(34)
        if used[kind] + 2 <= 4:
            used[kind] += 2
            hand.extend([kind] * 2)
            break
    else:
        return None
    win = rng.choice(hand)
    pre = list(hand)
    pre.remove(win)
    return sorted(pre), win


def test_the_union_holds_the_patterns_of_the_priciest_reading():
    """Whatever the price picks, the patterns of that reading are in the union."""
    rng = random.Random(31)
    for _ in range(500):
        case = random_winning_hand(rng)
        if case is None:
            continue
        pre, win = case
        c = ctx(pre, win)
        best = {item.id for item in score_hand(c, PROFILE).items}
        assert best <= detected_patterns(c, PROFILE)


def test_a_winning_tile_with_two_readings_keeps_both():
    """The winning tile can complete a sequence in two ways: both waits count."""
    # 1m 2m 2m 3m 4m 6m 7m 8m 6s 6s 6s 3w 3w 3w 5p 5p, winning with 2m
    concealed = [0, 1, 1, 2, 3, 5, 6, 7, 23, 23, 23, 29, 29, 29, 31, 31]
    found = detected_patterns(ctx(concealed, 2), PROFILE)
    # 2m completes 1m 2m 3m (a two-sided wait) or 2m 3m 4m (a middle wait)
    assert "T34" in found  # 邊張
    assert "T33" in found  # 中洞
    # the priciest reading only knows of one of them
    best = {item.id for item in score_hand(ctx(concealed, 2), PROFILE).items}
    assert best < found


def test_a_triplet_or_a_sequence_keeps_both_triplet_counts():
    """The winning tile can be a triplet or part of a sequence."""
    concealed = [2, 2, 2, 4, 4, 10, 11, 12, 12, 12, 26, 26, 26, 28, 28, 28]
    found = detected_patterns(ctx(concealed, 12), PROFILE)
    assert "T27" in found  # 四暗刻
    assert "T28" in found  # 三暗刻


def test_one_reading_never_holds_a_replaced_pattern():
    """The union may hold both, but a single reading is resolved."""
    rng = random.Random(32)
    for _ in range(500):
        case = random_winning_hand(rng)
        if case is None:
            continue
        pre, win = case
        ids = [item.id for item in score_hand(ctx(pre, win), PROFILE).items]
        assert "T23" not in ids or "T29" not in ids  # 字一色 replaces 碰碰胡
        assert "T26" not in ids or "T28" not in ids  # 五暗刻 replaces 三暗刻
        assert "T21" not in ids or "T22" not in ids  # 大三元 replaces 小三元
