"""Invariant and cross-check tests for the rule engine.

These are the tests that must hold for *every* hand, not for a handful of
examples: the shape of a decomposition, the determinism and the maximality of
the scoring, the conservation of money in a settlement, and the agreement
between the table-based shanten lookup and an independent reference.
"""

from __future__ import annotations

import random

import pytest

from engine import tiles
from engine.hu import decompositions, is_complete_plain, winning_tiles
from engine.profile import get_profile
from engine.score import (
    ScoringRules,
    WinContext,
    _score_decomposition,
    score_hand,
    settle,
)
from engine.shanten import is_complete, shanten
from engine.ting import waiting_tiles
from tests.engine.shanten_reference import ref_shanten

P = tiles.parse
STANDARD = get_profile("taiwan-standard")
COMPAT = get_profile("maijong-compat")
RULES = ScoringRules.from_profile(STANDARD)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def rand_hand(rng: random.Random, size: int) -> list[int]:
    """A random (possibly illegal) hand of `size` tiles."""
    wall = list(range(34)) * 4
    rng.shuffle(wall)
    return sorted(wall[:size])


def legal_winning_hand(rng: random.Random) -> tuple[list[int], int]:
    """A random legal 17-tile hand (5 groups + 1 pair) and a plausible winning tile.

    "Legal" means no tile appears more than four times, so the hand is a hand that
    could actually be dealt.
    """
    while True:
        counts = [0] * 34
        groups: list[list[int]] = []
        ok = True
        for _ in range(5):
            for _try in range(80):
                if rng.random() < 0.5:
                    base = rng.randrange(3) * 9 + rng.randrange(7)
                    group = [base, base + 1, base + 2]
                else:
                    group = [rng.randrange(34)] * 3
                if all(counts[t] + group.count(t) <= 4 for t in set(group)):
                    for t in group:
                        counts[t] += 1
                    groups.append(group)
                    break
            else:
                ok = False
                break
        if not ok:
            continue
        for _try in range(80):
            p = rng.randrange(34)
            if counts[p] <= 2:
                hand = [t for g in groups for t in g] + [p, p]
                return sorted(hand), rng.choice(hand)
        continue


def ctx_from_hand(concealed: list[int], win_tile: int, **kw) -> WinContext:
    """A win context for a concealed part (the winning tile is part of it)."""
    return WinContext(
        winner=kw.pop("winner", 1),
        dealer=kw.pop("dealer", 0),
        dealer_streak=kw.pop("dealer_streak", 0),
        seat_wind=kw.pop("seat_wind", 1),
        round_wind=kw.pop("round_wind", 0),
        concealed=tuple(sorted(concealed)),
        melds=(),
        flowers=(),
        win_tile=win_tile,
        loser=kw.pop("loser", None),
        **kw,
    )


def single_wait(ctx: WinContext) -> bool:
    """Was the winning tile the only one that completed the hand?"""
    counts = tiles.to_counts(list(ctx.concealed))
    counts[ctx.win_tile] -= 1
    return winning_tiles(counts, 0) == [ctx.win_tile]


# ---------------------------------------------------------------------------
# the shape of a decomposition
# ---------------------------------------------------------------------------


def test_a_decomposition_is_five_groups_and_a_pair():
    rng = random.Random(11)
    for _ in range(300):
        hand, _win = legal_winning_hand(rng)
        counts = tiles.to_counts(hand)
        ds = decompositions(counts, 0)
        assert ds, "a legal hand must have at least one decomposition"
        for d in ds:
            assert len(d.groups) == 5
            used = [t for g in d.groups for t in g.tiles()] + [d.pair, d.pair]
            assert len(used) == 17
            assert sorted(used) == sorted(hand)


def test_a_complete_hand_is_recognised_by_both_implementations():
    rng = random.Random(12)
    for _ in range(300):
        hand, _win = legal_winning_hand(rng)
        counts = tiles.to_counts(hand)
        assert is_complete(counts, 0)
        assert is_complete_plain(counts, 0)


