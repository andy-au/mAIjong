"""Wall construction, dealing and draw bookkeeping.

Normal draws take wall[0]; flower and kong replacements take wall[-1]. The last
WALL_RESERVE tiles (+1 per kong) may never be drawn.
"""

from __future__ import annotations

import random

from engine.tiles import full_wall

WALL_RESERVE = 16
HAND_SIZE = 16


def opening_roll(
    seed: int | None, dealer: int, wall_tiles: int,
) -> tuple[tuple[int, int, int], int, int]:
    """Dice choose the opening seat; the displayed break leaves eight stacks there.

    The shuffled wall already starts at the displayed break, so this only maps
    its draw order onto the physical wall without changing hands or replay data.
    """
    rng = random.Random((seed or 0) ^ 0xD1CE)
    dice = (rng.randint(1, 6), rng.randint(1, 6), rng.randint(1, 6))
    total = sum(dice)
    return dice, (dealer + total - 1) % 4, min(8, wall_tiles // 8 - 1)


def shuffled_wall(rng: random.Random, *, include_flowers: bool = True) -> list[int]:
    wall = full_wall()
    if not include_flowers:
        wall = [tile for tile in wall if tile < 34]
    rng.shuffle(wall)
    return wall


def deal(wall: list[int], dealer: int,
         hand_size: int = HAND_SIZE) -> tuple[list[list[int]], list[int]]:
    """Deal 13 or 16 tiles per seat; the dealer takes one extra tile."""
    if hand_size not in (13, 16):
        raise ValueError("hand_size must be 13 or 16")
    wall = list(wall)
    hands: list[list[int]] = [[] for _ in range(4)]
    for _ in range(hand_size // 4):
        for k in range(4):
            seat = (dealer + k) % 4
            hands[seat].extend(wall[:4])
            del wall[:4]
    if hand_size == 13:
        for k in range(4):
            hands[(dealer + k) % 4].append(wall.pop(0))
    hands[dealer].append(wall.pop(0))
    return [sorted(h) for h in hands], wall


def drawable(wall: list[int], reserve: int) -> int:
    return len(wall) - reserve
