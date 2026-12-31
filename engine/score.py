"""Tai (台) detection and settlement — driven by a rules profile.

The *values* and the *replacement rules* live in a profile (see `engine/profile.py`),
not in this file: `engine/patterns.py` holds the tai table, a JSON profile decides
the numbers and which patterns replace which.  This module only knows how to

1. **detect** the patterns a hand earns (pure hand analysis),
2. **resolve** the replacements (a pattern that is replaced is dropped from the
   breakdown instead of being counted twice),
3. **price** the surviving patterns with the profile's values.

`score_hand` finds the best-scoring interpretation of a win; `settle` turns it into
per-player payments: payment = BASE_POINTS + tai × TAI_POINTS, where the dealer tai
(1 + 2 × dealer_streak) only applies between the dealer and the other party.

Modified in this fork: the tai values and the replacement rules moved into JSON
rules profiles (see `engine/profile.py`); this module now only detects, resolves and
prices.  The public API is unchanged, so `flower_items()`, `settle()`,
`Settlement.tai_by_payer` and the `tai_breakdown` payload still look the same.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any, Literal

from engine import tiles
from engine.hand import Meld, MeldType, meld_counts
from engine.hu import (
    SEQ,
    TRI,
    Decomposition,
    WaitShape,
    decompositions,
    is_ligu_complete,
    placements,
    winning_tiles,
)
from engine.patterns import PATTERNS, TAI_NAMES  # noqa: F401  (re-exported)
from engine.profile import DEFAULT_PROFILE, Profile, default_profile, get_profile
from engine.rulesets import RulesetBinding

__all__ = [
    "TAI_NAMES",
    "TaiItem",
    "item",
    "FlowerWin",
    "ScoringRules",
    "WinContext",
    "HandScore",
    "Settlement",
    "flower_items",
    "dealer_tai",
    "detected_patterns",
    "score_hand",
    "settle",
]


@dataclass(frozen=True, slots=True)
class TaiItem:
    id: str
    tai: int

    @property
    def name(self) -> str:
        return TAI_NAMES[self.id]

    def to_dict(self) -> dict[str, object]:
        return {"id": self.id, "name": self.name, "tai": self.tai}


def item(tai_id: str, tai: int) -> TaiItem:
    return TaiItem(tai_id, tai)


class FlowerWin(StrEnum):
    EIGHT = "EIGHT"  # 八仙過海：winner holds all 8 flowers; three players pay
    ROB_HELD_SEVEN = "ROB_HELD_SEVEN"  # 七搶一(1)：winner held 7, another drew the 8th
    ROB_DREW_EIGHTH = "ROB_DREW_EIGHTH"  # 七搶一(2)：winner held 6, drew the 8th, robbed 1


@dataclass(frozen=True, slots=True)
class ScoringRules(RulesetBinding):
    base_points: int = 100
    tai_points: int = 50
    tai_cap: int | None = None
    #: name of the rules profile that prices the hand (see `engine.profile`)
    profile: str = DEFAULT_PROFILE
    migi_rounds: int = 0
    ligu: bool = False
    hand_size: int = 0
    hk_min_faan: int = 3
    hk_max_faan: int = 10
    hk_scoring: str = "half"
    hk_min_points: int = 8
    hk_custom_points: tuple[int, ...] = ()
    hk_flowers: bool = True
    hk_closed_faan: bool = True
    #: "full" 全銃 — the discarder pays every share; "half" 半銃 — the discarder
    #: pays two shares and the two others pay one each.
    hk_discard_mode: str = "full"
    #: Modified in this fork: 包牌責任 — a player may take responsibility for
    #: another player's win.
    hk_bao: bool = True
    #: The Hong Kong rule book limits 包 to a self draw; tables that also cover a
    #: discard win can turn this on.
    hk_bao_covers_discard: bool = False

    ruleset: str = ""
    ruleset_version: int = 0
    pass_mode: Literal["none", "renew", "legacy"] | None = None

    def __post_init__(self) -> None:
        RulesetBinding.__post_init__(self)
        if self.pass_mode is None:
            object.__setattr__(self, "pass_mode", self.variant.pass_mode)

    @classmethod
    def from_snapshot(cls, data: dict[str, Any]) -> ScoringRules:
        # Old action logs were recorded under discard-only release for both games.
        return cls(**{"pass_mode": "legacy", **data})

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "hk_custom_points": list(self.hk_custom_points)}

    @property
    def wall_total(self) -> int:
        return 144 if self.variant.flowers(self) else 136

    @property
    def meld_target(self) -> int:
        if self.hand_size not in (13, 16):
            raise ValueError("hand_size must be 13 or 16")
        return (self.hand_size - 1) // 3

    @classmethod
    def from_profile(cls, profile: Profile | str) -> ScoringRules:
        prof = get_profile(profile)
        return cls(prof.base_points, prof.tai_points, prof.tai_cap, prof.name)


@dataclass(frozen=True)
class WinContext(RulesetBinding):
    winner: int
    dealer: int
    dealer_streak: int
    seat_wind: int
    round_wind: int
    concealed: tuple[int, ...]  # concealed tiles incl. the winning tile
    melds: tuple[Meld, ...]
    flowers: tuple[int, ...]
    win_tile: int | None  # None when only flowers win (hand incomplete)
    # Flower-seat origin can differ from seat wind (16-tile tables use 開門).
    flower_seat_wind: int | None = None
    loser: int | None = None  # player who pays alone (discarder / robbed player)
    self_draw: bool = False  # earns 自摸 tai
    tile_from_other: bool = False  # winning tile was a discard / robbed kong (breaks 暗刻)
    declared_ting: bool = False
    earth_ting: bool = False  # 地聽 still valid (not voided by passing a win)
    rob_kong: bool = False
    kong_flower: bool = False  # 槓上開花
    last_tile: bool = False  # 海底撈月
    heavenly: bool = False
    earthly: bool = False
    human: bool = False
    flower_win: FlowerWin | None = None
    deal_flower_win: bool = False  # 配牌花胡
    robbed_from: int | None = None  # 七搶一: owner of the robbed flower
    # Modified in this fork: the hand was tenpai when it was dealt (起手聽牌).
    # The scorer turns this into 天聽 (dealer) or 地聽 (other players).
    deal_tenpai: bool = False
    # Modified in this fork: the winning tile was the 河底 (the last discard).
    # Upstream paid 海底撈月 for it; the two are different hands.
    river_tile: bool = False
    # Modified in this fork: the flower that was robbed in 七搶一 (upstream guessed
    # it as the last flower of the winner).
    robbed_flower: int | None = None
    migi_enabled: bool = False
    migi: bool = False
    ligu_enabled: bool = False
    hand_size: int = 0
    hk_flowers: bool = True
    hk_closed_faan: bool = True
    # Modified in this fork: the player who declared 包 for this hand and
    # therefore pays it (Hong Kong 13-tile tables only).
    bao_by: int | None = None
    ruleset: str = ""
    ruleset_version: int = 0


@dataclass
class HandScore:
    items: list[TaiItem]
    hand_complete: bool

    @property
    def tai(self) -> int:
        return sum(i.tai for i in self.items)


@dataclass
class Settlement:
    winner: int
    payers: list[int]
    hand_items: list[TaiItem]
    dealer_tai: int
    tai_by_payer: dict[int, int]
    payments: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    extra_by_payer: dict[int, list[TaiItem]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "winner": self.winner,
            "payers": self.payers,
            "tai_breakdown": [i.to_dict() for i in self.hand_items],
            "dealer_tai": self.dealer_tai,
            "tai_by_payer": {str(k): v for k, v in self.tai_by_payer.items()},
            "payments": self.payments,
        }


# ---------------------------------------------------------------------------
# replacement resolution
# ---------------------------------------------------------------------------

def resolve_replacements(ids: list[str], profile: Profile) -> list[str]:
    """Drop every pattern that another present pattern replaces.

    The supersede relation is a DAG (validated when the profile is loaded), so the
    winners are the maximal elements: a pattern that is replaced by a winner is
    dropped, and a replaced pattern does not replace anything itself.
    """
    present = {pid for pid in ids if profile.is_enabled(pid)}
    winners = {
        q
        for q in present
        if not any(q in profile.supersedes_of(r) for r in present if r != q)
    }
    dropped: set[str] = set()
    for winner in winners:
        dropped.update(profile.supersedes_of(winner))
    return [pid for pid in ids if pid in present and pid not in dropped]


def _price(ids: list[str], profile: Profile, context: str | None) -> list[TaiItem]:
    return [TaiItem(pid, profile.tai_of(pid, context)) for pid in ids]


# ---------------------------------------------------------------------------
# flowers
# ---------------------------------------------------------------------------

def flower_items(
    flowers: tuple[int, ...] | list[int],
    seat_wind: int,
    profile: Profile | str | None = None,
) -> list[TaiItem]:
    """T10 正花 / T11 花槓 for one player's flowers."""
    prof = get_profile(profile) if profile is not None else default_profile()
    out: list[TaiItem] = []
    owned = set(flowers)
    season, plant = tiles.seat_flowers(seat_wind)
    stack = prof.policy("huagang_stacks_zhenghua")
    for group, mine in ((tiles.SEASON_TILES, season), (tiles.PLANT_TILES, plant)):
        if all(f in owned for f in group):
            out.append(TaiItem("T11", prof.tai_of("T11")))
            if stack and mine in owned:
                out.append(TaiItem("T10", prof.tai_of("T10")))
        elif mine in owned:
            out.append(TaiItem("T10", prof.tai_of("T10")))
    return out


