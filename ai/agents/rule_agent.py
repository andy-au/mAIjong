"""Rule-based agent: minimise shanten, maximise effective tiles, avoid dangerous tiles.

Each candidate action gets a score; the action is sampled from softmax(score / T),
so the temperature controls difficulty (SPEC 04.4). When an opponent has declared a
ready hand (or the wall is nearly exhausted) the agent weighs deal-in danger more the
further it is from tenpai, folding with far-off hands.
"""

from __future__ import annotations

import logging
import math
import random
from dataclasses import dataclass, replace

from ai.danger import suspected_danger, suspected_threats, tile_danger, visible_counts
from engine import tiles
from engine.actions import Action, ActionType
from engine.game import GameState, Phase
from engine.hand import Meld, MeldType, meld_counts
from engine.hu import ORPHANS
from engine.score import WinContext, score_hand
from engine.shanten import discard_table, shanten

_CHI_OFFSETS = {
    ActionType.CHI_LOW: (-2, -1),
    ActionType.CHI_MID: (-1, 1),
    ActionType.CHI_HIGH: (1, 2),
}


def _orphan_shanten(counts: list[int]) -> int:
    """Distance to the thirteen-orphans hand (only for unmelded 13-tile play)."""
    distinct = sum(counts[t] > 0 for t in ORPHANS)
    pair = any(counts[t] >= 2 for t in ORPHANS)
    return 13 - distinct - int(pair)


def _with_orphan_paths(counts: list[int],
                       table: dict[int, tuple[int, list[int]]]) -> None:
    """Let the rule AI pursue 十三么 when its shape is closer than four melds."""
    for discard, (standard, effective) in table.items():
        rest = list(counts)
        rest[discard] -= 1
        orphan = _orphan_shanten(rest)
        if orphan > standard:
            continue
        useful = []
        for t in ORPHANS:
            if rest[t] == 4:
                continue
            rest[t] += 1
            if _orphan_shanten(rest) < orphan:
                useful.append(t)
            rest[t] -= 1
        useful = sorted(set(effective) | set(useful)) if orphan == standard else sorted(useful)
        table[discard] = (min(standard, orphan), useful)


def _visible_counts(state: GameState, seat: int) -> list[int]:
    """Shared visibility contract for rule scores and danger estimates."""
    return visible_counts(state, seat)


def _hk_winning_outlook(state: GameState, seat: int, concealed: list[int],
                        waits: list[int], seen: list[int],
                        melds: list[Meld] | None = None) -> tuple[int, int]:
    """Live waits that can actually reach the Hong Kong three-faan minimum.

    Return discard-win copies and self-draw-only copies separately because the
    latter are substantially harder to collect.
    """
    melds = state.melds[seat] if melds is None else melds
    ron_live = draw_only_live = 0
    for tile in waits:
        live = max(0, 4 - seen[tile])
        if not live:
            continue
        hand = tuple(sorted([*concealed, tile]))
        ron = WinContext(
            loser=(seat + 1) % 4, tile_from_other=True,
            winner=seat, dealer=state.dealer, dealer_streak=state.dealer_streak,
            seat_wind=state.seat_wind(seat), round_wind=state.round_wind,
            concealed=hand, melds=tuple(melds), flowers=tuple(state.flowers[seat]),
            win_tile=tile, ruleset=state.rules.ruleset,
            hk_flowers=state.rules.hk_flowers,
            hk_closed_faan=state.rules.hk_closed_faan,
        )
        if score_hand(ron).tai >= state.rules.hk_min_faan:
            ron_live += live
        elif score_hand(replace(
            ron, loser=None, tile_from_other=False, self_draw=True,
        )).tai >= state.rules.hk_min_faan:
            draw_only_live += live
    return ron_live, draw_only_live


