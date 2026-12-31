"""Explicit IDs always win. Only pre-registry clients may infer a game from tile count."""
from engine.rulesets.base import Ruleset
from engine.rulesets.hong_kong import HONG_KONG
from engine.rulesets.taiwan import TAIWAN

RULESETS: dict[str, Ruleset] = {}


def register(spec: Ruleset) -> None:
    if not spec.id or spec.id in RULESETS or spec.hand_size not in (13, 16) or spec.version < 1:
        raise ValueError(f"Invalid or duplicate ruleset: {spec.id}")
    RULESETS[spec.id] = spec


register(HONG_KONG)
register(TAIWAN)


def resolve(ruleset: str | None = None, hand_size: int | None = None,
            version: int | None = None) -> Ruleset:
    if hand_size is not None and hand_size not in (13, 16):
        raise ValueError("hand_size must be 13 or 16")
    if ruleset is None:
        ruleset = "hong_kong" if hand_size == 13 else "taiwan"
    spec = RULESETS.get(ruleset)
    if spec is None:
        raise ValueError(f"Unknown ruleset: {ruleset}")
    if hand_size is not None and hand_size != spec.hand_size:
        raise ValueError(f"{ruleset} requires hand_size={spec.hand_size}")
    if version is not None and version != spec.version:
        raise ValueError(f"Unsupported {ruleset} version: {version}")
    return spec


class RulesetBinding:
    """Normalize legacy dataclass inputs once. Keep serialized snapshots primitive."""
    __slots__ = ()
    ruleset: str
    ruleset_version: int
    hand_size: int

    def __post_init__(self) -> None:
        spec = resolve(self.ruleset or None, self.hand_size or None, self.ruleset_version or None)
        object.__setattr__(self, "ruleset", spec.id)
        object.__setattr__(self, "ruleset_version", spec.version)
        object.__setattr__(self, "hand_size", spec.hand_size)

    @property
    def variant(self) -> Ruleset:
        return RULESETS[self.ruleset]
