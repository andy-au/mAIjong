"""Rules shared by the four-seat, 13/16-tile engine. No imports of backend or AI."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from engine.profile import Profile
    from engine.score import HandScore, ScoringRules, Settlement, WinContext


@dataclass(frozen=True, slots=True, kw_only=True)
class Ruleset:
    id: str
    label: str
    hand_size: Literal[13, 16]
    unit: Literal["tai", "faan"]
    settings: Literal["hong_kong", "taiwan"]
    agent: str
    match_fields: tuple[str, ...]
    version: int = 1
    pass_mode: Literal["none", "renew"] = "none"
    allow_chi: bool = True
    center_claim: bool = False
    orphans: bool = False
    reserve: int = 0
    reserve_on_kong: bool = False
    block_exposed_kong_win: bool = False
    last_no_calls: int = 0
    repeat_dealer: bool = False
    winds_from_break: bool = False
    allow_bao: bool = False
    flower_wins: Literal["hong_kong", "taiwan", "none"] = "none"
    flower_replacement_bonus: bool = False
    earthly_after_call: bool = False

    def validate(self, rules: ScoringRules) -> None:
        """Validate variant-specific room settings before accepting players."""

    def extra_complete(self, rules: ScoringRules, counts: list[int], melds: int) -> bool:
        return False

    def extra_waits(self, rules: ScoringRules, counts: list[int], melds: int) -> list[int]:
        return []

    def flowers(self, rules: ScoringRules) -> bool:
        return False

    def minimum(self, rules: ScoringRules) -> int:
        return 0

    def score(self, ctx: WinContext, profile: Profile | str | None) -> HandScore:
        raise NotImplementedError

    def patterns(self, ctx: WinContext, profile: Profile | str | None) -> set[str]:
        return {item.id for item in self.score(ctx, profile).items}

    def settle(self, ctx: WinContext, rules: ScoringRules,
               profile: Profile | str | None) -> Settlement:
        raise NotImplementedError
