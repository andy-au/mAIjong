"""Win detection and decomposition of complete hands.

A complete concealed part splits into (5 - n_melds) groups plus one pair. Scoring needs
every decomposition and every role the winning tile can play in it, because tai depend on
the interpretation (e.g. 平胡 needs a two-sided wait, 中洞 a closed wait).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from engine.shanten import is_complete

SEQ = "S"
TRI = "T"


@dataclass(frozen=True, slots=True)
class Group:
    kind: str  # SEQ or TRI
    tile: int  # first tile of a sequence, or the triplet tile

    def tiles(self) -> tuple[int, int, int]:
        if self.kind == SEQ:
            return (self.tile, self.tile + 1, self.tile + 2)
        return (self.tile, self.tile, self.tile)


@dataclass(frozen=True, slots=True)
class Decomposition:
    groups: tuple[Group, ...]
    pair: int


class WaitShape(StrEnum):
    RYANMEN = "RYANMEN"  # two-sided (兩面)
    KANCHAN = "KANCHAN"  # closed middle (中洞)
    PENCHAN = "PENCHAN"  # edge (邊張)
    TANKI = "TANKI"  # pair wait (單釣)
    SHANPON = "SHANPON"  # dual pon wait (雙碰)


@dataclass(frozen=True, slots=True)
class Placement:
    """Where the winning tile sits inside a decomposition."""

    group_index: int | None  # None = in the pair
    shape: WaitShape


def is_win(hand_34: list[int], n_melds: int) -> bool:
    return is_complete(hand_34, n_melds)


# ---------------------------------------------------------------------------
# table-free completeness / tenpai checks
#
# Added in this fork: `engine.shanten` answers these questions from precomputed
# binary tables, which the scoring path then depends on implicitly (a 505 KB file
# shipped with the package).  The functions below are plain recursion over the 34
# tile counts: slower than a table lookup, but they need no data files, and the
# scoring path only asks the question once per hand.
# ---------------------------------------------------------------------------


def can_form(counts: list[int], melds_left: int, pair_left: bool) -> bool:
    """Can the tile counts be split into `melds_left` melds and (maybe) one pair?

    `counts` is modified in place and restored before returning.
    """
    i = 0
    while i < 34 and counts[i] == 0:
        i += 1
    if i == 34:
        return melds_left == 0 and not pair_left
    if counts[i] >= 3:  # triplet
        counts[i] -= 3
        ok = can_form(counts, melds_left - 1, pair_left)
        counts[i] += 3
        if ok:
            return True
    if i < 27 and i % 9 <= 6 and counts[i + 1] and counts[i + 2]:  # sequence
        counts[i] -= 1
        counts[i + 1] -= 1
        counts[i + 2] -= 1
        ok = can_form(counts, melds_left - 1, pair_left)
        counts[i] += 1
        counts[i + 1] += 1
        counts[i + 2] += 1
        if ok:
            return True
    if pair_left and counts[i] >= 2:  # the pair
        counts[i] -= 2
        ok = can_form(counts, melds_left, False)
        counts[i] += 2
        if ok:
            return True
    return False


def is_complete_plain(hand_34: list[int], n_melds: int) -> bool:
    """Table-free version of `is_complete`: (5 - n_melds) melds plus one pair."""
    counts = list(hand_34)
    need = 5 - n_melds
    if sum(counts) != 3 * need + 2:
        return False
    return can_form(counts, need, True)


def winning_tiles(
    hand_34: list[int], n_melds: int, fixed: list[int] | None = None
) -> list[int]:
    """Tiles that complete the hand (a 3n+1 concealed part), table-free.

    This is the same question `engine.ting.waiting_tiles` answers with the
    precomputed shanten tables; the scoring path uses this one instead so that it
    does not depend on a binary data file.

    Modified in this fork: `fixed` is the per-kind number of tiles the melds
    already hold, so that a tile the wall has run out of is not offered.
    """
    counts = list(hand_34)
    need = 5 - n_melds
    if sum(counts) != 3 * need + 1:
        return []
    out: list[int] = []
    for t in range(34):
        if counts[t] + (fixed[t] if fixed else 0) >= 4:
            continue
        counts[t] += 1
        if can_form(counts, need, True):
            out.append(t)
        counts[t] -= 1
    return out


def is_tenpai_plain(
    hand_34: list[int], n_melds: int, fixed: list[int] | None = None
) -> bool:
    """Table-free tenpai check for a 3n+1 concealed part."""
    return bool(winning_tiles(hand_34, n_melds, fixed))


def decompositions(hand_34: list[int], n_melds: int) -> list[Decomposition]:
    """All distinct ways to split a complete concealed part into groups + pair."""
    need = 5 - n_melds
    counts = list(hand_34)
    if sum(counts) != 3 * need + 2:
        return []
    out: set[Decomposition] = set()

    def split(i: int, acc: list[Group]) -> list[tuple[Group, ...]]:
        while i < 34 and counts[i] == 0:
            i += 1
        if i == 34:
            return [tuple(acc)]
        results: list[tuple[Group, ...]] = []
        if counts[i] >= 3:
            counts[i] -= 3
            acc.append(Group(TRI, i))
            results += split(i, acc)
            acc.pop()
            counts[i] += 3
        if i < 27 and i % 9 <= 6 and counts[i + 1] and counts[i + 2]:
            for j in (i, i + 1, i + 2):
                counts[j] -= 1
            acc.append(Group(SEQ, i))
            results += split(i, acc)
            acc.pop()
            for j in (i, i + 1, i + 2):
                counts[j] += 1
        return results

    for p in range(34):
        if counts[p] >= 2:
            counts[p] -= 2
            for groups in split(0, []):
                if len(groups) == need:
                    out.add(Decomposition(tuple(sorted(groups, key=lambda g: (g.tile, g.kind))), p))
            counts[p] += 2
    return sorted(out, key=lambda d: (d.pair, [(g.tile, g.kind) for g in d.groups]))


def placements(d: Decomposition, win_tile: int) -> list[Placement]:
    """Every role the winning tile can play in decomposition d."""
    out: list[Placement] = []
    if d.pair == win_tile:
        out.append(Placement(None, WaitShape.TANKI))
    for idx, g in enumerate(d.groups):
        if win_tile not in g.tiles():
            continue
        if g.kind == TRI:
            out.append(Placement(idx, WaitShape.SHANPON))
            continue
        pos = win_tile - g.tile
        rank = g.tile % 9 + 1  # rank of the first tile
        if pos == 1:
            shape = WaitShape.KANCHAN
        elif pos == 0:
            shape = WaitShape.PENCHAN if rank == 7 else WaitShape.RYANMEN
        else:
            shape = WaitShape.PENCHAN if rank == 1 else WaitShape.RYANMEN
        out.append(Placement(idx, shape))
    return out
