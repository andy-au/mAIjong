"""Learned deal-in danger: P(this discard lets an opponent win) from public information.

Self-play knows every hidden hand, so at each discard decision we can label the 34 tiles
exactly while the model only sees what the seat sees: each opponent's discards (and the
latest ones), melds, whether they declared ready and what they let pass since, how many
copies of each tile are visible, and the wall left.  Training on a pool that includes
opponents who never declare teaches it to read silent ready hands, which is what people do.

Modified in this fork: the label is not "is this tile a wait" but **"would this discard
actually deal in"**, which is a different question in two ways that matter:

* Hong Kong thirteen-tile tables need three faan to win (`engine.game._meets_min_tai`), so
  an opponent whose wait only completes one or two faan can never take my discard.  Reading
  those tiles as dangerous would make the agent fold at ghosts.
* The label is the engine's own answer (`engine.game.would_deal_in`, the gate the HU
  action uses), so it also respects the 過水 lock and the 上門 pattern — and it keeps the
  case a tile we hold can deal in even when the other copies are already on the table.

The model predicts one probability per opponent per tile (3 x 34); the rule agent combines
them into the danger of a tile.

    uv run python -m ai.danger_model generate --hand-size 16 --hands 8000 \
        --out data/danger/v1.npz
    uv run python -m ai.danger_model train --data data/danger/v1.npz \
        --out checkpoints/danger_v1.pt
"""

from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from ai.danger import safe_against
from engine import tiles
from engine.game import (
    GameState,
    Phase,
    acting_players,
    apply_action,
    get_legal_actions,
    new_game,
    would_deal_in,
)
from engine.hand import MeldType, meld_counts
from engine.hu import thirteen_orphans_waits, winning_tiles
from engine.profile import get_profile
from engine.score import ScoringRules
from engine.shanten import shanten
from engine.ting import waiting_tiles

N_TILES = 34
N_OPP = 3
PER_OPP = 34 * 4 + 3
#: The layout the upstream model used; kept unchanged so old feature readers stay valid.
N_BASE_FEATURES = 3 * PER_OPP + 34 + 1
#: Per opponent: how many flowers they hold (Hong Kong faan) and how many tiles are left
#: in their concealed part (public, because the melds are public).
EXTRA_PER_OPP = 2
#: Our own shanten, our own flower count and our own hand (34 tile counts).
EXTRA_GLOBAL = 2
OWN_HAND = 34
N_FEATURES = N_BASE_FEATURES + N_OPP * EXTRA_PER_OPP + EXTRA_GLOBAL + OWN_HAND
N_OUTPUTS = N_OPP * N_TILES
POOL = ("rule", "rulex:declare=never", "rulex:calls=near", "rulex:flush=13")


def _pool(hand_size: int) -> tuple[str, ...]:
    """The opponents the model learns from (never declaring, so it reads silent hands)."""
    if hand_size == 13:
        root = Path(__file__).resolve().parents[1]
        ck = root / "checkpoints" / "rule_cem_hk_v1.json"
        tuned = f"tuned:{ck}" if ck.exists() else "rule"
        return (tuned, "rulex:declare=never", "rulex:calls=near", "rulex:flush=13")
    return POOL


def features(state: GameState, seat: int) -> np.ndarray:
    """Public view of `seat` (raw counts, uint8-friendly; scaled in the model)."""
    x = np.zeros(N_FEATURES, dtype=np.float32)
    seen = tiles.to_counts(state.hands[seat])
    for p in range(4):
        for t in state.discards[p]:
            if t < N_TILES:
                seen[t] += 1
        for m in state.melds[p]:
            hidden = m.type is MeldType.AN_KONG and p != seat
            for t in m.tiles:
                if not hidden and t is not None and t < N_TILES:
                    seen[t] += 1
    for k in range(3):
        p = (seat + 1 + k) % 4
        base = k * PER_OPP
        river = [t for t in state.discards[p] if t < N_TILES]
        for t in river:
            x[base + t] += 1
        for t in river[-6:]:
            x[base + 34 + t] += 1
        for t in safe_against(state, p):
            if t < N_TILES:
                x[base + 68 + t] = 1
        for m in state.melds[p]:
            if m.type is MeldType.AN_KONG:
                continue
            for t in m.tiles:
                if t is not None and t < N_TILES:
                    x[base + 102 + t] += 1
        x[base + 136] = len(state.melds[p])
        x[base + 137] = len(river)
        x[base + 138] = float(state.declared_ting[p])
    x[3 * PER_OPP: 3 * PER_OPP + 34] = seen
    x[N_BASE_FEATURES - 1] = state.drawable()
    # --- appended in this fork ---------------------------------------------
    for k in range(3):
        p = (seat + 1 + k) % 4
        base = N_BASE_FEATURES + k * EXTRA_PER_OPP
        x[base] = len(state.flowers[p])
        x[base + 1] = len(state.hands[p])
    base = N_BASE_FEATURES + N_OPP * EXTRA_PER_OPP
    counts = tiles.to_counts(state.hands[seat])
    x[base] = shanten(counts, len(state.melds[seat]), meld_counts(state.melds[seat]),
                      state.rules.meld_target)
    x[base + 1] = len(state.flowers[seat])
    # our own hand: the label only exists for the tiles we hold, so the model has to
    # know which tiles those are
    x[base + 2: base + 2 + N_TILES] = counts
    return x


