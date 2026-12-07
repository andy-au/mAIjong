"""Meld-aware shanten: the copies a meld holds are gone from the wall.

The lookup tables in `engine.shanten` apply the four-copy limit as if no meld
existed, so a hand with melds used to get an optimistic shanten number and
waiting tiles that cannot be drawn.  These tests pin the fixed behaviour down
against the table-free implementation in `engine.hu` and against the properties
the meld-aware path has to have.
"""

from __future__ import annotations

import random

import pytest

from engine import tiles
from engine.hand import Meld, MeldType, meld_counts
from engine.hu import is_complete_plain, winning_tiles
from engine.shanten import discard_table, is_complete, shanten, tiles_needed, uke_ire
from engine.ting import tenpai_discards, waiting_tiles


def random_melds(rng: random.Random, n_melds: int) -> tuple[list[Meld], list[int]]:
    """Legal melds and the per-kind counts they hold."""
    used = [0] * 34
    melds: list[Meld] = []
    for _ in range(n_melds):
        for _try in range(200):
            roll = rng.random()
            if roll < 0.45:  # chi
                base = rng.choice(
                    [r for r in range(9)]
                    + [r for r in range(9, 18)]
                    + [r for r in range(18, 27)]
                )
                if base % 9 > 6 or any(used[base + i] >= 4 for i in range(3)):
                    continue
                for i in range(3):
                    used[base + i] += 1
                melds.append(Meld(MeldType.CHI, (base, base + 1, base + 2)))
                break
            if roll < 0.85:  # pon
                kind = rng.randrange(34)
                if used[kind] > 1:
                    continue
                used[kind] += 3
                melds.append(Meld(MeldType.PON, (kind, kind, kind)))
                break
            kind = rng.randrange(34)  # kong
            if used[kind]:
                continue
            used[kind] += 4
            melds.append(Meld(MeldType.AN_KONG, (kind, kind, kind, kind)))
            break
        else:
            raise AssertionError("could not draw a legal meld")
    return melds, used


def random_melded_hand(rng: random.Random, n_melds: int) -> tuple[list[int], list[Meld]]:
    """A legal concealed part (3n+1 tiles) plus melds."""
    melds, used = random_melds(rng, n_melds)
    size = 16 - 3 * n_melds
    pool: list[int] = []
    for t in range(34):
        pool.extend([t] * (4 - used[t]))
    return sorted(rng.sample(pool, size)), melds


# ---------------------------------------------------------------------------
# the properties the meld-aware path has to have
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("n_melds", [1, 2, 3, 4])
def test_the_meld_aware_shanten_is_never_optimistic(n_melds):
    """The melds take copies out of the wall, so they cannot lower the shanten."""
    rng = random.Random(101 + n_melds)
    for _ in range(200):
        hand, melds = random_melded_hand(rng, n_melds)
        counts = tiles.to_counts(hand)
        assert shanten(counts, n_melds, meld_counts(melds)) >= shanten(counts, n_melds)


@pytest.mark.parametrize("n_melds", [1, 2, 3, 4])
def test_the_meld_aware_shanten_agrees_with_the_table_free_implementation(n_melds):
    """`engine.hu` decides tenpai without any table; both have to agree."""
    rng = random.Random(102 + n_melds)
    for _ in range(200):
        hand, melds = random_melded_hand(rng, n_melds)
        counts = tiles.to_counts(hand)
        fixed = meld_counts(melds)
        plain = bool(winning_tiles(counts, n_melds, fixed))
        assert (shanten(counts, n_melds, fixed) == 0) == plain
        if plain:
            assert waiting_tiles(counts, n_melds, fixed) == winning_tiles(
                counts, n_melds, fixed
            )


@pytest.mark.parametrize("n_melds", [1, 2, 3, 4])
def test_a_waiting_tile_is_never_a_copy_the_melds_hold(n_melds):
    """A tile the wall has run out of cannot be waited for."""
    rng = random.Random(103 + n_melds)
    for _ in range(300):
        hand, melds = random_melded_hand(rng, n_melds)
        counts = tiles.to_counts(hand)
        fixed = meld_counts(melds)
        for t in uke_ire(counts, n_melds, fixed):
            assert counts[t] + fixed[t] < 4
        for t in winning_tiles(counts, n_melds, fixed):
            assert counts[t] + fixed[t] < 4


@pytest.mark.parametrize("n_melds", [1, 2, 3, 4])
def test_the_meld_aware_waits_are_a_subset_of_the_blind_ones(n_melds):
    """Knowing about the melds can only take waiting tiles away.

    The effective tiles are the ones that lower the cost, so the comparison only
    holds when the two costs start from the same distance; when the melds make
    the hand further away, more tiles can still lower that higher distance.
    """
    rng = random.Random(104 + n_melds)
    for _ in range(300):
        hand, melds = random_melded_hand(rng, n_melds)
        counts = tiles.to_counts(hand)
        fixed = meld_counts(melds)
        blind_cost = tiles_needed(counts, n_melds)
        aware_cost = tiles_needed(counts, n_melds, fixed)
        assert aware_cost >= blind_cost
        if aware_cost == blind_cost:
            assert set(uke_ire(counts, n_melds, fixed)) <= set(uke_ire(counts, n_melds))


