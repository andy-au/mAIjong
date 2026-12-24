"""Cross-entropy search over the rule agent's parameters, on fresh deals every generation.

The earlier tuners (ai.training.tune, coordinate ascent) compared candidates on the same
deals again and again, so they ended up fitting those deals: their "significant" gains
vanished on deals they had never seen. Here every generation draws new deals that no other
generation uses, all candidates of a generation share them (and their seats), and the
baseline plays each deal once for all of them. The search distribution moves toward the
best few of each generation, which averages the noise out over generations instead of
trusting any single comparison. Confirm the result with ai.training.duplicate --seed on
deals outside the search range.

    uv run python -m ai.training.cem_tune --generations 40 --out runs/cem/v1
"""

from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, fields, replace
from pathlib import Path
from typing import Any

import numpy as np

from ai.agents.rule_agent import RuleAgent, RuleParams
from ai.simulate import make_agent
from engine.game import Phase, acting_players, apply_action, get_legal_actions, new_game
from engine.score import ScoringRules

CEM_SEED = 20_000_000  # generation g plays deals CEM_SEED + g * 100_000 + k

# name, low, high: the search box (the defaults of RuleParams sit inside it)
SPACE: list[tuple[str, float, float]] = [
    ("w_shanten", 4.0, 20.0),
    ("w_live", 0.02, 0.4),
    ("honor_discard", 0.0, 0.3),
    ("ting_bonus", 0.0, 3.0),
    ("value_pon", 0.0, 3.0),
    ("flush", 9.0, 15.0),  # below 10.5 → 0 (off), else the tile count
    ("flush_far", 0.0, 10.0),
    ("flush_near", 0.0, 25.0),
    ("fold_ready", 0.0, 12.0),
    ("fold_one", 2.0, 30.0),
    ("fold_far", 10.0, 80.0),
    ("late_wall", 10.0, 40.0),
    ("fold_late_near", 0.0, 8.0),
    ("fold_late_far", 0.0, 15.0),
    ("threat_melds", 1.5, 4.5),  # above 4 → 0 (off)
    ("threat_turn", 6.0, 20.0),  # above 18 → 0 (off)
    ("threat_scale", 0.1, 1.0),
    ("declare", 0.5, 7.5),  # below 1.5 → "always", else only with that many unseen waits
    ("call_pon_max", -0.5, 6.5),  # above 5.5 → 9 (no limit)
    ("call_chi_max", -0.5, 6.5),
    ("toitoi", 3.5, 8.5),  # above 7.5 → 0 (off)
    ("toitoi_w", 0.0, 15.0),
    ("value_keep", 0.0, 15.0),
]
INTS = {"flush", "late_wall", "threat_melds", "threat_turn", "declare", "call_pon_max",
        "call_chi_max", "toitoi", "dm_normalize"}

#: The defence knobs on their own, including the weights of the learned danger model.
#: Modified in this fork: the model is trained separately, so the search only has to
#: decide how much the agent should believe it.  The model answers with a probability
#: (a Hong Kong deal-in is about 0.2 % of all tile pairs), so the weights that go with
#: it are much larger than the hand-made danger weights.
DEFENSE_SPACE: list[tuple[str, float, float]] = [
    ("fold_ready", 0.0, 12.0),
    ("fold_one", 2.0, 30.0),
    ("fold_far", 10.0, 80.0),
    ("late_wall", 10.0, 40.0),
    ("fold_late_near", 0.0, 8.0),
    ("fold_late_far", 0.0, 15.0),
    ("threat_melds", 1.5, 4.5),
    ("threat_turn", 6.0, 20.0),
    ("threat_scale", 0.1, 1.0),
    ("dm_ready", 0.0, 60.0),
    ("dm_one", 0.0, 120.0),
    ("dm_far", 0.0, 250.0),
    ("dm_scale", 0.1, 5.0),
    # Modified in this fork: the gate is the danger above which the model is believed.
    # Below it the agent keeps its hand-made defence alone.
    ("dm_gate", 0.0, 0.1),
    # ... and with the normalisation the model ranks the tiles instead of scoring
    # them, which is what it is good at.
    ("dm_normalize", 0.0, 1.0),
]
#: Every knob the tuner knows, with its search box.
BOX: dict[str, tuple[float, float]] = {name: (lo, hi) for name, lo, hi in SPACE}
BOX.update({name: (lo, hi) for name, lo, hi in DEFENSE_SPACE})