def labels(state: GameState, seat: int) -> np.ndarray:
    """1 for every tile that is a wait of at least one opponent right now (oracle).

    Kept for comparison: it is the question the upstream model asked, and it answers
    "could this tile ever be a wait", not "would it deal in".
    """
    y = np.zeros(N_TILES, dtype=np.uint8)
    for p in range(4):
        if p == seat:
            continue
        hand = state.hands[p]
        if len(hand) % 3 != 1:
            continue
        # Modified in this fork: meld-aware waiting tiles, with the rule set's own
        # meld target (four melds in Hong Kong, five in Taiwan).
        for w in waiting_tiles(
            tiles.to_counts(hand), len(state.melds[p]), meld_counts(state.melds[p]),
            state.rules.meld_target,
        ):
            y[w] = 1
    return y


def min_tai_of(rules: ScoringRules) -> int:
    """The minimum a hand needs to be allowed to win under these rules."""
    if rules.hand_size == 13:
        return rules.hk_min_faan
    return int(get_profile(rules.profile).rule("min_tai", 0) or 0)


def deal_in_tiles(state: GameState, seat: int, opponent: int) -> set[int]:
    """Tiles `seat` could discard right now that would really deal in to `opponent`.

    Modified in this fork: the answer comes from the engine itself
    (`engine.game.would_deal_in`, the same gate the HU action uses), so the label is
    the ground truth and not a second guess at it.  Only the tiles we hold can be
    discarded, and a tile we hold can still deal in even when the other copies are
    already on the table — that is exactly the case the old "no copies left" rule
    threw away.
    """
    hand = state.hands[opponent]
    melds = state.melds[opponent]
    counts = tiles.to_counts(hand)
    # the cheap prefilter: the tiles that would complete the opponent's hand
    waits = set(winning_tiles(counts, len(melds), None, state.rules.meld_target))
    if state.rules.hand_size == 13 and not melds:
        waits |= set(thirteen_orphans_waits(list(counts)))
    if not waits:
        return set()
    ours = set(state.hands[seat])
    return {w for w in waits
            if w in ours and would_deal_in(state, opponent, seat, w)}


def deal_in_labels(state: GameState, seat: int) -> np.ndarray:
    """(3, 34): the tiles that would deal in, per opponent, in seat order after `seat`."""
    y = np.zeros((N_OPP, N_TILES), dtype=np.uint8)
    for k in range(N_OPP):
        p = (seat + 1 + k) % 4
        for t in deal_in_tiles(state, seat, p):
            y[k, t] = 1
    return y


def _gen_chunk(args: tuple[list[int], int]) -> tuple[np.ndarray, np.ndarray]:
    from ai.simulate import make_agent

    seeds, hand_size = args
    pool = _pool(hand_size)
    rules = ScoringRules(hand_size=hand_size)
    xs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    for seed in seeds:
        agents = [make_agent(pool[(seed + p) % len(pool)], seed * 4 + p) for p in range(4)]
        s = new_game(seed=seed, rules=rules)
        while s.phase is not Phase.ENDED:
            p = acting_players(s)[0]
            if s.phase is Phase.DISCARD and s.turn == p:
                xs.append(features(s, p).astype(np.uint8))
                ys.append(deal_in_labels(s, p))
            s, _ = apply_action(s, p, agents[p].act(s, p, get_legal_actions(s, p)))
    return np.stack(xs), np.stack(ys)


