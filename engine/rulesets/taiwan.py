from __future__ import annotations

from typing import TYPE_CHECKING

from engine.hu import is_ligu_complete
from engine.profile import get_profile
from engine.rulesets.base import Ruleset
from engine.wall import WALL_RESERVE

if TYPE_CHECKING:
    from engine.profile import Profile
    from engine.score import HandScore, ScoringRules, Settlement, WinContext


class Taiwan(Ruleset):
    def extra_complete(self, rules: ScoringRules, counts: list[int], melds: int) -> bool:
        return rules.ligu and is_ligu_complete(counts, melds)

    def extra_waits(self, rules: ScoringRules, counts: list[int], melds: int) -> list[int]:
        if not rules.ligu or melds or sum(counts) != self.hand_size:
            return []
        out = []
        for tile in range(34):
            if counts[tile] >= 4:
                continue
            counts[tile] += 1
            if is_ligu_complete(counts):
                out.append(tile)
            counts[tile] -= 1
        return out

    def flowers(self, rules: ScoringRules) -> bool:
        return True

    def minimum(self, rules: ScoringRules) -> int:
        return int(get_profile(rules.profile).rule("min_tai", 0))

    def score(self, ctx: WinContext, profile: Profile | str | None) -> HandScore:
        from engine.score import _score_taiwan

        return _score_taiwan(ctx, profile)

    def patterns(self, ctx: WinContext, profile: Profile | str | None) -> set[str]:
        from engine.score import _taiwan_patterns

        return _taiwan_patterns(ctx, profile)

    def settle(self, ctx: WinContext, rules: ScoringRules,
               profile: Profile | str | None) -> Settlement:
        from engine.score import _settle_taiwan

        return _settle_taiwan(ctx, rules, profile)


TAIWAN = Taiwan(
    id="taiwan", label="台灣十六張", hand_size=16, unit="tai",
    settings="taiwan", agent="taiwan", center_claim=True, pass_mode="renew",
    reserve=WALL_RESERVE, reserve_on_kong=True, block_exposed_kong_win=True,
    last_no_calls=3, repeat_dealer=True, winds_from_break=True, flower_wins="taiwan",
    flower_replacement_bonus=True, earthly_after_call=True,
    match_fields=("base_points", "tai_points", "migi_rounds", "ligu", "tai_cap", "profile"),
)