def dealer_tai(dealer_streak: int) -> int:
    return 1 + 2 * dealer_streak


def _suit_profile(all_tiles: list[int]) -> tuple[set[int], bool]:
    suits = {tiles.suit_of(t) for t in all_tiles if tiles.is_number(t)}
    has_honor = any(tiles.is_honor(t) for t in all_tiles)
    return suits, has_honor


# ---------------------------------------------------------------------------
# detection
# ---------------------------------------------------------------------------

def _detect_ids(
    ctx: WinContext,
    d: Decomposition,
    pl_shape: WaitShape,
    *,
    menzen: bool,
    seq_count: int,
    winds: list[int],
    dragons: list[int],
    dragon_pair: bool,
    all_honor: bool,
    suits: set[int],
    has_honor: bool,
    concealed_tri: int,
    all_exposed: bool,
    shapes: set[WaitShape],
    wait_count: int,
    profile: Profile,
) -> list[str]:
    """The patterns one interpretation of the hand earns (before replacements)."""
    ids: list[str] = []

    # --- special timing
    if ctx.heavenly:
        ids.append("T15")
    if ctx.earthly:
        ids.append("T16")
    if ctx.human:
        ids.append("T17")

    # --- ready declaration, menzen, self-draw
    earth = ctx.earth_ting and not ctx.human and not ctx.migi_enabled
    if earth:
        ids.append("T18")
    if not ctx.migi_enabled and profile.policy("earth_ting_from_deal") and ctx.deal_tenpai:
        # 起手聽牌: the dealer was dealt a tenpai hand (天聽), the others were too (地聽)
        ids.append("T39" if ctx.winner == ctx.dealer else "T18")
    if ctx.declared_ting:
        ids.append("T03")
    if ctx.migi:
        ids.append("T42")
    if menzen:
        ids.append("T05")
    if ctx.self_draw:
        ids.append("T04")
    if menzen and ctx.self_draw:
        ids.append("T06")

    # --- winds and dragons
    if len(winds) == 4:
        ids.append("T19")
    elif len(winds) == 3 and tiles.is_wind(d.pair):
        ids.append("T20")
    if tiles.wind_tile(ctx.round_wind) in winds:
        ids.append("T07")
    if tiles.wind_tile(ctx.seat_wind) in winds:
        ids.append("T08")
    if len(dragons) == 3:
        ids.append("T21")
    elif len(dragons) == 2 and dragon_pair:
        ids.append("T22")
    else:
        ids.extend("T09" for _ in dragons)

    # --- suits
    if all_honor:
        ids.append("T23")
    elif len(suits) == 1 and not has_honor:
        ids.append("T24")
    elif len(suits) == 1 and has_honor:
        ids.append("T25")

    # --- concealed triplets and all-pungs
    if concealed_tri >= 5:
        ids.append("T26")
    elif concealed_tri == 4:
        ids.append("T27")
    elif concealed_tri == 3:
        ids.append("T28")
    if seq_count == 0:
        ids.append("T29")

    # --- hand shape
    if all_exposed:
        ids.append("T32" if ctx.self_draw else "T31")
    if (
        seq_count == (ctx.hand_size - 1) // 3
        and tiles.is_number(d.pair)
        and not ctx.flowers
        and not ctx.self_draw
        and shapes == {WaitShape.RYANMEN}
        and (wait_count == 2 or not profile.policy("pinghu_requires_two_waits"))
        and (menzen or not profile.policy("pinghu_requires_menzen"))
    ):
        ids.append("T30")
    if wait_count == 1:
        if pl_shape is WaitShape.KANCHAN:
            ids.append("T33")
        elif pl_shape is WaitShape.PENCHAN:
            ids.append("T34")
        elif pl_shape is WaitShape.TANKI and not all_exposed:
            ids.append("T35")

    # --- winning circumstances
    if ctx.rob_kong:
        ids.append("T36")
    if ctx.kong_flower:
        ids.append("T37")
    if ctx.last_tile:
        ids.append("T38")
    if ctx.river_tile:
        ids.append("T40")
    return ids