def generate(hands: int, out: Path, workers: int, seed: int = 200_000,
             hand_size: int = 16) -> None:
    seeds = list(range(seed, seed + hands))
    jobs = [(seeds[i::workers], hand_size) for i in range(workers)]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        parts = list(pool.map(_gen_chunk, jobs))
    x = np.concatenate([p[0] for p in parts])
    y = np.concatenate([p[1] for p in parts])
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, x=x, y=y)
    print(f"{len(x)} samples from {hands} hands in {time.time() - t0:.0f}s; "
          f"{y.mean():.4f} of the tiles are deal-ins → {out}")


# ------------------------------------------------------------------ model
def _scale() -> np.ndarray:
    s = np.ones(N_FEATURES, dtype=np.float32)
    for k in range(3):
        base = k * PER_OPP
        s[base:base + 34] = 0.25
        s[base + 102:base + 136] = 0.25
        s[base + 136] = 0.2
        s[base + 137] = 1 / 30
    s[3 * PER_OPP:3 * PER_OPP + 34] = 0.25
    s[N_BASE_FEATURES - 1] = 1 / 100
    for k in range(N_OPP):
        base = N_BASE_FEATURES + k * EXTRA_PER_OPP
        s[base] = 1 / 8      # flowers
        s[base + 1] = 1 / 14  # tiles left in the concealed part
    base = N_BASE_FEATURES + N_OPP * EXTRA_PER_OPP
    s[base] = 1 / 6        # our own shanten
    s[base + 1] = 1 / 8    # our own flowers
    s[base + 2: base + 2 + N_TILES] = 0.25  # our own hand
    return s


def build_model(hidden: int = 256, dropout: float = 0.0) -> Any:
    import torch

    layers: list[Any] = []
    layers.append(torch.nn.Linear(N_FEATURES, hidden))
    layers.append(torch.nn.ReLU())
    if dropout:
        layers.append(torch.nn.Dropout(dropout))
    layers.append(torch.nn.Linear(hidden, hidden))
    layers.append(torch.nn.ReLU())
    if dropout:
        layers.append(torch.nn.Dropout(dropout))
    layers.append(torch.nn.Linear(hidden, N_OUTPUTS))
    return torch.nn.Sequential(*layers)


def _architecture(ck: dict[str, Any]) -> tuple[int, float]:
    """The shape a checkpoint was trained with.

    Modified in this fork: the dropout layers are part of the module tree, so a model
    trained with dropout has its layers at other positions and a state dict of another
    shape does not load.  The checkpoint therefore carries its own architecture.
    """
    return int(ck.get("hidden", 256)), float(ck.get("dropout", 0.0))


def _fit_calibration(logits: Any, y: Any, steps: int = 600, lr: float = 0.05
                     ) -> tuple[float, float]:
    """Platt scaling: p = sigmoid(a · logit + b), fitted on the validation set.

    Modified in this fork: training with a class weight makes the model rank the
    positives well but over-predict them (a Hong Kong hand has a deal-in in about
    0.2 % of the tile pairs, the raw model says 4 %).  The rule agent multiplies these
    probabilities by a tuned weight, so they have to mean what they say: a slope and an
    offset turn the logit back into a probability.
    """
    import torch

    x = logits.reshape(-1).double()
    t = y.reshape(-1).double()
    a = torch.zeros((), dtype=torch.float64, requires_grad=True)
    b = torch.zeros((), dtype=torch.float64, requires_grad=True)
    opt = torch.optim.Adam([a, b], lr=lr)
    for _ in range(steps):
        loss = torch.nn.functional.binary_cross_entropy_with_logits(a * x + b, t)
        opt.zero_grad()
        loss.backward()
        opt.step()
    return float(a), float(b)