def test_an_incomplete_hand_is_not_complete():
    rng = random.Random(13)
    for _ in range(200):
        hand = rand_hand(rng, 16)
        counts = tiles.to_counts(hand)
        assert not is_complete(counts, 0)
        assert not is_complete_plain(counts, 0)


# ---------------------------------------------------------------------------
# scoring
# ---------------------------------------------------------------------------


def test_scoring_is_deterministic():
    rng = random.Random(21)
    for _ in range(200):
        hand, win = legal_winning_hand(rng)
        ctx = ctx_from_hand(hand, win)
        first = score_hand(ctx, STANDARD).items
        second = score_hand(ctx, STANDARD).items
        assert [(i.id, i.tai) for i in first] == [(i.id, i.tai) for i in second]


def test_scoring_does_not_depend_on_the_order_of_the_concealed_tiles():
    rng = random.Random(22)
    for _ in range(200):
        hand, win = legal_winning_hand(rng)
        a = score_hand(ctx_from_hand(hand, win), STANDARD).tai
        shuffled = list(hand)
        rng.shuffle(shuffled)
        b = score_hand(ctx_from_hand(shuffled, win), STANDARD).tai
        assert a == b


def test_the_breakdown_never_contains_a_replaced_pattern():
    """A pattern that another present pattern replaces is always dropped."""
    rng = random.Random(23)
    for _ in range(300):
        hand, win = legal_winning_hand(rng)
        items = score_hand(ctx_from_hand(hand, win), STANDARD).items
        present = {i.id for i in items}
        for winner in present:
            replaced = set(STANDARD.supersedes_of(winner))
            assert not (replaced & present), f"{winner} should have replaced {replaced}"


def test_the_tai_of_every_item_comes_from_the_profile():
    rng = random.Random(24)
    for _ in range(200):
        hand, win = legal_winning_hand(rng)
        for item in score_hand(ctx_from_hand(hand, win), STANDARD).items:
            assert item.tai == STANDARD.tai_of(item.id)


def test_the_best_decomposition_is_the_one_that_is_kept():
    """The score is the maximum over all decompositions of the hand."""
    rng = random.Random(25)
    for _ in range(200):
        hand, win = legal_winning_hand(rng)
        ctx = ctx_from_hand(hand, win)
        counts = tiles.to_counts(hand)
        ds = decompositions(counts, 0)
        assert ds
        single = single_wait(ctx)
        best = max(
            sum(i.tai for i in _score_decomposition(ctx, d, single, STANDARD)) for d in ds
        )
        assert score_hand(ctx, STANDARD).tai == best


def test_a_hand_with_one_decomposition_scores_that_decomposition():
    rng = random.Random(26)
    checked = 0
    for _ in range(400):
        hand, win = legal_winning_hand(rng)
        ds = decompositions(tiles.to_counts(hand), 0)
        if len(ds) != 1:
            continue
        checked += 1
        ctx = ctx_from_hand(hand, win)
        single = single_wait(ctx)
        expected = sum(i.tai for i in _score_decomposition(ctx, ds[0], single, STANDARD))
        assert score_hand(ctx, STANDARD).tai == expected
    assert checked > 20, "not enough unambiguous hands were generated"


def test_the_table_free_and_table_based_tenpai_agree():
    rng = random.Random(27)
    for _ in range(500):
        hand = rand_hand(rng, 16)
        counts = tiles.to_counts(hand)
        assert bool(winning_tiles(counts, 0)) == bool(waiting_tiles(counts, 0))
        if winning_tiles(counts, 0):
            assert sorted(winning_tiles(counts, 0)) == sorted(waiting_tiles(counts, 0))