def to_params(x: np.ndarray, base: RuleParams | None = None,
              space: list[tuple[str, float, float]] | None = None) -> RuleParams:
    """A point of the unit cube → RuleParams. Off-switches are decided on the raw value,
    then integers are rounded.

    Modified in this fork: the knobs that are not searched keep the values of `base`
    (the starting agent), so a search over a few knobs does not throw the rest away.
    """
    space = SPACE if space is None else space
    raw = {name: lo + float(u) * (hi - lo)
           for (name, lo, hi), u in zip(space, np.clip(x, 0.0, 1.0), strict=True)}
    values: dict[str, Any] = asdict(base) if base is not None else {}
    for n, v in raw.items():
        values[n] = int(round(v)) if n in INTS else round(v, 4)
    if "flush" in raw and raw["flush"] < 10.5:
        values["flush"] = 0
    if "threat_melds" in raw and raw["threat_melds"] > 4.25:
        values["threat_melds"] = 0
    if "toitoi" in raw and raw["toitoi"] > 7.5:
        values["toitoi"] = 0
    if "threat_turn" in raw and raw["threat_turn"] > 18.5:
        values["threat_turn"] = 0
    for name in ("call_pon_max", "call_chi_max"):
        if name in raw and raw[name] > 5.5:
            values[name] = 9
    if "declare" in raw:
        values["declare"] = "always" if raw["declare"] < 1.5 else values["declare"]
    return RuleParams(**values)


OFF = {"flush": 10.0, "threat_melds": 4.4, "threat_turn": 19.5, "toitoi": 8.0}
NO_LIMIT = {"call_pon_max": 6.0, "call_chi_max": 6.0}  # where "9 = no limit" sits in the box


def from_params(p: RuleParams, space: list[tuple[str, float, float]] | None = None) -> np.ndarray:
    """RuleParams → unit cube (used to start the search at a known agent)."""
    space = SPACE if space is None else space
    d = asdict(p)
    out = []
    for name, lo, hi in space:
        v = d[name]
        if name in OFF and v == 0:
            v = OFF[name]
        elif name in NO_LIMIT and v == 9:
            v = NO_LIMIT[name]
        elif name == "declare":
            v = 1.0 if v in ("always", "never") else float(v)
        out.append((float(v) - lo) / (hi - lo))
    return np.clip(np.array(out), 0.0, 1.0)


def _agent_for_variant(spec: str, seed: int, hand_size: int) -> Any:
    if hand_size == 13 and spec.startswith("lv") and spec[2:].isdigit():
        from ai.agents import create_agent

        return create_agent(int(spec[2:]), seed, hand_size=13)
    return make_agent(spec, seed)


def _play(agent: Any, opponent: list[str], seed: int, seat: int,
          hand_size: int = 16) -> tuple[int, int]:
    """The seat's points and whether it dealt in."""
    agents = [agent if p == seat else _agent_for_variant(
        opponent[(seed + p) % len(opponent)], seed * 4 + p, hand_size)
              for p in range(4)]
    s = new_game(seed=seed, rules=ScoringRules(hand_size=hand_size))
    while s.phase is not Phase.ENDED:
        p = acting_players(s)[0]
        s, _ = apply_action(s, p, agents[p].act(s, p, get_legal_actions(s, p)))
    assert s.result is not None
    r = s.result
    deal_in = int(r["kind"] == "HU" and r.get("loser") == seat and not r.get("self_draw"))
    return int(r["payments"][seat]), deal_in


def _chunk(args: tuple[list[dict[str, Any]], str, list[str], list[int], int]
           ) -> tuple[np.ndarray, np.ndarray]:
    """Scores and deal-ins (n_candidates + 1, n_seeds): the baseline in the last row."""
    cands, base, opponent, seeds, hand_size = args
    agents = [RuleAgent(0.0, 1, params=RuleParams(**c)) for c in cands] + [
        _agent_for_variant(base, 1, hand_size)]
    out = np.zeros((len(agents), len(seeds)))
    di = np.zeros((len(agents), len(seeds)))
    for j, s in enumerate(seeds):
        for i, a in enumerate(agents):
            out[i, j], di[i, j] = _play(a, opponent, s, s % 4, hand_size)
    return out, di