@pytest.mark.parametrize("n_melds", [1, 2, 3, 4])
def test_the_melds_do_not_change_whether_a_hand_is_complete(n_melds):
    """A win is a win: the copies a meld holds cannot decide it."""
    rng = random.Random(105 + n_melds)
    for _ in range(200):
        hand, melds = random_melded_hand(rng, n_melds)
        counts = tiles.to_counts(hand)
        fixed = meld_counts(melds)
        assert is_complete(counts, n_melds, fixed) == is_complete_plain(counts, n_melds)


def test_the_meld_aware_shanten_equals_the_table_when_no_meld_holds_copies():
    """Without melds the meld-aware path is the table path."""
    rng = random.Random(106)
    for _ in range(300):
        wall = list(range(34)) * 4
        rng.shuffle(wall)
        counts = tiles.to_counts(wall[:13])
        assert shanten(counts, 0, [0] * 34) == shanten(counts, 0)


# ---------------------------------------------------------------------------
# the hands the differential test against the reference library found
# ---------------------------------------------------------------------------


def test_the_hands_the_reference_disagreed_with_are_now_right():
    """Regression: three hands where the blind table was one tile too optimistic."""
    cases = [
        # concealed, melds, the reference's shanten
        ("2 10 14 16", [Meld(MeldType.CHI, (14, 15, 16)),
                         Meld(MeldType.PON, (5, 5, 5)),
                         Meld(MeldType.PON, (7, 7, 7)),
                         Meld(MeldType.PON, (15, 15, 15))], 2),
        ("4 8 10 13 16 18 19 19 21 31", [Meld(MeldType.PON, (20, 20, 20)),
                                        Meld(MeldType.PON, (12, 12, 12))], 5),
        ("0 1 7 16 19 20 28", [Meld(MeldType.PON, (27, 27, 27)),
                               Meld(MeldType.CHI, (0, 1, 2)),
                               Meld(MeldType.PON, (2, 2, 2))], 3),
    ]
    for concealed, melds, expected in cases:
        counts = tiles.to_counts([int(x) for x in concealed.split()])
        fixed = meld_counts(melds)
        assert shanten(counts, len(melds), fixed) == expected


def test_a_pon_makes_its_own_kind_unusable_as_a_triplet():
    """A pon of a kind leaves one copy: the concealed part cannot triplet it."""
    melds = [Meld(MeldType.PON, (5, 5, 5))]
    counts = tiles.to_counts([5, 5, 9, 9, 9, 9])
    # three 5s in the hand would need four copies, but the pon holds three
    assert shanten(counts, 1, meld_counts(melds)) > shanten(counts, 1)


def test_the_discard_table_is_meld_aware():
    """The discard table may not offer a tile the melds already hold four of."""
    melds = [Meld(MeldType.AN_KONG, (5, 5, 5, 5))]
    counts = tiles.to_counts([5, 9, 9, 9, 9, 9, 9, 9, 9, 9])
    table = discard_table(counts, 1, meld_counts(melds))
    for _sh, uke in table.values():
        assert 5 not in uke


def test_a_pon_exhausts_the_kind_it_holds():
    """A pon of a kind leaves one copy: the hand cannot wait for it."""
    melds = [Meld(MeldType.PON, (0, 0, 0))]
    # 1m 3m 3m 3m 4m 4m 4m 5m 5m 5m 6m 6m 6m: the 1m would pair up, but the
    # pon already holds three of the four copies.
    concealed = [0, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6]
    counts = tiles.to_counts(concealed)
    fixed = meld_counts(melds)
    assert winning_tiles(counts, 1, fixed) == []
    assert waiting_tiles(counts, 1, fixed) == []


def test_a_wait_the_melds_exhausted_is_not_a_single_wait():
    """The single-wait bonus needs a wait the wall can still deliver."""
    from engine.score import WinContext, score_hand

    melds = [Meld(MeldType.PON, (0, 0, 0))]
    concealed = [0, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6]
    ctx = WinContext(
        winner=1,
        dealer=0,
        dealer_streak=0,
        seat_wind=1,
        round_wind=0,
        concealed=tuple(concealed + [0]),
        melds=tuple(melds),
        flowers=(),
        win_tile=0,
        loser=2,
        self_draw=False,
        tile_from_other=True,
    )
    ids = {item.id for item in score_hand(ctx).items}
    assert "T35" not in ids  # 單釣: the wall has no 1m left to wait for


def test_tenpai_discards_do_not_offer_a_false_ready():
    """A hand that is only 'ready' when the melds are ignored is not ready."""
    melds = [Meld(MeldType.PON, (5, 5, 5))]
    # 5 5 9 9 9 + the pair of 5s: the concealed part looks like a triplet of 5s,
    # but the pon already holds three copies of a kind that only has four.
    counts = tiles.to_counts([5, 5, 9, 9, 9])
    assert tenpai_discards(counts, 1, meld_counts(melds)) == []
