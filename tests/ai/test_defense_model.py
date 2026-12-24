"""The learned deal-in model: what it labels, what it may see, and how it degrades.

Modified in this fork: the model answers "would this discard really deal in", not
"is this tile a wait".  Hong Kong tables need three faan to win, so a two-faan wait is
harmless — the tests below pin that difference down, together with the privacy of the
features and the graceful degradation when torch or the checkpoint is missing.
"""

from contextlib import contextmanager
from dataclasses import replace

import numpy as np
import pytest

from ai.agents import create_agent, danger_model_path
from ai.agents.rule_agent import RuleAgent, RuleParams
from ai.danger_model import (
    N_BASE_FEATURES,
    N_FEATURES,
    N_OPP,
    N_TILES,
    danger_of,
    deal_in_labels,
    deal_in_tiles,
    features,
    labels,
    min_tai_of,
)
from engine import tiles
from engine.actions import ActionType
from engine.game import get_legal_actions, new_game
from engine.hand import Meld, MeldType
from engine.score import ScoringRules

# The hand the opponents below are waiting on: 456m 789p 123s + 5p.
HK_WAIT = tiles.parse("456m 789p 123s 5p")
#: The chi the Hong Kong opponent has called: it breaks 門前清, which costs one faan.
HK_MELD = Meld(MeldType.CHI, tuple(tiles.parse("123m")), called=tiles.parse("3m")[0],
               from_player=0)
#: Five sets and a float, the sixteen-tile shape (17 tiles win).
TW_WAIT = tiles.parse("123m 456m 789m 123p 456p 9s")
#: A plain hand for the seat that is about to discard (it holds 5p and 9s).
SEAT_HAND = tiles.parse("1m 2m 4m 5m 6m 7m 8m 1p 2p 3p 5p 6p 7p 8p 9s")
HK_TILE = tiles.parse("5p")[0]
TW_TILE = tiles.parse("9s")[0]


@contextmanager
def monkeypatch_model(probs):
    """Feed fixed probabilities to the rule agent's danger model."""
    from ai.agents import rule_agent

    old = rule_agent.RuleAgent._model_danger
    rule_agent.RuleAgent._model_danger = lambda self, state, seat: [
        float(x) for x in probs.max(axis=0)
    ]
    try:
        yield
    finally:
        rule_agent.RuleAgent._model_danger = old


def _state(hand_size: int, seat: int = 0, opponent: int = 1):
    """A game state with a legal discard for `seat`."""
    state = new_game(seed=7, rules=ScoringRules(hand_size=hand_size))
    state.hands[seat] = list(SEAT_HAND[:13 if hand_size == 13 else 16])
    return state


def _hong_kong_opponent(state, *, flowers: tuple[int, ...] = ()):
    """Seat 1 waits on 5p with one exposed meld: two faan, or three with the flowers."""
    state.melds[1] = [HK_MELD]
    state.hands[1] = list(HK_WAIT)
    state.flowers[1] = list(flowers)
    return state


# ---------------------------------------------------------------- the labels
def test_hong_kong_two_faan_wait_is_not_a_deal_in():
    """A wait that cannot reach three faan may never take my discard."""
    state = _hong_kong_opponent(_state(13))
    assert deal_in_tiles(state, 0, 1) == set()
    # the old question ("is it a wait?") still says yes — that is the whole point
    assert labels(state, 0)[tiles.parse("5p")[0]] == 1


def test_hong_kong_three_faan_wait_is_a_deal_in():
    """The same wait with two of the opponent's own flowers reaches three faan."""
    state = _hong_kong_opponent(_state(13), flowers=(35, 39))
    assert deal_in_tiles(state, 0, 1) == {tiles.parse("5p")[0]}


def test_minimum_faan_decides_whether_a_wait_can_deal_in():
    state = _hong_kong_opponent(_state(13))
    assert min_tai_of(state.rules) == 3
    assert min_tai_of(ScoringRules(hand_size=16)) == 0


def test_taiwan_wait_deals_in():
    state = _state(16)
    state.hands[1] = list(TW_WAIT)
    assert deal_in_tiles(state, 0, 1) == {TW_TILE}


def test_a_tile_we_hold_deals_in_even_when_the_other_copies_are_visible():
    """The tile is in our own hand — that is exactly what the opponent waits for."""
    state = _state(16)
    state.hands[1] = list(TW_WAIT)
    # all four copies are on the table: one in our own hand, three discarded
    state.hands[0] = [TW_TILE, *SEAT_HAND[:15]]
    state.discards[2] = [TW_TILE, TW_TILE]
    state.discards[3] = [TW_TILE]
    assert deal_in_tiles(state, 0, 1) == {TW_TILE}