def _hk_faan_path_bonus(state: GameState, seat: int, counts: list[int], seen: list[int]) -> float:
    """Break shanten ties toward mixed flush, value triplets and all triplets."""
    melds = state.melds[seat]
    meld_suits = {tiles.suit_of(t) for m in melds for t in m.tiles
                  if tiles.is_number(t)}
    bonus = 0.0
    if len(meld_suits) <= 1:
        honors = sum(counts[27:34])
        suits = meld_suits or set(range(3))
        concentration = max(sum(counts[9 * suit:9 * suit + 9]) + honors
                            for suit in suits)
        # Exposed groups still count towards a flush after a claim.
        concentration += 3 * len(melds)
        if concentration >= 7:
            bonus += 0.45 * (concentration - 6)
    value_tiles = {31, 32, 33, 27 + state.seat_wind(seat), 27 + state.round_wind}
    bonus += sum(0.55 if counts[t] == 2 and seen[t] < 4 else 0.9 if counts[t] >= 3 else 0.0
                 for t in value_tiles)
    if not any(not m.is_triplet for m in melds):
        pairs = sum(c >= 3 or (c == 2 and seen[t] < 4) for t, c in enumerate(counts)) + len(melds)
        if pairs >= 3:
            bonus += 0.35 * (pairs - 2)
    return bonus


def _best_discard_shanten(counts: list[int], n_melds: int,
                          fixed: list[int] | None = None,
                          meld_target: int = 5) -> int:
    """The lowest shanten any discard of this hand can reach.

    Modified in this fork: the melds hold copies that the concealed part can no
    longer use, so the shanten has to know about them.
    """
    best = 99
    for t in range(34):
        if counts[t]:
            counts[t] -= 1
            best = min(best, shanten(counts, n_melds, fixed, meld_target))
            counts[t] += 1
    return best


@dataclass(frozen=True)
class RuleParams:
    """Every number the rule agent decides with; the defaults are the original agent.
    `ai.training.tune` searches these against a mixed pool of opponents."""

    w_shanten: float = 10.0  # per step of shanten after the discard
    w_live: float = 0.1  # per unseen copy of the tiles that would improve the hand
    honor_discard: float = 0.05  # small push to let go of isolated honours early
    ting_bonus: float = 0.5  # declaring ready (+1 tai)
    declare: str | int = "always"  # "always" | "never" | N = only with >= N unseen waits
    calls: str = "shanten"  # "shanten" | "keep" | "near" | "ready" | "never"
    value_pon: float = 0.0  # bonus for ponning a dragon or our seat/round wind (1 tai)
    # with calls="shanten": call only when the hand is at most this far from ready after the
    # call (a closed hand keeps the concealed-hand tai); 9 = no limit
    call_pon_max: int = 9
    call_chi_max: int = 9
    # all-pungs hand (碰碰胡, 4 tai): once this many pairs/pungs are held (melded pungs count)
    # and nothing is chowed, breaking a pair costs `toitoi_w` and chows are refused; 0 = off
    toitoi: int = 0
    toitoi_w: float = 0.0
    value_keep: float = 0.0  # cost of breaking a pair of dragons or our seat/round wind
    flush: int = 0  # chase a one-suit hand once this many tiles fit it; 0 = off
    flush_far: float = 4.0  # discard bonus for a stray tile while many remain
    flush_near: float = 12.0  # ... once at most three stray tiles remain
    fold_ready: float = 4.0  # danger weight under a declared threat, hand ready
    fold_one: float = 12.0  # ... one away
    fold_far: float = 40.0  # ... further
    late_wall: int = 24  # drawable tiles left when the late-game caution starts
    fold_late_near: float = 2.0
    fold_late_far: float = 6.0
    # undeclared opponents that look ready (humans often stay silent); 0 turns a sign off
    threat_melds: int = 0  # this many melds marks an opponent as a threat
    threat_turn: int = 0  # ... or this many discards
    threat_scale: float = 0.5  # fold weight against such a threat, relative to a declared one
    # learned danger (ai.danger_model): replaces the hand-made danger and applies on every
    # discard, weighted by how far our own hand is from ready
    danger_model: str = ""
    dm_ready: float = 10.0
    dm_one: float = 25.0
    dm_far: float = 60.0
    dm_always: bool = True  # False: keep the usual fold triggers, use the model only then
    dm_scale: float = 2.0  # model probability → hand-made danger range when dm_always is off
    # Modified in this fork: predictions below this probability are treated as "not
    # dangerous" (0).  The model is a weak ranker, so its small false positives would
    # otherwise cost hand quality without buying any safety; the threshold keeps the
    # penalty for the tiles the model is really sure about.
    dm_threshold: float = 0.0
    # How the learned danger combines with the hand-made one:
    #   "replace" – the model's value replaces the hand-made one
    #   "max"     – the model can only add danger, never remove it
    #   "sum"     – both are added
    dm_mode: str = "replace"
    # Modified in this fork: the model's *ranking* of the tiles is much better than
    # its *numbers* — on unseen deals it puts the real deal-in tile first in ~23 % of
    # the threatening states (base rate 3.5 %) but its probabilities are far too high
    # to be used as they are.  `dm_normalize` therefore scales the tile dangers by
    # their peak, so the most suspected tile counts 1.0 whatever the model says, and
    # `dm_gate` skips the model in the states where it sees no threat at all.
    dm_normalize: bool = False
    dm_gate: float = 0.0
    # Modified in this fork: the danger is measured against the safest tile the agent
    # could play instead (see the scoring code).  A tile that is no more dangerous
    # than the alternatives is not penalised at all.
    dm_relative: bool = False


