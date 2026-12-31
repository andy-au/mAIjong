from __future__ import annotations

from typing import TYPE_CHECKING

from engine.hu import is_thirteen_orphans, thirteen_orphans_waits
from engine.rulesets.base import Ruleset

if TYPE_CHECKING:
    from engine.profile import Profile
    from engine.score import HandScore, ScoringRules, Settlement, WinContext


class HongKong(Ruleset):
    def validate(self, rules: ScoringRules) -> None:
        if rules.hk_max_faan < rules.hk_min_faan:
            raise ValueError("maximum faan must be at least the minimum")
        if rules.hk_scoring == "custom" and (
            len(rules.hk_custom_points) != 13
            or any(not 1 <= points <= 1000000 for points in rules.hk_custom_points)
        ):
            raise ValueError("custom scoring needs 13 positive point values")
        if rules.migi_rounds or rules.ligu:
            raise ValueError("MIGI and 嚦咕 are only available in 16-tile rooms")

    def extra_complete(self, rules: ScoringRules, counts: list[int], melds: int) -> bool:
        return self.orphans and is_thirteen_orphans(counts, melds)

    def extra_waits(self, rules: ScoringRules, counts: list[int], melds: int) -> list[int]:
        return thirteen_orphans_waits(counts, melds) if self.orphans else []

    def flowers(self, rules: ScoringRules) -> bool:
        return rules.hk_flowers

    def minimum(self, rules: ScoringRules) -> int:
        return rules.hk_min_faan

    def score(self, ctx: WinContext, profile: Profile | str | None) -> HandScore:
        from engine.hk_score import score_hk

        return score_hk(ctx)

    def settle(self, ctx: WinContext, rules: ScoringRules,
               profile: Profile | str | None) -> Settlement:
        from engine.hk_score import settle_hk

        return settle_hk(ctx, rules)


HONG_KONG = HongKong(
    id="hong_kong", label="香港十三張", hand_size=13, unit="faan",
    settings="hong_kong", agent="hong_kong", orphans=True, allow_bao=True,
    flower_wins="hong_kong",
    match_fields=("hk_min_faan", "hk_max_faan", "hk_scoring", "hk_min_points",
                  "hk_custom_points", "hk_flowers", "hk_closed_faan", "hk_discard_mode",
                  "hk_bao", "hk_bao_covers_discard"),
)