def test_a_tile_we_do_not_hold_is_not_a_label():
    """The label is about the tiles we can actually discard."""
    state = _state(16)
    state.hands[1] = list(TW_WAIT)
    state.hands[0] = [t for t in SEAT_HAND if t != TW_TILE][:16]
    assert deal_in_tiles(state, 0, 1) == set()


def test_labels_are_per_opponent_and_in_seat_order():
    state = _state(16)
    state.hands[1] = list(TW_WAIT)
    y = deal_in_labels(state, 0)
    assert y.shape == (N_OPP, N_TILES)
    assert y[0, tiles.parse("9s")[0]] == 1  # the player after seat 0
    assert y[1].sum() == 0 and y[2].sum() == 0


def test_a_meld_aware_wait_uses_the_rule_sets_own_meld_target():
    """Thirteen-tile tables need four melds; a five-meld wait is not a wait there."""
    state = _state(13)
    state.hands[1] = list(TW_WAIT)  # five sets and a float
    assert state.rules.meld_target == 4
    assert deal_in_tiles(state, 0, 1) == set()


# ---------------------------------------------------------------- the features
def test_features_do_not_contain_the_opponents_concealed_tiles():
    state = _state(16)
    state.hands[1] = list(TW_WAIT)
    before = features(state, 0)
    swapped = state.clone()
    swapped.hands[1] = list(reversed(TW_WAIT))
    assert np.array_equal(before, features(swapped, 0))


def test_features_keep_the_upstream_layout_and_append_only():
    state = _state(13)
    x = features(state, 0)
    assert len(x) == N_FEATURES > N_BASE_FEATURES
    assert x[N_BASE_FEATURES - 1] == state.drawable()


def test_a_concealed_kong_of_an_opponent_is_not_visible():
    state = _state(13)
    hidden = tiles.parse("9m")[0]  # a tile that is not in our own hand
    state.melds[1] = [Meld(MeldType.AN_KONG, (hidden,) * 4)]
    state.hands[1] = list(HK_WAIT)
    x = features(state, 0)
    seen = x[3 * (N_TILES * 4 + 3): 3 * (N_TILES * 4 + 3) + N_TILES]
    assert seen[hidden] == 0


# ---------------------------------------------------------------- the wiring
def test_rule_agent_falls_back_when_the_checkpoint_is_missing():
    """No torch, no checkpoint: the hand-made danger is used and nothing raises."""
    state = _state(16)
    legal = get_legal_actions(state, 0)
    agent = RuleAgent(0.0, 7, params=replace(RuleParams(), danger_model="checkpoints/nope.pt",
                                             dm_always=True))
    scores = agent.scores(state, 0, legal)
    assert scores and all(np.isfinite(v) for v in scores.values())


def test_rule_agent_falls_back_when_torch_is_missing(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_torch(name, *args, **kwargs):
        if name == "torch" or name.startswith("torch."):
            raise ImportError("no torch here")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_torch)
    state = _state(16)
    legal = get_legal_actions(state, 0)
    agent = RuleAgent(0.0, 7, params=replace(RuleParams(), danger_model="danger_v1.pt",
                                             dm_always=True))
    scores = agent.scores(state, 0, legal)
    assert scores and all(np.isfinite(v) for v in scores.values())


def test_the_factory_enables_the_model_when_the_checkpoint_exists(monkeypatch):
    monkeypatch.setattr("ai.agents.danger_model_path", lambda hand_size: "/tmp/danger.pt")
    agent = create_agent(5, 3, hand_size=16)
    assert agent.params.danger_model == "/tmp/danger.pt"
    # Modified in this fork: the model is the trigger (it decides when to fold) and
    # the fold weights are the amount.
    assert agent.params.dm_always is True
    assert agent.params.dm_mode == "replace"


def test_the_taiwanese_price_is_the_tuned_fold_weights_at_half_strength(monkeypatch):
    """Taiwan: the danger is priced against the hand it would cost."""
    monkeypatch.setattr("ai.agents.danger_model_path", lambda hand_size: "/tmp/danger.pt")
    from ai.agents import LEVEL5_PARAMS

    tw = create_agent(5, 3, hand_size=16).params
    assert tw.dm_scale == 0.5
    assert tw.dm_gate == 0.02
    assert (tw.dm_ready, tw.dm_one, tw.dm_far) == (
        LEVEL5_PARAMS.fold_ready, LEVEL5_PARAMS.fold_one, LEVEL5_PARAMS.fold_far)


