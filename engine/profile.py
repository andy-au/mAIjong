"""Rules profiles — the JSON files that define a tai table and its rule variants.

Added in this fork (the upstream engine hard-coded the tai table in `engine/score.py`).

Taiwanese mahjong has no official rulebook: the same hand is worth a different
number of tai depending on the table you play at.  A competitive platform cannot
hard-code one opinion, so the tai table lives in a *profile* (a JSON file) and the
engine only knows how to *apply* a profile.

A profile may set, per pattern id:

``values``
    the tai value of the pattern (defaults to `engine.patterns.Pattern.default_tai`)
``context_values``
    a value that only applies in a given situation, e.g. ``{"T04": {"earth_ting": 2}}``
``supersedes``
    the patterns this one replaces (defaults to the table in `engine.patterns`)
``disabled``
    patterns that do not count at all under this profile

It also carries two kinds of switches:

``policies``
    flags consumed by the scorer (see `KNOWN_POLICIES`)
``rules``
    game-level switches (see `KNOWN_RULES`); these are declarative here and are
    enforced by the game engine, not by the scorer

Everything is validated when the profile is loaded: unknown pattern ids, unknown
policy names, negative tai and cycles in the supersede relation are all errors.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.patterns import PATTERNS

#: The profile used when nothing else is specified.
DEFAULT_PROFILE = "taiwan-standard"

#: Policy flags the scorer understands.
KNOWN_POLICIES = frozenset(
    {
        # Optional restrictions on 平胡.
        "pinghu_requires_menzen",
        "pinghu_requires_two_waits",
        # 花槓 stacks with 正花 instead of replacing it.
        "huagang_stacks_zhenghua",
        # 地聽 / 天聽 are also awarded for a hand that was tenpai when it was
        # dealt (起手聽牌): the dealer gets 天聽 (T39), the others 地聽 (T18).
        # When false, 地聽 keeps the upstream meaning only: declaring ready on
        # the first discard.
        "earth_ting_from_deal",
    }
)

#: Game-level switches, declared in the profile and enforced by the game engine.
KNOWN_RULES = frozenset(
    {
        "min_tai",  # minimum tai a hand must have to be allowed to win (0 = 0台可胡)
        "double_ron",  # 一炮多聞
        "guoshui_blocks_self_draw",  # 過水 blocks a later self-draw
        "baxian_standalone_win",  # 八仙過海 counts as a win by itself
    }
)


class ProfileError(ValueError):
    """Raised when a profile file is malformed or internally inconsistent."""


@dataclass(frozen=True)
class Profile:
    """A loaded, validated rules profile."""

    name: str
    version: int = 1
    description: str = ""
    base_points: int = 100
    tai_points: int = 50
    tai_cap: int | None = None
    values: Mapping[str, int] = field(default_factory=dict)
    context_values: Mapping[str, Mapping[str, int]] = field(default_factory=dict)
    supersedes: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    disabled: frozenset[str] = frozenset()
    policies: Mapping[str, bool] = field(default_factory=dict)
    rules: Mapping[str, Any] = field(default_factory=dict)
    source: str | None = None

    # -- lookups ---------------------------------------------------------

    def tai_of(self, pid: str, context: str | None = None) -> int:
        """Tai value of a pattern, optionally in a specific context."""
        if context is not None:
            ctx = self.context_values.get(pid)
            if ctx and context in ctx:
                return ctx[context]
        if pid in self.values:
            return self.values[pid]
        try:
            return PATTERNS[pid].default_tai
        except KeyError:
            raise ProfileError(f"unknown tai pattern {pid!r}") from None

    def supersedes_of(self, pid: str) -> tuple[str, ...]:
        """Patterns replaced by `pid`."""
        if pid in self.supersedes:
            return self.supersedes[pid]
        return PATTERNS[pid].supersedes if pid in PATTERNS else ()

    def is_enabled(self, pid: str) -> bool:
        return pid not in self.disabled

    def policy(self, flag: str) -> bool:
        return bool(self.policies.get(flag, False))

    def rule(self, key: str, default: Any = None) -> Any:
        return self.rules.get(key, default)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "base_points": self.base_points,
            "tai_points": self.tai_points,
            "tai_cap": self.tai_cap,
            "values": dict(self.values),
            "context_values": {k: dict(v) for k, v in self.context_values.items()},
            "supersedes": {k: list(v) for k, v in self.supersedes.items()},
            "disabled": sorted(self.disabled),
            "policies": dict(self.policies),
            "rules": dict(self.rules),
        }

    # -- construction ----------------------------------------------------

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], source: str | None = None) -> Profile:
        if not isinstance(data, Mapping):
            raise ProfileError("profile must be a JSON object")
        name = str(data.get("name") or (Path(source).stem if source else "") or "")
        if not name:
            raise ProfileError("profile needs a name")

        settlement = data.get("settlement") or {}
        if not isinstance(settlement, Mapping):
            raise ProfileError("settlement must be an object")

        values = _int_map(data.get("values") or {}, "values")
        raw_ctx = data.get("context_values") or {}
        if not isinstance(raw_ctx, Mapping):
            raise ProfileError("context_values must be an object")
        context_values: dict[str, dict[str, int]] = {}
        for pid, ctxs in raw_ctx.items():
            if not isinstance(ctxs, Mapping):
                raise ProfileError(f"context_values[{pid!r}] must be an object")
            context_values[pid] = _int_map(ctxs, f"context_values[{pid!r}]")

        raw_sup = data.get("supersedes") or {}
        if not isinstance(raw_sup, Mapping):
            raise ProfileError("supersedes must be an object")
        supersedes: dict[str, tuple[str, ...]] = {}
        for pid, targets in raw_sup.items():
            if isinstance(targets, str):
                targets = [targets]
            if not isinstance(targets, (list, tuple)):
                raise ProfileError(f"supersedes[{pid!r}] must be a list")
            supersedes[pid] = tuple(str(t) for t in targets)

        disabled = data.get("disabled") or []
        if not isinstance(disabled, (list, tuple)):
            raise ProfileError("disabled must be a list")

        policies = data.get("policies") or {}
        if not isinstance(policies, Mapping):
            raise ProfileError("policies must be an object")

        rules = data.get("rules") or {}
        if not isinstance(rules, Mapping):
            raise ProfileError("rules must be an object")

        prof = cls(
            name=name,
            version=int(data.get("version", 1)),
            description=str(data.get("description", "")),
            base_points=int(settlement.get("base_points", 100)),
            tai_points=int(settlement.get("tai_points", 50)),
            tai_cap=settlement.get("tai_cap"),
            values=values,
            context_values=context_values,
            supersedes=supersedes,
            disabled=frozenset(str(d) for d in disabled),
            policies={str(k): bool(v) for k, v in policies.items()},
            rules={str(k): v for k, v in rules.items()},
            source=source,
        )
        prof.validate()
        return prof

    # -- validation ------------------------------------------------------

    def validate(self) -> None:
        known = set(PATTERNS)
        for pid in self.values:
            if pid not in known:
                raise ProfileError(f"unknown tai pattern {pid!r} in values")
        for pid, ctxs in self.context_values.items():
            if pid not in known:
                raise ProfileError(f"unknown tai pattern {pid!r} in context_values")
            for value in ctxs.values():
                if value < 0:
                    raise ProfileError(f"negative tai for {pid!r}")
        for pid in self.disabled:
            if pid not in known:
                raise ProfileError(f"unknown tai pattern {pid!r} in disabled")
        for pid, targets in self.supersedes.items():
            if pid not in known:
                raise ProfileError(f"unknown tai pattern {pid!r} in supersedes")
            for t in targets:
                if t not in known:
                    raise ProfileError(f"unknown tai pattern {t!r} in supersedes[{pid!r}]")
        for pid, value in self.values.items():
            if value < 0:
                raise ProfileError(f"negative tai for {pid!r}")
        for flag in self.policies:
            if flag not in KNOWN_POLICIES:
                raise ProfileError(f"unknown policy {flag!r}")
        for key in self.rules:
            if key not in KNOWN_RULES:
                raise ProfileError(f"unknown rule {key!r}")
        if self.base_points < 0 or self.tai_points < 0:
            raise ProfileError("settlement values must not be negative")
        if self.tai_cap is not None and self.tai_cap < 1:
            raise ProfileError("tai_cap must be >= 1")
        _check_acyclic(self.effective_supersedes())

    def effective_supersedes(self) -> dict[str, tuple[str, ...]]:
        """The supersede relation actually in force (table defaults + overrides)."""
        return {
            pid: self.supersedes.get(pid, p.supersedes) for pid, p in PATTERNS.items()
        }


def _int_map(raw: Any, label: str) -> dict[str, int]:
    if not isinstance(raw, Mapping):
        raise ProfileError(f"{label} must be an object")
    out: dict[str, int] = {}
    for k, v in raw.items():
        if not isinstance(v, int) or isinstance(v, bool):
            raise ProfileError(f"{label}[{k!r}] must be an integer")
        out[str(k)] = int(v)
    return out


def _check_acyclic(supersedes: Mapping[str, tuple[str, ...]]) -> None:
    """Reject a supersede relation that contains a cycle."""
    colour: dict[str, int] = {}  # 0 = visiting, 1 = done

    def visit(node: str, path: tuple[str, ...]) -> None:
        state = colour.get(node)
        if state == 1:
            return
        if state == 0:
            cycle = " -> ".join(path + (node,))
            raise ProfileError(f"supersede relation has a cycle: {cycle}")
        colour[node] = 0
        for target in supersedes.get(node, ()):
            visit(target, path + (node,))
        colour[node] = 1

    for node in supersedes:
        visit(node, ())


# ---------------------------------------------------------------------------
# loading
# ---------------------------------------------------------------------------

def _search_dirs() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("MAIJONG_PROFILE_DIR")
    if env:
        dirs.append(Path(env))
    here = Path(__file__).resolve().parent
    dirs.append(here / "profiles")  # packaged with the wheel
    dirs.append(here.parent / "config" / "profiles")  # source checkout
    return dirs


def profile_path(name: str) -> Path | None:
    """Locate the file backing a named profile."""
    for directory in _search_dirs():
        candidate = directory / f"{name}.json"
        if candidate.is_file():
            return candidate
    return None


def available_profiles() -> list[str]:
    """Names of every profile that can be loaded."""
    names: set[str] = set()
    for directory in _search_dirs():
        if not directory.is_dir():
            continue
        for path in directory.glob("*.json"):
            names.add(path.stem)
    return sorted(names)


def load_profile(path: str | Path) -> Profile:
    """Load and validate a profile from a JSON file."""
    p = Path(path)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProfileError(f"{p}: invalid JSON ({exc})") from None
    return Profile.from_dict(raw, source=str(p))


def get_profile(name: str | Profile | None = None) -> Profile:
    """Return a profile by name (cached).  A `Profile` is returned unchanged."""
    if isinstance(name, Profile):
        return name
    key = name or DEFAULT_PROFILE
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    path = profile_path(key)
    if path is None:
        raise ProfileError(
            f"unknown rules profile {key!r}; available: {', '.join(available_profiles())}"
        )
    prof = load_profile(path)
    _CACHE[key] = prof
    return prof


def default_profile() -> Profile:
    return get_profile(DEFAULT_PROFILE)


_CACHE: dict[str, Profile] = {}
