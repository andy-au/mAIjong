"""Hong Kong 13-tile faan scoring, using the HKMA 3-faan / 10-faan table.

The 16-tile Taiwanese tai scorer remains separate.  This module returns the same
result shape so room events and replays can render either game.
"""

from __future__ import annotations

from dataclasses import replace

from engine import tiles
from engine.hand import MeldType
from engine.hu import (
    SEQ,
    TRI,
    Decomposition,
    WaitShape,
    is_thirteen_orphans,
    placements,
    winning_tiles,
)
from engine.score import HandScore, ScoringRules, Settlement, TaiItem, WinContext

FAAN_POINTS = {3: 8, 4: 16, 5: 24, 6: 32, 7: 48, 8: 64, 9: 96, 10: 128}
HALF_MULTIPLIERS = (0, 1, 2, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192)


def points_for_faan(faan: int, rules: ScoringRules) -> int:
    """One payer's unit, anchored at the chosen minimum faan."""
    if rules.hk_scoring == "custom":
        if len(rules.hk_custom_points) != 13:
            raise ValueError("custom Hong Kong scoring requires points for 1-13 faan")
        return rules.hk_custom_points[faan - 1]
    steps = faan - rules.hk_min_faan
    if rules.hk_scoring == "full":
        factor = 2 ** steps
        return int(rules.hk_min_points * factor)
    if rules.hk_scoring != "half":
        raise ValueError("Hong Kong scoring must be half, full, or custom")
    # Preserve the traditional 3→4 double, then 4→5 ×1.5, 5→6 ×4/3 ...
    # The chosen minimum supplies the scale; fractions round to the nearest point.
    numerator = rules.hk_min_points * HALF_MULTIPLIERS[faan]
    denominator = HALF_MULTIPLIERS[rules.hk_min_faan]
    return (numerator + denominator // 2) // denominator


def _item(pid: str, faan: int) -> TaiItem:
    return TaiItem(pid, faan)


def _flowers(ctx: WinContext) -> list[TaiItem]:
    if not ctx.hk_flowers:
        return []
    if ctx.flower_win is not None:
        return [_item("H29", 10 if len(ctx.flowers) >= 8 else 3)]
    owned = set(ctx.flowers)
    items: list[TaiItem] = []
    if not owned:
        items.append(_item("H03", 1))
    for f in tiles.seat_flowers(ctx.seat_wind):
        if f in owned:
            items.append(_item("H02", 1))
    for group in (tiles.SEASON_TILES, tiles.PLANT_TILES):
        if all(f in owned for f in group):
            items.append(_item("H11", 2))
    return items


def _nine_gates(ctx: WinContext, counts: list[int]) -> bool:
    if ctx.melds or any(counts[27:]):
        return False
    for suit in range(3):
        c = counts[suit * 9:(suit + 1) * 9]
        if sum(c) != 14 or not all(n >= need for n, need in zip(c,
                (3, 1, 1, 1, 1, 1, 1, 1, 3), strict=True)):
            continue
        if ctx.self_draw:
            return True
        before = list(counts)
        assert ctx.win_tile is not None
        before[ctx.win_tile] -= 1
        return set(winning_tiles(before, 0, meld_target=4)) == set(range(suit * 9, suit * 9 + 9))
    return False


def _limit(ctx: WinContext, counts: list[int], d: Decomposition | None) -> list[TaiItem]:
    if ctx.heavenly:
        return [_item("H24", 13)]
    if ctx.winner != ctx.dealer and ctx.loser == ctx.dealer and ctx.human and ctx.deal_tenpai:
        return [_item("H25", 13)]
    if ctx.earthly:  # first self-draw of a non-dealer
        return [_item("H26", 13)]
    if is_thirteen_orphans(counts):
        return [_item("H27", 13)]
    if _nine_gates(ctx, counts):
        return [_item("H28", 13)]
    if d is None:
        return []
    triplets = [g.tile for g in d.groups if g.kind == TRI]
    triplets += [m.base_tile for m in ctx.melds if m.is_triplet]
    if all(t in triplets for t in tiles.WIND_TILES):
        return [_item("H21", 13)]
    if sum(m.is_kong for m in ctx.melds) == 4:
        return [_item("H22", 13)]
    all_tiles = [*ctx.concealed, *(t for m in ctx.melds for t in m.tiles)]
    if all(tiles.is_terminal(t) for t in all_tiles):
        return [_item("H23", 13)]
    if all(tiles.is_honor(t) for t in all_tiles):
        return [_item("H20", 10)]
    return []


def _regular(ctx: WinContext, d: Decomposition) -> list[TaiItem]:
    items = _flowers(ctx)
    all_tiles = [*ctx.concealed, *(t for m in ctx.melds for t in m.tiles)]
    suits = {tiles.suit_of(t) for t in all_tiles if tiles.is_number(t)}
    honors = any(tiles.is_honor(t) for t in all_tiles)
    triplets = [g.tile for g in d.groups if g.kind == TRI]
    triplets += [m.base_tile for m in ctx.melds if m.is_triplet]
    seqs = sum(g.kind == SEQ for g in d.groups) + sum(m.type is MeldType.CHI for m in ctx.melds)
    if seqs == 4:
        items.append(_item("H01", 1))
    if ctx.self_draw:
        items.append(_item("H04", 1))
    if not ctx.melds and ctx.hk_closed_faan:
        items.append(_item("H10", 1))
    for t in triplets:
        if tiles.is_dragon(t):
            items.append(_item("H05", 1))
        if t == tiles.wind_tile(ctx.seat_wind):
            items.append(_item("H06", 1))
        if t == tiles.wind_tile(ctx.round_wind):
            items.append(_item("H07", 1))
    if ctx.rob_kong:
        items.append(_item("H08", 1))
    if ctx.last_tile and ctx.self_draw:
        items.append(_item("H09", 1))
    if ctx.kong_flower:
        items.append(_item("H12", 2))
    if len(suits) == 1 and honors:
        items.append(_item("H13", 3))
    if not seqs:
        items.append(_item("H14", 3))
    dragons = sum(t in triplets for t in tiles.DRAGON_TILES)
    if dragons == 2 and tiles.is_dragon(d.pair):
        items.append(_item("H15", 3))
    if dragons == 3:
        items.append(_item("H17", 5))
    if all(tiles.is_honor(t) or tiles.is_terminal(t) for t in all_tiles):
        items.append(_item("H16", 3))
    if len(suits) == 1 and not honors:
        items.append(_item("H18", 7))
    if not ctx.melds and len([g for g in d.groups if g.kind == TRI]) == 4:
        tanki = ctx.win_tile is not None and any(
            p.shape is WaitShape.TANKI for p in placements(d, ctx.win_tile))
        if ctx.self_draw or tanki:
            items.append(_item("H19", 8))
    return items


def score_hk(ctx: WinContext) -> HandScore:
    from engine.hu import decompositions

    if ctx.flower_win is not None:
        return HandScore(_flowers(ctx), False)
    if ctx.win_tile is None:
        return HandScore([], False)
    counts = tiles.to_counts(list(ctx.concealed))
    if is_thirteen_orphans(counts, len(ctx.melds)):
        return HandScore(_limit(ctx, counts, None), True)
    ds = decompositions(counts, len(ctx.melds), 4)
    if not ds:
        return HandScore([], False)
    candidates = [_limit(ctx, counts, d) or _regular(ctx, d) for d in ds]
    return HandScore(max(candidates, key=lambda items: sum(i.tai for i in items)), True)


def _shares(ctx: WinContext, rules: ScoringRules, unit: int) -> dict[int, int]:
    """Who pays what, in shares of one unit.

    Hong Kong tables pay one share from each of the three players on a self
    draw (three shares in total) and two shares from the discarder on a
    discard win (全銃).  半銃 tables spread the discard win: the discarder pays
    two shares and the two others pay one each.

    搶槓 is a discard win by the player who declared the kong, not a self
    draw, so the kong adder pays.
    """
    self_draw = ctx.self_draw or ctx.flower_win is not None
    if self_draw:
        shares = {p: unit for p in range(4) if p != ctx.winner}
    else:
        loser = ctx.loser
        if loser is None:
            raise ValueError("a discard win needs the discarder who discarded it")
        if rules.hk_discard_mode == "half":
            shares = {p: unit for p in range(4) if p != ctx.winner}
            shares[loser] += unit
        elif rules.hk_discard_mode == "full":
            shares = {loser: unit * 2}
        else:
            raise ValueError("Hong Kong discard mode must be full or half")
    # 包牌責任: the player who took responsibility pays the whole win, and the
    # other two pay nothing.  The Hong Kong rule book limits 包 to a self draw.
    if ctx.bao_by is not None and (self_draw or rules.hk_bao_covers_discard):
        shares = {ctx.bao_by: sum(shares.values())}
    return shares


def settle_hk(ctx: WinContext, rules: ScoringRules) -> Settlement:
    ctx = replace(ctx, hk_flowers=rules.hk_flowers,
                  hk_closed_faan=rules.hk_closed_faan)
    score = score_hk(ctx)
    faan = min(score.tai, rules.hk_max_faan)
    if faan < rules.hk_min_faan:
        raise ValueError(f"Hong Kong mahjong requires at least {rules.hk_min_faan} faan")
    unit = points_for_faan(faan, rules)
    shares = _shares(ctx, rules, unit)
    payments = [0, 0, 0, 0]
    for payer, amount in shares.items():
        payments[payer] -= amount
        payments[ctx.winner] += amount
    return Settlement(ctx.winner, sorted(shares), score.items, 0,
                      {p: faan for p in shares}, payments)