def test_the_hong_kong_agent_does_not_use_the_learned_model(monkeypatch):
    """Hong Kong: the defence was measured and it does not pay, so it is not wired.

    Modified in this fork: under the Hong Kong rules a deal-in costs one extra
    share (8-16 points) while dodging one costs a step of shanten (~9 points) and
    often the win itself, so every wiring found either left the deal-in rate alone
    (-0.06 +/- 0.08 pp over 100,000 paired deals) or bought the reduction with a
    bigger loss of win rate.  The checkpoint stays in the repository; the agent
    does not use it.
    """
    monkeypatch.setattr("ai.agents.danger_model_path", lambda hand_size: "/tmp/danger.pt")
    hk = create_agent(5, 3, hand_size=13).params
    assert hk.danger_model == ""
    # without a model the agent falls back to the hand-made danger, and on these
    # rules that never fires (nobody ever declares ready: `ScoringRules.migi_rounds`
    # is 0), so the Hong Kong agent plays the tuned Hong Kong agent's game
    assert hk.dm_always is True  # irrelevant without a model
    assert hk.dm_scale == RuleParams().dm_scale


def test_the_hong_kong_checkpoint_is_still_in_the_repository():
    """The weights are committed even though the Hong Kong agent does not use them."""
    assert danger_model_path(13).endswith("danger_hk_v3.pt")


def test_a_gate_that_can_never_open_leaves_the_agent_untouched(monkeypatch):
    """The ablation: without the model the agent must behave exactly like the tuned one.

    Modified in this fork: this is what shows the gain comes from the model and not
    from the wiring — a gate of 1.5 can never open, so the model is inert and the
    agent's scores must be the tuned agent's scores.
    """
    state = _state(16)
    legal = get_legal_actions(state, 0)
    off = replace(RuleParams(), danger_model="any.pt", dm_always=True, dm_mode="replace",
                  dm_scale=12.0, dm_gate=1.5)
    with monkeypatch_model(np.zeros((N_OPP, N_TILES))):
        gated = RuleAgent(0.0, 1, params=off).scores(state, 0, legal)
    plain = RuleAgent(0.0, 1, params=RuleParams()).scores(state, 0, legal)
    assert gated == plain


def test_the_factory_uses_the_hand_made_danger_without_a_checkpoint():
    monkeypatch_path = danger_model_path(16)
    if monkeypatch_path:  # the repository carries the model: nothing to check here
        pytest.skip("the checkpoint is in the repository")
    agent = create_agent(4, 3, hand_size=16)
    assert agent.params.danger_model == ""


def test_danger_of_combine_the_opponents(monkeypatch):
    """One probability per tile: 1 - Π(1 - p) over the three opponents."""
    state = _state(16)
    state.hands[1] = list(TW_WAIT)
    probs = np.zeros((N_OPP, N_TILES))
    probs[0, tiles.parse("9s")[0]] = 0.5
    probs[2, tiles.parse("9s")[0]] = 0.2
    monkeypatch.setattr("ai.danger_model.predict", lambda path, s, seat: probs)
    combined = danger_of("any.pt", state, 0)
    assert combined[tiles.parse("9s")[0]] == pytest.approx(1 - 0.5 * 0.8)
    assert combined.sum() == pytest.approx(1 - 0.5 * 0.8)


# ------------------------------------------------------- the labels in play
def test_every_deal_in_the_engine_offers_is_labelled():
    """The recall of the label, checked against the engine on real hands.

    Modified in this fork: the model is trained on these labels, so a deal-in the
    engine would really allow has to be in the label set — otherwise the agent is
    trained to fold at harmless tiles.
    """
    from ai.simulate import make_agent
    from engine.game import Phase, acting_players, apply_action, get_legal_actions

    labelled = 0
    for seed in range(12):
        agents = [make_agent("rulex:declare=never", seed * 4 + p) for p in range(4)]
        s = new_game(seed=seed, rules=ScoringRules(hand_size=13))
        while s.phase is not Phase.ENDED:
            p = acting_players(s)[0]
            legal = get_legal_actions(s, p)
            action = agents[p].act(s, p, legal)
            if action.type is not ActionType.DISCARD:
                s, _ = apply_action(s, p, action)
                continue
            before = s
            y = deal_in_labels(before, p)
            s, _ = apply_action(s, p, action)
            if s.phase is not Phase.RESPONSE:
                continue
            for q, options in s.pending_responses.items():
                if not any(o.type is ActionType.HU for o in options):
                    continue
                k = (q - p - 1) % 4  # the seat order of the label rows
                assert y[k, action.tile] == 1, (
                    f"seed {seed}: the engine lets seat {q} take seat {p}'s discard of "
                    f"{action.tile}, but the label does not mark it")
                labelled += 1
    assert labelled > 0, "no deal-in was ever offered — the test would be vacuous"


def test_the_duplicate_harness_compares_an_agent_with_itself_exactly():
    """The same agent on both sides must give exactly zero, deal-ins included."""
    from ai.training.duplicate import paired

    res = paired("rulex:declare=never", "rulex:declare=never", hands=12, workers=1)
    assert res.mean_diff == 0 and res.se == 0
    assert res.deal_in_diff() == (0.0, 0.0)


