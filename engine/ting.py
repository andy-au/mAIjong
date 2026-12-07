"""Tenpai detection, waiting tiles, and discards that leave the hand tenpai.

Modified in this fork: the queries take the per-kind number of tiles the melds
hold (`engine.hand.meld_counts`), so that a hand with melds is measured against
the wall it can actually draw from.
"""

from __future__ import annotations

from engine.shanten import shanten, shanten_after_discards, uke_ire


def is_tenpai(hand_34: list[int], n_melds: int, fixed: list[int] | None = None) -> bool:
    """For a 3n+1 concealed part."""
    return shanten(hand_34, n_melds, fixed) == 0


def waiting_tiles(
    hand_34: list[int], n_melds: int, fixed: list[int] | None = None
) -> list[int]:
    """Winning tiles of a tenpai 3n+1 hand ([] if not tenpai)."""
    if shanten(hand_34, n_melds, fixed) != 0:
        return []
    return uke_ire(hand_34, n_melds, fixed)


def tenpai_discards(
    hand_34: list[int], n_melds: int, fixed: list[int] | None = None
) -> list[int]:
    """Tiles of a 3n+2 hand whose discard leaves the hand tenpai."""
    return [
        t
        for t, sh in shanten_after_discards(hand_34, n_melds, fixed).items()
        if sh == 0
    ]
