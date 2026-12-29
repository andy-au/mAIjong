"""Agents and the difficulty-level factory (SPEC 04.4)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from ai.agents.base import Agent
from ai.agents.random_agent import RandomAgent
from ai.agents.rule_agent import RuleAgent, RuleParams


def _load_params(name: str) -> RuleParams | None:
    """Read a RuleParams checkpoint (flat or {"params": …}) from `checkpoints/`."""
    root = Path(__file__).resolve().parents[2]
    for path in (root / "checkpoints" / name, Path("checkpoints") / name):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        try:
            return RuleParams(**(data.get("params", data)))
        except TypeError:
            continue
    return None


LEVEL_TEMPERATURE = {2: 3.0, 3: 1.5, 4: 0.7, 5: 0.1}
# Lv5 parameters from cross-entropy search (ai.training.cem_tune), re-tuned by this fork
# against the "taiwan-standard" tai table (the v1 numbers were tuned under the upstream
# scoring, which the platform no longer uses).
#
# Honest evaluation on deals outside the search range (ai.training.duplicate, 4,000
# paired deals each): against plain rule -1.5 ± 4.8 points/hand (t = -0.31); against the
# v1 parameters +0.6 ± 4.3 (t = +0.15) on the same deals and +2.7 ± 5.4 (t = +0.50) on a
# second set with mixed opponents.  In other words the tuning shows **no significant
# advantage over the plain rule agent**; the CEM fitness of +23 points/hand inside the
# search was the maximum of 160 evaluations on fresh deals, so the selection itself was
# the overfitted part.  These parameters replace the v1 ones because they match the
# current rules table and are never worse than the stale ones.
# The full record is in checkpoints/rule_cem_v2.json.
LEVEL5_PARAMS = RuleParams(w_shanten=9.7702, w_live=0.1157, honor_discard=0.0273,
                           ting_bonus=0.6735, declare="always", calls="shanten",
                           value_pon=0.0631, call_pon_max=5, call_chi_max=9,
                           toitoi=0, toitoi_w=0.8194, value_keep=0.4791, flush=0,
                           flush_far=3.1739, flush_near=12.1446, fold_ready=3.0212,
                           fold_one=8.8537, fold_far=38.1993, late_wall=23,
                           fold_late_near=1.2127, fold_late_far=2.885, threat_melds=4,
                           threat_turn=0, threat_scale=0.4836)
LEVEL_NAMES = {1: "初學", 2: "入門", 3: "普通", 4: "進階", 5: "高手"}

# Hong Kong 13-tile parameters, from this fork's own cross-entropy search
# (ai.training.cem_tune, runs/cem/hk-v1, 30 generations x 8 candidates x 1,000 deals
# on Hong Kong faan rules).  Checked on 6,000 deals *outside* the search range:
# +3.4 ± 0.5 points/hand against the plain rule agent (t = +7.2), and never worse
# than the Taiwanese parameter set on the same rules.
# The full record is in checkpoints/rule_cem_hk_v1.json.
HK_PARAMS = _load_params("rule_cem_hk_v1.json")


def danger_model_path(hand_size: int) -> str:
    """The learned deal-in model for these rules, if the repository carries it.

    Modified in this fork: the model predicts, per tile, the probability that the
    discard really deals in (Hong Kong's three-faan minimum makes many waits harmless).
    An empty string means "no model" — the agent then uses the hand-made danger.
    """
    root = Path(__file__).resolve().parents[2]
    name = "danger_hk_v3.pt" if hand_size == 13 else "danger_v3.pt"
    path = root / "checkpoints" / name
    return str(path) if path.exists() else ""


def danger_wiring(params: RuleParams, hand_size: int) -> RuleParams:
    """Add the learned danger model to a parameter set (Taiwan only — see below).

    Modified in this fork: the model is the **trigger** (it decides when to be
    careful) and the fold weights are the **amount**.  The earlier wiring had it the
    other way round — the hand-made defence decided when to fold and the model only
    said which tile was dangerous — and that was worth almost nothing: the hand-made
    trigger fires only when an opponent has *declared* ready, which on these rules
    never happens (`ScoringRules.migi_rounds` is 0, so `ActionType.TING` is never
    legal and nobody ever declares), and in "max" mode the hand-made danger (0.7)
    swamps the model's scaled probability, so the model changed the discarded tile in
    only 1.2 % of the decisions.

    The **amount** is where the earlier wiring went wrong, and it is worth writing
    down, because the model does not say "how dangerous", it says "how likely".  The
    measured calibration over real Hong Kong decisions is:

      * a playable tile really deals in 0.96 % of the time;
      * the model says 0.017 on average on the tiles we can play, 0.087 on the tiles
        that really deal in, and 0.016 on the safe ones — it is under-confident, but
        it ranks well (AUC 0.94).

    The hand-made fold weights (`fold_ready` 4.1, `fold_one` 12.1, `fold_far` 44.8)
    are *not* a price for a deal-in: they say how willing the agent is to abandon
    its hand, and they are what the cross-entropy search tuned against the score.
    Multiplying one of them by a probability and a scale of 12 produced a penalty of
    44.8 x 12 x 0.087 = 47 points on a tile that really deals in — five shanten
    steps — so the danger model did not guard the hand, it overrode it.  That is
    what the earlier acceptance measured: 25,000 paired Hong Kong deals, the
    deal-in rate fell by 1.10 points of percentage (7.16 % against 8.27 %) and the
    points per hand fell with it, 2.33 ± 1.08.

    The price that survives the game-level acceptance is per rule set, because the
    two rule sets do not price a deal-in the same way.  Under the Taiwanese rules
    the defence pays; under the Hong Kong rules it does not, and the Hong Kong agent
    therefore runs **without** the model.  The README has the measurements; the
    short version is in the two branches below.
    """
    if hand_size == 13:
        # Hong Kong: the model is *not* used.  Its checkpoint is in the repository
        # (and it ranks the dangerous tiles well — AUC 0.94), but under the Hong
        # Kong rules there is no price at which dodging pays:
        #
        #   * 100,000 paired deals of the best wiring found (flat price 12, the
        #     model only speaking when it is really sure): the deal-in rate moved
        #     by -0.06 +/- 0.08 points of percentage — no reduction — while the
        #     win rate fell by 0.17 +/- 0.10 pp in the same three samples;
        #   * speaking even more rarely does not help either: gate 0.25 gave
        #     +0.09 +/- 0.12 pp of deal-ins and -0.28 +/- 0.12 points/hand, gate
        #     0.35 gave +0.17 +/- 0.11 pp and -0.13 +/- 0.11 points/hand;
        #   * the one wiring that does cut the deal-in rate (relative pricing,
        #     price 2) buys -0.41 +/- 0.14 pp of deal-ins with -0.56 +/- 0.18 pp
        #     of win rate and -0.30 +/- 0.14 points/hand.
        #
        # The reason is the exchange rate.  A Hong Kong deal-in costs one extra
        # share (8-16 points), while dodging one costs a step of shanten (~9
        # points) and quite often the win itself — the tuned Hong Kong agent's
        # edge *is* the three-faan path (+3.4 +/- 0.5 points/hand), and dodging
        # walks straight into it.  Under the Taiwanese rules a deal-in destroys a
        # whole hand and the base rate is twice as high (18.6 % against 8.8 %),
        # so the same trade is worth making there.
        return params
    # Taiwan: the tuned fold weights at half strength.  They say how much the hand
    # is worth, so the danger is priced against the hand it would cost.
    path = danger_model_path(hand_size)
    if not path:
        return params
    return replace(params, danger_model=path, dm_always=True, dm_mode="replace",
                   dm_scale=0.5, dm_gate=0.02,
                   dm_ready=params.fold_ready, dm_one=params.fold_one,
                   dm_far=params.fold_far)


#: the old private name, kept so the diff stays readable
_with_danger = danger_wiring


def create_agent(level: int, seed: int | None = None, *, hand_size: int = 16) -> Agent:
    """Lv1 random; Lv2-3 rule-based; Lv4 DQN and Lv5 PPO when a checkpoint exists
    (checkpoints/dqn_latest.pt, checkpoints/ppo_latest.pt), otherwise a low-temperature
    rule agent."""
    # A Hong Kong table cannot be played by a purely random bot: the table
    # rejects sub-three-faan wins, so random level-1 play would spend the whole
    # hand building dead tenpai shapes. Give every 13-tile level the same
    # faan-aware route planner, with a higher temperature for beginners.
    if level <= 1 and hand_size == 13:
        return RuleAgent(3.0, seed, params=_with_danger(HK_PARAMS or RuleParams(), 13))
    if level <= 1:
        return RandomAgent(seed, take_wins=hand_size == 13)
    temperature = LEVEL_TEMPERATURE.get(level, 1.5)
    if hand_size == 13:
        # Existing neural checkpoints were trained on five-meld hands.  Use the
        # four-meld rule agent until dedicated Hong Kong checkpoints exist — but the
        # strongest one carries the Hong Kong parameters this fork tuned for the
        # thirteen-tile faan rules.
        if level == 5 and HK_PARAMS is not None:
            return RuleAgent(0.0, seed, params=_with_danger(HK_PARAMS, 13))
        return RuleAgent(0.0 if level == 5 else temperature, seed,
                         params=_with_danger(RuleParams(), 13))
    if level >= 4:
        try:
            from ai.agents.neural_agent import (
                agent_from_checkpoint,
                best_level5,
                latest_checkpoint,
                level5_spec,
            )

            if level == 5:
                spec = level5_spec()
                if spec is not None:  # a promoted rule-tuned or search agent
                    from ai.simulate import make_agent

                    agent = make_agent(spec, seed if seed is not None else 0)
                    # Modified in this fork: a rule agent that was promoted to Lv5
                    # gets the learned danger model as well.
                    if isinstance(agent, RuleAgent):
                        agent.params = _with_danger(agent.params, 16)
                    return agent
                best = best_level5()
                if best is not None and best[0] == "sb3":
                    from ai.agents.sb3_agent import Sb3Agent

                    return Sb3Agent(best[1], temperature, seed)
                path = best[1] if best is not None else None
            else:
                path = latest_checkpoint("dqn")
            if path is not None:
                return agent_from_checkpoint(path, temperature, seed)
        except ImportError:  # torch not installed: serve rule agents only
            pass
        if level == 5:
            return RuleAgent(0.0, seed, params=_with_danger(LEVEL5_PARAMS, 16))
        return RuleAgent(0.3, seed, params=_with_danger(RuleParams(), 16))
    return RuleAgent(temperature, seed, params=_with_danger(RuleParams(), 16))


__all__ = ["Agent", "LEVEL5_PARAMS", "LEVEL_NAMES", "RandomAgent", "RuleAgent", "create_agent"]