class RuleAgent:
    name = "rule"

    def __init__(self, temperature: float = 0.0, seed: int | None = None, *,
                 params: RuleParams | None = None, **overrides: object) -> None:
        """`overrides` set single RuleParams fields (declare=4, calls="near", flush=13…)."""
        self.temperature = temperature
        self.rng = random.Random(seed)
        self.params = replace(params or RuleParams(), **overrides)  # type: ignore[arg-type]
        self._model_warned = False

    def _model_danger(self, state: GameState, seat: int) -> list[float] | None:
        """The learned danger of every tile, or None when the model is unavailable.

        The model needs torch and a checkpoint on disk; without either the agent keeps
        using the hand-made danger instead of failing the whole turn.
        """
        path = self.params.danger_model
        if not path:
            return None
        try:
            from ai.danger_model import danger_of

            return [float(x) for x in danger_of(path, state, seat)]
        except Exception as exc:  # torch missing, checkpoint missing, unreadable file
            if not self._model_warned:
                self._model_warned = True
                logging.getLogger(__name__).warning(
                    "danger model %s unavailable (%s); using the hand-made danger",
                    path, exc)
            return None

    # -------------------------------------------------------------- scoring
    def scores(self, state: GameState, seat: int, legal: list[Action]) -> dict[Action, float]:
        P = self.params
        counts = tiles.to_counts(state.hands[seat])
        n_melds = len(state.melds[seat])
        meld_target = state.rules.meld_target
        # Modified in this fork: meld-aware shanten (the melds hold wall copies).
        fixed = meld_counts(state.melds[seat])
        seen = _visible_counts(state, seat)
        out: dict[Action, float] = {}
        if state.phase is Phase.DISCARD:
            # Modified in this fork: the melds hold copies that the concealed
            # part can no longer use, so the shanten has to know about them.
            table = discard_table(counts, n_melds, fixed, meld_target)
            if state.rules.variant.orphans and n_melds == 0:
                _with_orphan_paths(counts, table)
            current = min(sh for sh, _ in table.values())
            # defence weight: 0 while pushing, large when far from tenpai under threat
            fold = 0.0
            suspects: list[int] = []
            if any(state.declared_ting[p] for p in range(4) if p != seat):
                fold = {0: P.fold_ready, 1: P.fold_one}.get(current, P.fold_far)
            else:
                suspects = suspected_threats(state, seat, P.threat_melds, P.threat_turn)
                # Three exposed sets in HK, four in Taiwan: only one group
                # and the pair remain. Use a modest risk adjustment even
                # without a declaration or a neural checkpoint.
                close = suspected_threats(state, seat, meld_target - 1, 0)
                if suspects:
                    fold = P.threat_scale * {0: P.fold_ready, 1: P.fold_one}.get(
                        current, P.fold_far)
                elif close:
                    suspects = close
                    fold = (0.8, 2.0, 4.0)[min(2, max(0, current))]
                elif state.drawable() < P.late_wall:
                    fold = P.fold_late_near if current <= 1 else P.fold_late_far
            flush_suit = self._flush_suit(state, seat, counts)
            toitoi = self._toitoi(state, seat, counts)
            value_tiles = {31, 32, 33, 27 + state.seat_wind(seat), 27 + state.round_wind}
            probs = None
            if P.danger_model and (P.dm_always or fold):
                raw = self._model_danger(state, seat)
                if raw is not None:
                    # Modified in this fork: the model gives a *probability* per tile,
                    # so `dm_scale` is the gain that turns it into a danger value.  The
                    # value is **not** capped at 1: the cap would flatten the model's
                    # ranking (every false positive above 1/scale would tie with the
                    # real deal-ins), and the ranking is the whole point of the model.
                    raw = [float(x) for x in raw]
                    if P.dm_threshold > 0.0:
                        raw = [x if x >= P.dm_threshold else 0.0 for x in raw]
                    peak = max(raw)
                    if peak > 0.0 and peak >= P.dm_gate:
                        if P.dm_relative:
                            # Modified in this fork: what matters is not how dangerous
                            # a tile is in absolute terms but how much more dangerous it
                            # is than the *safest tile we could play instead*.  A tile
                            # that is dangerous but no less dangerous than the rest
                            # costs nothing to keep, so it must not be penalised —
                            # that penalty is what cost the agent its winning rate.
                            playable = [a.tile for a in legal
                                        if a.tile is not None and a.tile < 34
                                        and a.type in (ActionType.DISCARD, ActionType.TING)]
                            if playable:
                                low = min(raw[t] for t in playable)
                                raw = [max(0.0, x - low) / peak for x in raw]
                        elif P.dm_normalize:
                            raw = [x / peak for x in raw]
                        probs = [x * P.dm_scale for x in raw]
                if probs is not None:
                    if P.dm_always:
                        fold = {0: P.dm_ready, 1: P.dm_one}.get(current, P.dm_far)
                    if P.dm_mode == "replace":
                        suspects = []
                # Modified in this fork: when the model is unavailable the hand-made
                # danger keeps its own fold weight — the model's weights belong to the
                # model's scale, and mixing the two would fold at ghosts.
            self.last_fold = fold  # read by agents that build on this one
            for a in legal:
                score = self._turn_score(a, counts, n_melds, seen, table, fixed,
                                         meld_target)
                if (state.rules.variant.agent == "hong_kong" and a.type is ActionType.DISCARD
                        and a.tile is not None):
                    sh, waits = table[a.tile]
                    rest = list(state.hands[seat])
                    rest.remove(a.tile)
                    remaining = tiles.to_counts(rest)
                    score += _hk_faan_path_bonus(state, seat, remaining, seen)
                    if sh == 0:
                        ron, draw_only = _hk_winning_outlook(
                            state, seat, rest, waits, seen)
                        live = sum(max(0, 4 - seen[t]) for t in waits)
                        score -= P.w_live * live
                        if ron or draw_only:
                            score += 1.2 * ron + 0.4 * draw_only
                        else:
                            score -= P.w_shanten + 2.0
                if flush_suit is not None and a.tile is not None and \
                        a.type in (ActionType.DISCARD, ActionType.TING):
                    score += self._flush_bonus(a.tile, flush_suit, counts)
                if a.tile is not None and a.type in (ActionType.DISCARD, ActionType.TING) \
                        and a.tile < 34 and counts[a.tile] >= 2:
                    if toitoi:
                        score -= P.toitoi_w
                    if a.tile in value_tiles and (counts[a.tile] >= 3 or seen[a.tile] < 4):
                        score -= P.value_keep
                if fold and a.type in (ActionType.DISCARD, ActionType.TING) and a.tile is not None:
                    # Modified in this fork: the learned danger and the hand-made one
                    # can be combined (dm_mode).  "replace" uses the model's value
                    # alone, "max" lets the model only add danger, "sum" adds them.
                    handmade = 0.0
                    if suspects:
                        handmade = suspected_danger(state, a.tile, seen, suspects)
                    else:
                        handmade = tile_danger(state, seat, a.tile, seen)
                    if probs is not None:
                        learned = float(probs[a.tile]) if a.tile < 34 else 0.0
                        if P.dm_mode == "max":
                            danger = max(handmade, learned)
                        elif P.dm_mode == "sum":
                            danger = handmade + learned
                        else:
                            danger = learned
                    else:
                        danger = handmade
                    score -= fold * danger
                out[a] = score
        else:
            base = shanten(counts, n_melds, fixed, meld_target)
            if state.rules.variant.orphans and n_melds == 0:
                base = min(base, _orphan_shanten(counts))
            for a in legal:
                score = self._response_score(a, counts, n_melds, base, state, seat,
                                             fixed, meld_target)
                if state.rules.variant.agent == "hong_kong" and a.type in (
                    ActionType.PON, ActionType.KONG, *_CHI_OFFSETS,
                ):
                    score = self._hk_call_score(state, seat, a, seen, score)
                out[a] = score
        return out

    def _hk_call_score(self, state: GameState, seat: int, action: Action,
                       seen: list[int], score: float) -> float:
        """Avoid opening a Hong Kong hand that has no credible three-faan route."""
        if score <= 0 or state.last_discard is None:
            return score
        discarder, tile = state.last_discard
        post = list(state.hands[seat])
        if action.type is ActionType.PON:
            post.remove(tile)
            post.remove(tile)
            meld = Meld(MeldType.PON, (tile, tile, tile), tile, discarder)
        elif action.type is ActionType.KONG:
            for _ in range(3):
                post.remove(tile)
            meld = Meld(MeldType.MING_KONG, (tile,) * 4, tile, discarder)
        else:
            o1, o2 = _CHI_OFFSETS[action.type]
            post.remove(tile + o1)
            post.remove(tile + o2)
            meld = Meld(MeldType.CHI, tuple(sorted((tile, tile + o1, tile + o2))),
                        tile, discarder)
        melds = [*state.melds[seat], meld]
        if action.type is not ActionType.KONG:
            table = discard_table(tiles.to_counts(post), len(melds),
                                  meld_counts(melds), 4)
            ready = [(discard, waits) for discard, (sh, waits) in table.items()
                     if sh == 0]
            if ready:
                for discard, waits in ready:
                    concealed = list(post)
                    concealed.remove(discard)
                    if any(_hk_winning_outlook(state, seat, concealed, waits, seen,
                                               melds)):
                        return score
                return -2.0
        suits = {tiles.suit_of(t) for t in [*post, *(x for m in melds for x in m.tiles)]
                 if tiles.is_number(t)}
        values = {31, 32, 33, 27 + state.seat_wind(seat), 27 + state.round_wind}
        value_groups = sum(m.is_triplet and m.base_tile in values for m in melds)
        pairs = sum(c >= 2 for c in tiles.to_counts(post))
        flower_points = sum(f in state.flowers[seat]
                            for f in tiles.seat_flowers(state.seat_wind(seat)))
        plausible = (len(suits) <= 1 or value_groups + flower_points >= 2
                     or (not any(m.type is MeldType.CHI for m in melds)
                         and pairs + sum(m.is_triplet for m in melds) >= 3))
        return score if plausible else -2.0

    def _toitoi(self, state: GameState, seat: int, counts: list[int]) -> bool:
        """Chasing all pungs: enough pairs/pungs, and no chow among the melds."""
        if not self.params.toitoi:
            return False
        if any(not m.is_triplet for m in state.melds[seat]):
            return False
        groups = sum(1 for c in counts if c >= 2) + len(state.melds[seat])
        return groups >= self.params.toitoi

    def _flush_suit(self, state: GameState, seat: int, counts: list[int]) -> int | None:
        """The suit to chase when enough of the hand (and every meld) already fits it."""
        if not self.params.flush:
            return None
        meld_suits = {tiles.suit_of(t) for m in state.melds[seat] for t in m.tiles
                      if t is not None and not tiles.is_honor(t)}
        if len(meld_suits) > 1:
            return None
        honors = sum(counts[t] for t in range(27, 34))
        best, best_n = None, -1
        for suit in range(3):
            if meld_suits and suit not in meld_suits:
                continue
            n = sum(counts[suit * 9:(suit + 1) * 9]) + honors
            if n > best_n:
                best, best_n = suit, n
        return best if best_n >= self.params.flush else None

    def _flush_bonus(self, tile: int, suit: int, counts: list[int]) -> float:
        if tiles.is_honor(tile) or tiles.suit_of(tile) == suit:
            return 0.0
        off = sum(counts[t] for t in range(27) if tiles.suit_of(t) != suit)
        # few stray tiles left: worth a step of shanten to clear them; many: a tie-breaker
        return self.params.flush_near if off <= 3 else self.params.flush_far

    def _turn_score(
        self, a: Action, counts: list[int], n_melds: int, seen: list[int],
        table: dict[int, tuple[int, list[int]]], fixed: list[int] | None = None,
        meld_target: int = 5,
    ) -> float:
        if a.type is ActionType.HU:
            return 1000.0
        # PASS can be present in synthetic response states and in tests that
        # probe a bot's win preference. It has no discard tile to score.
        if a.type is ActionType.PASS:
            return 0.0
        if a.type is ActionType.KONG:
            assert a.tile is not None
            c = list(counts)
            concealed = c[a.tile] == 4
            c[a.tile] -= 4 if concealed else 1  # added kong upgrades an existing pon
            # the kong holds four copies of the kind (three for an added kong)
            after_fixed = list(fixed) if fixed is not None else [0] * 34
            after_fixed[a.tile] += 4 if concealed else 1
            sh = shanten(c, n_melds + 1 if concealed else n_melds,
                         after_fixed, meld_target)
            before = min(s for s, _ in table.values())
            return 50.0 if sh <= before else -50.0
        assert a.tile is not None
        P = self.params
        sh, uke = table[a.tile]
        live = sum(4 - seen[t] for t in uke)
        score = -P.w_shanten * sh + P.w_live * live
        # mild preference for discarding isolated honours / terminals early
        if tiles.is_honor(a.tile):
            score += P.honor_discard
        if a.type is ActionType.TING:
            if P.declare == "always":
                score += P.ting_bonus  # +1 tai, but the hand is locked and opponents fold
            elif P.declare == "never" or live < int(P.declare):
                score -= P.ting_bonus  # the plain discard of the same tile wins the tie
            else:
                score += P.ting_bonus
        return score

    def _response_score(
        self, a: Action, counts: list[int], n_melds: int, base: int, state: GameState,
        seat: int, fixed: list[int] | None = None, meld_target: int = 5,
    ) -> float:
        if a.type is ActionType.HU:
            return 1000.0
        if a.type is ActionType.PASS:
            return 0.0
        assert state.last_discard is not None
        _, t = state.last_discard
        c = list(counts)
        # Modified in this fork: the new meld takes its copies out of the wall,
        # so the shanten after the call has to know about them.
        after_fixed = list(fixed) if fixed is not None else [0] * 34
        if a.type is ActionType.PON:
            c[t] -= 2
            after_fixed[t] += 3
        elif a.type is ActionType.KONG:
            c[t] -= 3
            after_fixed[t] += 4
            return 1.0 if shanten(c, n_melds + 1, after_fixed, meld_target) <= base else -1.0
        else:
            o1, o2 = _CHI_OFFSETS[a.type]
            c[t + o1] -= 1
            c[t + o2] -= 1
            after_fixed[t] += 1
            after_fixed[t + o1] += 1
            after_fixed[t + o2] += 1
        after = _best_discard_shanten(c, n_melds + 1, after_fixed, meld_target)
        P = self.params
        value_tiles = {31, 32, 33, 27 + state.seat_wind(seat), 27 + state.round_wind}
        if P.value_pon and a.type is ActionType.PON and t in value_tiles and after <= base:
            return 2.0 + P.value_pon  # a value pon is worth a tai even without progress
        if a.type not in (ActionType.PON, ActionType.KONG) and self._toitoi(state, seat, counts):
            return -1.0  # a chow ends the all-pungs hand
        if P.calls == "never":
            return -1.0
        if P.calls == "ready":
            return 2.0 if after <= 0 < base else -1.0
        if P.calls == "near":
            return 2.0 if after < base and after <= 1 else -1.0
        if P.calls == "keep":  # also when the call keeps shanten (more chances to win fast)
            return 2.0 if after < base else (0.5 if after == base else -1.0)
        limit = P.call_pon_max if a.type is ActionType.PON else P.call_chi_max
        return 2.0 if after < base and after <= limit else -1.0

    # -------------------------------------------------------------- policy
    def act(self, state: GameState, seat: int, legal: list[Action]) -> Action:
        scored = self.scores(state, seat, legal)
        if self.temperature < 0.01:
            best = max(scored.values())
            top = [a for a, v in scored.items() if v == best]
            return self.rng.choice(top)
        mx = max(scored.values())
        weights = [math.exp((v - mx) / self.temperature) for v in scored.values()]
        return self.rng.choices(list(scored), weights=weights, k=1)[0]