@pytest.mark.parametrize("n_melds", [0, 1, 2, 3, 4])
def test_the_table_free_and_table_based_tenpai_agree_with_melds(n_melds):
    rng = random.Random(28 + n_melds)
    size = 3 * (5 - n_melds) + 1
    for _ in range(300):
        hand = rand_hand(rng, size)
        counts = tiles.to_counts(hand)
        assert bool(winning_tiles(counts, n_melds)) == bool(waiting_tiles(counts, n_melds))


# ---------------------------------------------------------------------------
# settlement
# ---------------------------------------------------------------------------


def test_a_settlement_conserves_money():
    rng = random.Random(31)
    for _ in range(300):
        hand, win = legal_winning_hand(rng)
        self_draw = rng.random() < 0.5
        loser = None if self_draw else rng.choice([p for p in range(4) if p != 1])
        ctx = ctx_from_hand(
            hand,
            win,
            self_draw=self_draw,
            tile_from_other=not self_draw,
            loser=loser,
            dealer_streak=rng.randrange(4),
        )
        st = settle(ctx, RULES, STANDARD)
        assert sum(st.payments) == 0
        assert st.payments[ctx.winner] == -sum(st.payments[p] for p in st.payers)
        assert all(st.payments[p] < 0 for p in st.payers)


def test_every_payer_pays_the_base_plus_tai():
    rng = random.Random(32)
    for _ in range(200):
        hand, win = legal_winning_hand(rng)
        ctx = ctx_from_hand(
            hand, win, self_draw=True, tile_from_other=False, dealer_streak=1
        )
        st = settle(ctx, RULES, STANDARD)
        for p in st.payers:
            expected = RULES.base_points + st.tai_by_payer[p] * RULES.tai_points
            assert st.payments[p] == -expected


def test_the_winner_collects_from_every_payer():
    rng = random.Random(33)
    for _ in range(200):
        hand, win = legal_winning_hand(rng)
        ctx = ctx_from_hand(
            hand, win, self_draw=True, tile_from_other=False, dealer_streak=0
        )
        st = settle(ctx, RULES, STANDARD)
        assert len(st.payers) == 3
        assert st.payments[ctx.winner] == sum(
            -st.payments[p] for p in st.payers
        )


def test_the_dealer_tai_is_one_plus_two_per_streak():
    for streak in range(4):
        ctx = ctx_from_hand(
            P("123m 456m 789m 111p 東東 中中"),
            P("中")[0],
            self_draw=True,
            tile_from_other=False,
            dealer_streak=streak,
        )
        st = settle(ctx, RULES, STANDARD)
        assert st.dealer_tai == 1 + 2 * streak


def test_the_dealer_pays_extra_when_the_dealer_is_not_the_winner():
    hand, win = legal_winning_hand(random.Random(34))
    ctx = ctx_from_hand(
        hand, win, winner=1, dealer=2, self_draw=True, tile_from_other=False
    )
    st = settle(ctx, RULES, STANDARD)
    assert 2 in st.payers
    # the dealer adds the 莊家台 on top of the hand value
    others = [p for p in st.payers if p != 2]
    assert st.tai_by_payer[2] == st.tai_by_payer[others[0]] + st.dealer_tai


# ---------------------------------------------------------------------------
# shanten
# ---------------------------------------------------------------------------


def test_the_shanten_table_agrees_with_the_reference_implementation():
    """`engine.shanten` uses precomputed tables; the reference is a plain search."""
    rng = random.Random(41)
    for _ in range(3000):
        hand = rand_hand(rng, 16)
        counts = tiles.to_counts(hand)
        assert shanten(counts, 0) == ref_shanten(counts, 0), counts


@pytest.mark.parametrize("n_melds", [0, 1, 2, 3, 4])
def test_the_shanten_table_agrees_with_the_reference_with_melds(n_melds):
    rng = random.Random(42 + n_melds)
    size = 3 * (5 - n_melds) + 1
    for _ in range(500):
        hand = rand_hand(rng, size)
        counts = tiles.to_counts(hand)
        assert shanten(counts, n_melds) == ref_shanten(counts, n_melds), counts
