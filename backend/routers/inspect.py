"""Hand inspector API (Phase 4): the web face of `engine.inspect`.

Added in this fork: the engine's inspection core is shared by the command line
(`python -m engine.inspect`) and by this endpoint, so the two cannot drift
apart.  The request uses the same notation as the command line: a hand written
as `123m 456m 789m 123p 55p`, melds written one per line as `chi 123m`,
`pon 5m` or `kong 5m`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from engine import tiles
from engine.inspect import analyse, parse_melds
from engine.patterns import PATTERNS
from engine.profile import available_profiles, get_profile

router = APIRouter(prefix="/inspect", tags=["inspect"])


class InspectIn(BaseModel):
    hand: str = Field(min_length=1, max_length=200,
                      description="手牌，例如 123m 456m 789m 123p 55p")
    melds: str = Field(default="", max_length=500,
                       description="副露，每行一組：chi 123m / pon 5m / kong 5m")
    profile: str | None = Field(default=None, description="規則 profile，預設 taiwan-standard")
    seat_wind: int = Field(default=0, ge=0, le=3)
    round_wind: int = Field(default=0, ge=0, le=3)
    self_draw: bool = False
    win: str | None = Field(default=None, description="假設以這張牌和牌，例如 5p")


@router.post("")
def inspect(body: InspectIn) -> dict[str, Any]:
    """Shanten, waits, discards and the tai of one hand."""
    if body.profile is not None and body.profile not in available_profiles():
        raise HTTPException(422, f"沒有這個規則 profile：{body.profile}")
    try:
        concealed = tiles.parse(body.hand)
        melds = parse_melds(body.melds)
        win_tile = tiles.parse(body.win)[0] if body.win else None
        return analyse(
            concealed,
            melds,
            profile=body.profile,
            seat_wind=body.seat_wind,
            round_wind=body.round_wind,
            self_draw=body.self_draw,
            win_tile=win_tile,
        )
    except (ValueError, IndexError) as e:
        raise HTTPException(422, str(e)) from e


@router.get("/profiles")
def profiles() -> list[dict[str, Any]]:
    """The rules profiles the engine knows, with their tai tables."""
    out = []
    for name in available_profiles():
        prof = get_profile(name)
        values = prof.to_dict().get("values", {})
        out.append(
            {
                "name": prof.name,
                "description": prof.to_dict().get("description", ""),
                "patterns": {
                    pid: {"name": PATTERNS[pid].name, "tai": tai}
                    for pid, tai in values.items()
                    if pid in PATTERNS
                },
            }
        )
    return out