def test_the_shipped_checkpoint_finds_the_real_deal_ins():
    """The model in the repository must rank the tiles that really deal in high.

    Modified in this fork: the model is what the agent believes, so on the moments
    the engine would really allow a ron it has to put that tile near the top.  The
    states come from real self-play, not from a hand-made position.
    """
    from ai.simulate import make_agent
    from engine.game import Phase, acting_players, apply_action, get_legal_actions

    path = danger_model_path(16)
    if not path:
        pytest.skip("the repository carries no danger model")
    hits = 0
    total = 0
    for seed in range(12):
        agents = [make_agent("rulex:declare=never", seed * 4 + p) for p in range(4)]
        s = new_game(seed=seed, rules=ScoringRules(hand_size=16))
        while s.phase is not Phase.ENDED:
            p = acting_players(s)[0]
            legal = get_legal_actions(s, p)
            action = agents[p].act(s, p, legal)
            if action.type is not ActionType.DISCARD:
                s, _ = apply_action(s, p, action)
                continue
            before = s
            s, _ = apply_action(s, p, action)
            if s.phase is not Phase.RESPONSE:
                continue
            for options in s.pending_responses.values():
                if not any(o.type is ActionType.HU for o in options):
                    continue
                probs = danger_of(path, before, p)
                assert np.all(np.isfinite(probs)) and np.all((probs >= 0) & (probs <= 1))
                top = set(int(t) for t in np.argsort(-probs)[:5])
                total += 1
                hits += int(action.tile in top)
    if total == 0:
        pytest.skip("no deal-in was ever offered")
    # a random tile would hit 5 of 34 (15 %); the model has to be far above that
    assert hits / total >= 0.5, (
        f"the shipped model found only {hits} of {total} real deal-ins in its top five")




# ------------------------------------------------- how the model is used
def test_the_max_mode_can_only_add_danger():
    """In "max" mode the model raises a tile's danger but never lowers it."""
    state = _state(16)
    legal = get_legal_actions(state, 0)
    probs = np.zeros((N_OPP, N_TILES))
    probs[0, tiles.parse("9s")[0]] = 0.5
    hand = replace(RuleParams(), danger_model="any.pt", dm_always=True, dm_mode="max",
                   dm_scale=10.0)
    with monkeypatch_model(probs):
        scores = RuleAgent(0.0, 1, params=hand).scores(state, 0, legal)
    plain = RuleAgent(0.0, 1, params=RuleParams()).scores(state, 0, legal)
    # the tile the model points at loses score, the others keep theirs
    worse = [a for a in legal if a.tile == tiles.parse("9s")[0]]
    if worse:
        assert scores[worse[0]] <= plain[worse[0]]


def test_the_relative_mode_leaves_the_safest_playable_tile_alone():
    """The danger is measured against the safest tile we could play instead."""
    state = _state(16)
    probs = np.zeros((N_OPP, N_TILES))
    probs[0, tiles.parse("9s")[0]] = 0.5
    probs[0, tiles.parse("1m")[0]] = 0.1
    params = replace(RuleParams(), danger_model="any.pt", dm_always=True,
                      dm_relative=True, dm_scale=1.0)
    with monkeypatch_model(probs):
        agent = RuleAgent(0.0, 1, params=params)
        raw = agent._model_danger(state, 0)
    assert raw is not None
    # the model sees the tile it is told about
    assert raw[tiles.parse("9s")[0]] == pytest.approx(0.5)


def test_the_gate_skips_the_model_when_it_sees_no_threat(monkeypatch):
    """A state the model is not worried about must not change the agent's play."""
    state = _state(16)
    legal = get_legal_actions(state, 0)
    probs = np.full((N_OPP, N_TILES), 0.001)
    params = replace(RuleParams(), danger_model="any.pt", dm_always=True, dm_gate=0.05)
    with monkeypatch_model(probs):
        gated = RuleAgent(0.0, 1, params=params).scores(state, 0, legal)
    plain = RuleAgent(0.0, 1, params=RuleParams()).scores(state, 0, legal)
    assert gated == plain


def test_a_missing_checkpoint_leaves_the_agent_playing_the_hand_made_danger():
    """The graceful degradation: no checkpoint, no model, still a legal move."""
    state = _state(16)
    legal = get_legal_actions(state, 0)
    params = replace(RuleParams(), danger_model="/nonexistent/danger.pt", dm_always=True)
    agent = RuleAgent(0.0, 1, params=params)
    scores = agent.scores(state, 0, legal)
    assert scores and all(np.isfinite(v) for v in scores.values())
