"""Parameterised rule agent, duplicate evaluation and the tuner's helpers."""

from __future__ import annotations

from dataclasses import asdict

from ai.agents.rule_agent import RuleParams
from ai.simulate import make_agent
from ai.training.duplicate import paired
from ai.training.tune import alternatives, spec


def test_default_parameters_are_the_original_rule_agent():
    res = paired("rulex:", "rule", hands=12, workers=1)
    assert res.mean_diff == 0 and res.se == 0
    mixed = paired("rulex:flush=13", "rule", hands=8,
                   opponent="rule|rulex:declare=never|rulex:calls=near", workers=1)
    assert mixed.hands == 8


def test_spec_round_trip_and_alternatives():
    params = {**asdict(RuleParams()), "flush": 13, "w_live": 0.15, "declare": 4}
    s = spec(params)
    assert s == "rulex:declare=4,flush=13,w_live=0.15"
    agent = make_agent(s, 0)
    assert agent.params.flush == 13 and agent.params.w_live == 0.15 and agent.params.declare == 4
    assert spec(asdict(RuleParams())) == "rulex:"
    for name, value in asdict(RuleParams()).items():
        assert value not in alternatives(name, value)
    assert alternatives("declare", "always") == ["never", 3, 4, 5, 6]


def test_level5_can_be_a_promoted_agent_spec(tmp_path, monkeypatch):
    import json

    import ai.agents.neural_agent as na
    from ai.agents import RuleAgent, create_agent

    monkeypatch.setattr(na, "CHECKPOINT_DIR", tmp_path)
    (tmp_path / "level5.json").write_text(json.dumps({"kind": "spec", "path": "rulex:flush=13"}))
    agent = create_agent(5, seed=1)
    assert isinstance(agent, RuleAgent) and agent.params.flush == 13
    (tmp_path / "level5.json").write_text(json.dumps({"kind": "rule", "path": "rule"}))
    assert na.level5_spec() is None


def test_level5_defaults_to_the_tuned_rule_agent_without_a_record(tmp_path, monkeypatch):
    import ai.agents.neural_agent as na
    from ai.agents import LEVEL5_PARAMS, RuleAgent, create_agent

    monkeypatch.setattr(na, "CHECKPOINT_DIR", tmp_path)  # no level5.json, no checkpoints
    agent = create_agent(5, seed=0)
    assert isinstance(agent, RuleAgent)
    # Modified in this fork: Lv5 also carries the learned danger model, so the
    # parameters are the tuned ones *plus* the model — everything else must match.
    tuned = asdict(LEVEL5_PARAMS)
    got = asdict(agent.params)
    model_fields = {"danger_model", "dm_always", "dm_scale", "dm_mode", "dm_gate",
                    "dm_ready", "dm_one", "dm_far"}
    assert {k: v for k, v in got.items() if k not in model_fields} == \
           {k: v for k, v in tuned.items() if k not in model_fields}
    assert got["danger_model"] == agent.params.danger_model
    # the model is the trigger and the danger is priced against the hand it costs
    assert agent.params.dm_mode == "replace" and agent.params.dm_always is True
    # Modified in this fork: on the sixteen-tile rules the danger is priced with the
    # tuned fold weights at half strength — the fold weights say how much the hand is
    # worth, so the danger is priced against it.  (The old wiring multiplied them by
    # a scale of 12, which produced a penalty worth five shanten steps: the defence
    # overrode the hand instead of guarding it.)
    assert agent.params.dm_scale == 0.5 and agent.params.dm_gate == 0.02
    assert (agent.params.dm_ready, agent.params.dm_one, agent.params.dm_far) == (
        LEVEL5_PARAMS.fold_ready, LEVEL5_PARAMS.fold_one, LEVEL5_PARAMS.fold_far)