def train(data: Path, out: Path, epochs: int = 8, batch: int = 1024, lr: float = 1e-3,
          device: str = "auto", seed: int = 0, pos_weight_cap: float = 50.0,
          val_data: Path | None = None, dropout: float = 0.1,
          weight_decay: float = 1e-4, hidden: int = 256) -> dict[str, float]:
    """Train the danger model.

    Modified in this fork: the validation set is a **separate file from unseen deals**
    (`val_data`).  A random split of the training data measures how well the model
    generalises to *new states of deals it has seen*, which is not the question that
    matters: the agent plays new deals, and a model that memorises the training walls
    looks perfect on such a split and mediocre in the game.
    """
    import torch

    from ai.training.device import pick_device

    torch.manual_seed(seed)
    dev = pick_device(device)
    d = np.load(data)
    # Modified in this fork: the features stay in uint8 in RAM and are scaled per
    # batch on the device.  A float32 copy of a big data set (millions of states)
    # does not fit in memory, the uint8 one does.
    scale = torch.from_numpy(_scale())
    x = torch.from_numpy(d["x"])
    y = torch.from_numpy(d["y"].astype(np.float32).reshape(len(d["y"]), -1))
    n = len(x)
    if val_data is not None:
        v = np.load(val_data)
        vx = torch.from_numpy(v["x"])
        vy = torch.from_numpy(v["y"].astype(np.float32).reshape(len(v["y"]), -1))
        tr = torch.arange(n)
    else:
        idx = torch.randperm(n)
        n_val = max(1, n // 20)
        vx, vy = x[idx[:n_val]], y[idx[:n_val]]
        tr = idx[n_val:]
    dev_scale = scale.to(dev)
    rate = float(y[tr].mean())
    # A deal-in is rare; without a class weight the model just predicts "no".
    weight = min(pos_weight_cap, (1.0 - rate) / max(rate, 1e-6))
    model = build_model(hidden, dropout).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=weight_decay)
    lossf = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(weight, device=dev))
    base_rate = rate
    best = {"val_loss": float("inf")}
    for epoch in range(1, epochs + 1):
        model.train()
        perm = tr[torch.randperm(len(tr))]
        for i in range(0, len(perm), batch):
            b = perm[i:i + batch]
            xb = x[b].to(dev).float() * dev_scale
            loss = lossf(model(xb), y[b].to(dev))
            opt.zero_grad()
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            logits = torch.cat([model(vx[i:i + 8192].to(dev).float() * dev_scale).cpu()
                                for i in range(0, len(vx), 8192)])
            vl = float(lossf(logits, vy))
            # how much better than always predicting the base rate
            p0 = torch.full_like(vy, base_rate)
            base_loss = float(torch.nn.functional.binary_cross_entropy(p0, vy))
        print(f"epoch {epoch}: val loss {vl:.4f} (always-predict-the-base-rate loss "
              f"{base_loss:.4f}, base rate {base_rate:.5f}, pos_weight {weight:.1f})",
              flush=True)
        if vl < best["val_loss"]:
            calib_a, calib_b = _fit_calibration(logits, vy)
            best = {"val_loss": vl, "base_loss": base_loss, "epoch": epoch,
                    "pos_weight": weight, "base_rate": base_rate,
                    "calib_a": calib_a, "calib_b": calib_b}
            out.parent.mkdir(parents=True, exist_ok=True)
            state = {k: v.detach().cpu() for k, v in model.state_dict().items()}
            torch.save({"state_dict": state, "n_features": N_FEATURES,
                        "n_outputs": N_OUTPUTS, "hidden": hidden,
                        "dropout": dropout, **best}, out)
    return best


@lru_cache(maxsize=4)
def _load(path: str) -> Any:
    import torch

    torch.set_num_threads(1)  # many evaluation workers run side by side
    ck = torch.load(path, map_location="cpu", weights_only=False)
    hidden, dropout = _architecture(ck)
    model = build_model(hidden, dropout)
    model.load_state_dict(ck["state_dict"])
    model.eval()
    # the calibration of the logit (Platt scaling); older checkpoints have none
    calib = (float(ck.get("calib_a", 1.0)), float(ck.get("calib_b", 0.0)))
    return model, calib


_SCALE = _scale()


def predict(path: str, state: GameState, seat: int) -> np.ndarray:
    """P(each tile deals in to each opponent), (3, 34), from `seat`'s view."""
    import torch

    model, (calib_a, calib_b) = _load(path)
    with torch.no_grad():
        logits = model(torch.from_numpy(features(state, seat) * _SCALE)[None])[0]
    logits = logits.reshape(N_OPP, N_TILES)
    return torch.sigmoid(calib_a * logits + calib_b).numpy()


def danger_of(path: str, state: GameState, seat: int) -> np.ndarray:
    """P(this discard deals in to somebody), 34 values in 0..1."""
    p = predict(path, state, seat)
    return 1.0 - np.prod(1.0 - p, axis=0)


