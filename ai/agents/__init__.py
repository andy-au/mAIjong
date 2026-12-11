"""Agents and the difficulty-level factory (SPEC 04.4)."""

from __future__ import annotations

from ai.agents.base import Agent
from ai.agents.random_agent import RandomAgent
from ai.agents.rule_agent import RuleAgent, RuleParams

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


def create_agent(level: int, seed: int | None = None, *, hand_size: int = 16) -> Agent:
    """Lv1 random; Lv2-3 rule-based; Lv4 DQN and Lv5 PPO when a checkpoint exists
    (checkpoints/dqn_latest.pt, checkpoints/ppo_latest.pt), otherwise a low-temperature
    rule agent."""
    if level <= 1:
        return RandomAgent(seed, take_wins=hand_size == 13)
    temperature = LEVEL_TEMPERATURE.get(level, 1.5)
    if hand_size == 13:
        # Existing neural checkpoints were trained on five-meld hands.  Use the
        # four-meld rule agent until dedicated Hong Kong checkpoints exist.
        return RuleAgent(0.0 if level == 5 else temperature, seed)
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

                    return make_agent(spec, seed if seed is not None else 0)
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
            return RuleAgent(0.0, seed, params=LEVEL5_PARAMS)
        return RuleAgent(0.3, seed)
    return RuleAgent(temperature, seed)


__all__ = ["Agent", "LEVEL5_PARAMS", "LEVEL_NAMES", "RandomAgent", "RuleAgent", "create_agent"]