def evaluate_with_deal_ins(cands: list[RuleParams], base: str, opponent: list[str],
                           seeds: list[int], workers: int, hand_size: int = 16,
                           deal_in_weight: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Per candidate: the paired score difference and the paired deal-in difference.

    Modified in this fork: the defence search has to see both.  The fitness stays the
    score difference (a deal-in costs real points, so it is already in there), but the
    deal-in rate is returned as well so the search can report the trade-off instead of
    hiding it.  `deal_in_weight` optionally charges points for every percent of extra
    deal-in rate, for the search that deliberately trades points for safety.
    """
    raw = [asdict(c) for c in cands]
    n = max(1, min(workers * 3, len(seeds)))
    jobs = [(raw, base, opponent, seeds[i::n], hand_size) for i in range(n)]
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_chunk, jobs))
    scores = np.concatenate([p[0] for p in parts], axis=1)
    deal_ins = np.concatenate([p[1] for p in parts], axis=1)
    diff: np.ndarray = (scores[:-1] - scores[-1]).mean(axis=1)
    di_diff: np.ndarray = (deal_ins[:-1] - deal_ins[-1]).mean(axis=1)
    if deal_in_weight:
        diff = diff + deal_in_weight * 100.0 * di_diff
    return diff, di_diff


def evaluate(cands: list[RuleParams], base: str, opponent: list[str], seeds: list[int],
             workers: int, hand_size: int = 16) -> np.ndarray:
    """Per candidate, the mean paired score difference against the baseline."""
    diff, _ = evaluate_with_deal_ins(cands, base, opponent, seeds, workers, hand_size)
    return diff


def search(out: Path, generations: int, pop: int, elite: int, deals: int, base: str,
           opponent: list[str], workers: int, start: RuleParams, sigma: float = 0.15,
           first_gen: int = 0, hand_size: int = 16,
           space: list[tuple[str, float, float]] | None = None,
           danger_model: str = "", deal_in_weight: float = 0.0) -> None:
    space = SPACE if space is None else space
    if danger_model:
        # Modified in this fork: every candidate carries the learned danger model, so the
        # search tunes the weights *of* the model instead of dropping it.
        start = replace(start, danger_model=danger_model)
    out.mkdir(parents=True, exist_ok=True)
    variant = {"hand_size": hand_size,
               "scoring": "hk_faan" if hand_size == 13 else "taiwan_tai",
               "knobs": [name for name, _, _ in space],
               "danger_model": danger_model,
               "deal_in_weight": deal_in_weight}
    (out / "variant.json").write_text(json.dumps(variant))
    rng = np.random.default_rng(7)
    mean = from_params(start, space)
    std = np.full(len(space), sigma)
    log = out / "generations.jsonl"
    for g in range(generations):
        t0 = time.time()
        xs = [mean] + [np.clip(mean + std * rng.standard_normal(len(space)), 0, 1)
                       for _ in range(pop - 1)]  # keep the current mean in the race
        cands = [to_params(x, start, space) for x in xs]
        seeds = [CEM_SEED + (first_gen + g) * 100_000 + k for k in range(deals)]
        fit, di = evaluate_with_deal_ins(cands, base, opponent, seeds, workers,
                                        hand_size, deal_in_weight)
        order = np.argsort(-fit)
        top = np.array([xs[i] for i in order[:elite]])
        mean = 0.7 * top.mean(axis=0) + 0.3 * mean  # smoothed: one noisy generation can't jump far
        std = np.maximum(0.7 * top.std(axis=0) + 0.3 * std, 0.03)
        rec = {"gen": g, "seconds": round(time.time() - t0), "mean_fit": float(fit[0]),
               "best_fit": float(fit[order[0]]), "fits": [round(float(f), 2) for f in fit],
               "deal_in_diff": [round(float(v), 4) for v in di],
               "mean": asdict(to_params(mean, start, space)),
               "std": [round(float(v), 3) for v in std]}
        with log.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        (out / "best.json").write_text(
            json.dumps(asdict(to_params(mean, start, space)), indent=1))
        print(f"gen {g}: current mean {fit[0]:+.1f}, best {fit[order[0]]:+.1f} points/hand vs "
              f"{base} ({rec['seconds']}s), deal-in of the best {di[order[0]] * 100:+.1f} pp, "
              f"spread {std.mean():.3f}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--generations", type=int, default=40)
    ap.add_argument("--pop", type=int, default=12)
    ap.add_argument("--elite", type=int, default=4)
    ap.add_argument("--deals", type=int, default=3000)
    ap.add_argument("--baseline", default="rule")
    ap.add_argument("--opponent", default="rule|rulex:declare=never|rulex:calls=near|lv4")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--start", default="",
                    help="params JSON to start from (default: the plain rule agent)")
    ap.add_argument("--sigma", type=float, default=0.15, help="initial spread in the unit cube")
    ap.add_argument("--first-gen", type=int, default=0,
                    help="offset for the deal range, so a follow-up search never reuses deals")
    ap.add_argument("--hand-size", type=int, choices=(13, 16), default=16,
                    help="13 = Hong Kong faan, 16 = Taiwanese tai (default)")
    ap.add_argument("--knobs", default="",
                    help="search only these knobs (comma separated); the rest stay at "
                         "--start. Known: " + ", ".join(sorted(BOX)))
    ap.add_argument("--danger-model", default="",
                    help="path to a learned danger model every candidate carries")
    ap.add_argument("--deal-in-weight", type=float, default=0.0,
                    help="points charged per percent of extra deal-in rate in the fitness "
                         "(0 = the fitness is the score alone)")
    args = ap.parse_args()
    known = {f.name for f in fields(RuleParams)}
    assert all(name in known for name, _, _ in SPACE)
    space = SPACE
    if args.knobs:
        names = [n.strip() for n in args.knobs.split(",") if n.strip()]
        unknown = [n for n in names if n not in BOX]
        if unknown:
            ap.error(f"unknown knobs: {', '.join(unknown)}")
        space = [(n, *BOX[n]) for n in names]
    start = RuleParams()
    if args.start:
        data = json.loads(Path(args.start).read_text())
        start = RuleParams(**data.get("params", data))
    search(args.out, args.generations, args.pop, args.elite, args.deals, args.baseline,
           args.opponent.split("|"), args.workers, start, args.sigma, args.first_gen,
           args.hand_size, space, args.danger_model, args.deal_in_weight)


if __name__ == "__main__":
    main()