def evaluate(data: Path, ckpt: Path, device: str = "auto") -> dict[str, float]:
    """Offline check of a checkpoint: ranking quality (AUC) and calibration.

    Modified in this fork: the rule agent uses the model's output as a probability, so
    two things have to hold — the model must rank the real deal-ins above the safe
    tiles (AUC), and its numbers must mean what they say (the mean prediction close
    to the base rate).  A model that ranks well but over-predicts by a factor of
    twenty would make the agent fold at ghosts.
    """
    import torch

    from ai.training.device import pick_device

    dev = pick_device(device)
    d = np.load(data)
    x = torch.from_numpy(d["x"].astype(np.float32) * _scale())
    y = d["y"].reshape(len(d["y"]), -1).astype(np.float32)
    model, (calib_a, calib_b) = _load(str(ckpt))
    model.to(dev)
    with torch.no_grad():
        logits = torch.cat([model(x[i:i + 8192].to(dev)).cpu()
                            for i in range(0, len(x), 8192)])
        p = torch.sigmoid(calib_a * logits + calib_b).numpy()
    t = y.reshape(-1)
    prob = p.reshape(-1)
    order = np.argsort(-prob)
    ranked = t[order]
    n_pos = int(t.sum())
    n_neg = len(t) - n_pos
    # AUC via the rank sum; the ranks run *upwards* with the probability (the
    # positives have to end up with the large ranks)
    ranks = np.empty(len(prob))
    ranks[np.argsort(prob)] = np.arange(1, len(prob) + 1)
    # average the ranks of equal probabilities
    uniq, inv, counts = np.unique(prob, return_inverse=True, return_counts=True)
    sums = np.zeros(len(uniq))
    np.add.at(sums, inv, ranks)
    ranks = (sums / counts)[inv]
    auc = float((ranks[t == 1].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)) \
        if n_pos and n_neg else float("nan")
    res = {"auc": auc,
           "base_rate": float(t.mean()),
           "mean_prediction": float(prob.mean()),
           "positives": n_pos,
           "samples": len(t),
           "calib_a": calib_a, "calib_b": calib_b}
    for k in (100, 1000, 10000):
        top = ranked[:k]
        res[f"precision@{k}"] = float(top.sum() / max(1, len(top)))
        res[f"mean_prediction@{k}"] = float(prob[order[:k]].mean())
    res["mean_prediction_on_positives"] = float(prob[t == 1].mean()) if n_pos else float("nan")
    res["recall_at_base_rate"] = float(ranked[:max(1, n_pos)].sum() / max(1, n_pos))
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--hands", type=int, default=8000)
    g.add_argument("--hand-size", type=int, choices=(13, 16), default=16)
    g.add_argument("--out", type=Path, default=Path("data/danger/v1.npz"))
    g.add_argument("--seed", type=int, default=200_000,
                    help="the first deal; use a range of your own for the validation "
                         "file, so it never shares a wall with the training data")
    g.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    t = sub.add_parser("train")
    t.add_argument("--data", type=Path, default=Path("data/danger/v1.npz"))
    t.add_argument("--val-data", type=Path, default=None,
                   help="a separate file from unseen deals; the model is selected and "
                        "calibrated on it (a random split of --data would only measure "
                        "new states of seen deals)")
    t.add_argument("--out", type=Path, default=Path("checkpoints/danger_v1.pt"))
    t.add_argument("--epochs", type=int, default=8)
    t.add_argument("--dropout", type=float, default=0.1)
    t.add_argument("--weight-decay", type=float, default=1e-4)
    t.add_argument("--device", default="auto")
    e = sub.add_parser("eval")
    e.add_argument("--data", type=Path, default=Path("data/danger/v1.npz"))
    e.add_argument("--ckpt", type=Path, default=Path("checkpoints/danger_v1.pt"))
    e.add_argument("--device", default="auto")
    args = ap.parse_args()
    if args.cmd == "generate":
        generate(args.hands, args.out, args.workers, seed=args.seed,
                 hand_size=args.hand_size)
    elif args.cmd == "train":
        print(train(args.data, args.out, args.epochs, device=args.device,
                    val_data=args.val_data, dropout=args.dropout,
                    weight_decay=args.weight_decay))
    else:
        for k, v in evaluate(args.data, args.ckpt, args.device).items():
            print(f"{k}: {v:.6g}")


if __name__ == "__main__":
    main()