def _wait_count(ctx: WinContext, counts: list[int], n_melds: int) -> int:
    """Count distinct winning tiles across the whole pre-win hand, not one decomposition."""
    assert ctx.win_tile is not None
    before = list(counts)
    before[ctx.win_tile] -= 1
    waits = winning_tiles(before, n_melds, meld_counts(ctx.melds), (ctx.hand_size - 1) // 3)
    # A separate 嚦咕 out also rules out an otherwise two-sided 平胡.
    if len(waits) == 2 and ctx.ligu_enabled and not n_melds:
        for tile in range(34):
            if tile not in waits and before[tile] < 4:
                before[tile] += 1
                if is_ligu_complete(before):
                    waits.append(tile)
                before[tile] -= 1
    return len(waits)


def _decomposition_variants(
    ctx: WinContext, d: Decomposition, wait_count: int, profile: Profile
) -> list[list[TaiItem]]:
    """The priced patterns of every placement of the winning tile."""
    assert ctx.win_tile is not None
    win = ctx.win_tile
    melds = ctx.melds
    by_discard = ctx.tile_from_other
    exposed = [m for m in melds if m.is_exposed]
    menzen = not exposed

    all_tiles = list(ctx.concealed) + [t for m in melds for t in m.tiles]
    suits, has_honor = _suit_profile(all_tiles)

    triplet_tiles = [g.tile for g in d.groups if g.kind == TRI] + [
        m.base_tile for m in melds if m.is_triplet
    ]
    seq_count = sum(1 for g in d.groups if g.kind == SEQ) + sum(
        1 for m in melds if m.type is MeldType.CHI
    )
    winds = [t for t in triplet_tiles if tiles.is_wind(t)]
    dragons = [t for t in triplet_tiles if tiles.is_dragon(t)]
    dragon_pair = tiles.is_dragon(d.pair)
    all_honor = not suits
    all_exposed = len(exposed) == (ctx.hand_size - 1) // 3
    shapes = {p.shape for p in placements(d, win)}
    earth_context = "earth_ting" if (ctx.earth_ting and not ctx.human) else None

    variants: list[list[TaiItem]] = []
    for pl in placements(d, win):
        concealed_tri = sum(1 for g in d.groups if g.kind == TRI)
        if by_discard and pl.group_index is not None and d.groups[pl.group_index].kind == TRI:
            concealed_tri -= 1
        concealed_tri += sum(1 for m in melds if m.type is MeldType.AN_KONG)

        ids = _detect_ids(
            ctx,
            d,
            pl.shape,
            menzen=menzen,
            seq_count=seq_count,
            winds=winds,
            dragons=dragons,
            dragon_pair=dragon_pair,
            all_honor=all_honor,
            suits=suits,
            has_honor=has_honor,
            concealed_tri=concealed_tri,
            all_exposed=all_exposed,
            shapes=shapes,
            wait_count=wait_count,
            profile=profile,
        )
        variants.append(_price(resolve_replacements(ids, profile), profile, earth_context))
    return variants


def _score_decomposition(
    ctx: WinContext, d: Decomposition, wait_count: int, profile: Profile
) -> list[TaiItem]:
    """The priciest interpretation of one decomposition."""
    variants = _decomposition_variants(ctx, d, wait_count, profile)
    assert variants
    return max(variants, key=lambda its: sum(i.tai for i in its))


def _ligu_items(ctx: WinContext, profile: Profile) -> list[TaiItem]:
    """Price the seven-pairs-and-triplet shape without inventing five melds."""
    ids = ["T41", "T05"]
    if ctx.declared_ting:
        ids.append("T03")
    if ctx.migi:
        ids.append("T42")
    elif not ctx.migi_enabled:
        if ctx.earth_ting and not ctx.human:
            ids.append("T18")
        if profile.policy("earth_ting_from_deal") and ctx.deal_tenpai:
            ids.append("T39" if ctx.winner == ctx.dealer else "T18")
    if ctx.self_draw:
        ids.extend(("T04", "T06"))
    if ctx.heavenly:
        ids.append("T15")
    if ctx.earthly:
        ids.append("T16")
    if ctx.human:
        ids.append("T17")
    counts = tiles.to_counts(list(ctx.concealed))
    triplet = next(t for t, n in enumerate(counts) if n == 3)
    if tiles.is_wind(triplet):
        if triplet == tiles.wind_tile(ctx.round_wind):
            ids.append("T07")
        if triplet == tiles.wind_tile(ctx.seat_wind):
            ids.append("T08")
    elif tiles.is_dragon(triplet):
        ids.append("T09")
    suits, has_honor = _suit_profile(list(ctx.concealed))
    if not suits:
        ids.append("T23")
    elif len(suits) == 1:
        ids.append("T25" if has_honor else "T24")
    if ctx.rob_kong:
        ids.append("T36")
    if ctx.kong_flower:
        ids.append("T37")
    if ctx.last_tile:
        ids.append("T38")
    if ctx.river_tile:
        ids.append("T40")
    return _price(resolve_replacements(ids, profile), profile, None)


def detected_patterns(
    ctx: WinContext, profile: Profile | str | None = None
) -> set[str]:
    return ctx.variant.patterns(ctx, profile)


def _taiwan_patterns(ctx: WinContext, profile: Profile | str | None) -> set[str]:
    """Every pattern the hand qualifies for, over all of its interpretations.

    Modified in this fork: the differential test against the reference library
    compares the patterns of a hand instead of its price, so the patterns of
    every decomposition and every placement of the winning tile are unioned
    here.  The ids are already resolved against the profile's replacements.
    """
    prof = get_profile(profile) if profile is not None else default_profile()
    out: set[str] = set()
    if ctx.win_tile is not None:
        counts = tiles.to_counts(list(ctx.concealed))
        n_melds = len(ctx.melds)
        if ctx.ligu_enabled and is_ligu_complete(counts, n_melds):
            out.update(item.id for item in _ligu_items(ctx, prof))
        ds = decompositions(counts, n_melds, (ctx.hand_size - 1) // 3)
        if ds:
            wait_count = _wait_count(ctx, counts, n_melds)
            for d in ds:
                for items in _decomposition_variants(ctx, d, wait_count, prof):
                    out.update(item.id for item in items)
    return out


def score_hand(ctx: WinContext, profile: Profile | str | None = None) -> HandScore:
    """Best tai interpretation of the winning hand (dealer tai excluded)."""
    return ctx.variant.score(ctx, profile)


def _score_taiwan(ctx: WinContext, profile: Profile | str | None) -> HandScore:
    prof = get_profile(profile) if profile is not None else default_profile()
    items: list[TaiItem] = []
    complete = False
    if ctx.win_tile is not None:
        counts = tiles.to_counts(list(ctx.concealed))
        n_melds = len(ctx.melds)
        if ctx.ligu_enabled and is_ligu_complete(counts, n_melds):
            complete = True
            items = _ligu_items(ctx, prof)
        ds = decompositions(counts, n_melds, (ctx.hand_size - 1) // 3)
        if ds:
            complete = True
            # Modified in this fork: the table-free check in engine.hu replaces the
            # precomputed shanten tables, so scoring needs no binary data file.
            wait_count = _wait_count(ctx, counts, n_melds)
            candidates = [_score_decomposition(ctx, d, wait_count, prof) for d in ds]
            candidates.append(items)
            items = max(candidates, key=lambda its: sum(i.tai for i in its))

    if ctx.flower_win is None:
        flower_wind = ctx.seat_wind if ctx.flower_seat_wind is None else ctx.flower_seat_wind
        items += flower_items(ctx.flowers, flower_wind, prof)
    elif ctx.flower_win is FlowerWin.EIGHT:
        items.append(TaiItem("T13", prof.tai_of("T13")))
    else:
        items.append(TaiItem("T14", prof.tai_of("T14")))
    if ctx.flower_win is not None and ctx.deal_flower_win:
        items.append(TaiItem("T12", prof.tai_of("T12")))
    if not items or sum(i.tai for i in items) == 0:
        items.append(TaiItem("T00", prof.tai_of("T00")))
    return HandScore(items, complete)


# ---------------------------------------------------------------------------
# settlement
# ---------------------------------------------------------------------------

def _apply_cap(tai: int, rules: ScoringRules) -> int:
    return tai if rules.tai_cap is None else min(tai, rules.tai_cap)


def settle(
    ctx: WinContext,
    rules: ScoringRules | None = None,
    profile: Profile | str | None = None,
) -> Settlement:
    """Score a win and compute everyone's payment (positive = receives)."""
    rules = rules or ScoringRules(ruleset=ctx.ruleset)
    if ctx.ruleset != rules.ruleset:
        raise ValueError("Settlement and win context have different rulesets")
    return ctx.variant.settle(ctx, rules, profile)


def _settle_taiwan(ctx: WinContext, rules: ScoringRules,
                   profile: Profile | str | None) -> Settlement:
    prof = get_profile(profile) if profile is not None else get_profile(rules.profile)
    score = score_hand(ctx, prof)
    d_tai = dealer_tai(ctx.dealer_streak)
    others = [p for p in range(4) if p != ctx.winner]
    hand_tai = score.tai
    extras: dict[int, list[TaiItem]] = {}

    fw = ctx.flower_win
    if fw is FlowerWin.EIGHT:
        payers = others
    elif fw is FlowerWin.ROB_HELD_SEVEN:
        assert ctx.robbed_from is not None
        payers = [ctx.robbed_from]
    elif fw is FlowerWin.ROB_DREW_EIGHTH:
        assert ctx.robbed_from is not None
        if score.hand_complete:
            # treated as self-draw: everyone pays the hand; flower part paid separately
            payers = others
            flower_part = [i for i in score.items if i.id in ("T14", "T12")]
            hand_tai = sum(i.tai for i in score.items if i.id not in ("T14", "T12"))
            own_flowers = tuple(f for f in ctx.flowers if f not in _robbed_flower(ctx))
            for p in others:
                extras[p] = (
                    flower_part
                    if p == ctx.robbed_from
                    else flower_items(
                        own_flowers,
                        ctx.seat_wind if ctx.flower_seat_wind is None else ctx.flower_seat_wind,
                        prof,
                    )
                )
        else:
            payers = [ctx.robbed_from]
    elif ctx.self_draw:
        payers = others
    else:
        assert ctx.loser is not None
        payers = [ctx.loser]

    tai_by_payer: dict[int, int] = {}
    payments = [0, 0, 0, 0]
    for p in payers:
        tai_p = hand_tai + sum(i.tai for i in extras.get(p, []))
        if ctx.dealer in (ctx.winner, p):
            tai_p += d_tai
        tai_p = _apply_cap(tai_p, rules)
        tai_by_payer[p] = tai_p
        amount = rules.base_points + tai_p * rules.tai_points
        payments[p] -= amount
        payments[ctx.winner] += amount

    return Settlement(
        winner=ctx.winner,
        payers=payers,
        hand_items=score.items,
        dealer_tai=d_tai if ctx.dealer == ctx.winner or ctx.dealer in payers else 0,
        tai_by_payer=tai_by_payer,
        payments=payments,
        extra_by_payer=extras,
    )


def _robbed_flower(ctx: WinContext) -> tuple[int, ...]:
    """The flower taken in 七搶一.

    Modified in this fork: the engine states which flower was robbed.  Upstream
    assumed it was the winner's last flower, which is wrong whenever the winner
    held the eighth flower before drawing it.
    """
    if ctx.robbed_flower is not None:
        return (ctx.robbed_flower,)
    return ctx.flowers[-1:] if ctx.flowers else ()


# `PATTERNS` is re-exported for callers that want the whole table.
__all__.append("PATTERNS")
