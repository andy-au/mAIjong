"""Exercise the entire variant selection path without shipping a third game."""
from dataclasses import asdict, replace

import pytest

from ai.agents import AGENT_FACTORIES, RandomAgent, RuleAgent, create_agent
from backend.routers.rooms import ConfigIn
from backend.ws.hub import RoomManager
from backend.ws.view import masked_state
from engine.actions import CHI_ACTIONS, ActionType
from engine.game import new_game
from engine.rulesets import HONG_KONG, RULESETS, register
from engine.score import HandScore, ScoringRules, Settlement, WinContext, score_hand, settle
from scripts.generate_rulesets import OUTPUT, render
from tests.engine.test_game_rules import FILLER, act, build, legal_types


def test_catalog_matches_frontend_and_agents():
    assert OUTPUT.read_text(encoding="utf-8") == render()
    for spec in RULESETS.values():
        assert spec.agent in AGENT_FACTORIES
        assert set(spec.match_fields) <= set(ScoringRules.__dataclass_fields__)
    with pytest.raises(ValueError, match="duplicate"):
        register(HONG_KONG)


@pytest.mark.parametrize(("game", "size", "agent"), [
    ("hong_kong", 13, RuleAgent), ("taiwan", 16, RandomAgent),
])
def test_legacy_room_and_replay(game, size, agent):
    old = ConfigIn(hand_size=size).to_config()
    current = ConfigIn(ruleset=game).to_config()
    assert current == old
    rules = current.scoring_rules()
    assert rules == ScoringRules(hand_size=size)
    assert ScoringRules(**rules.to_dict()).to_dict() == rules.to_dict()
    assert isinstance(create_agent(1, ruleset=game), agent)
    view = masked_state(new_game(seed=27, rules=rules), 0)
    assert (view["ruleset"], view["ruleset_version"], view["hand_size"]) == (game, 1, size)


@pytest.mark.parametrize("config", [
    {"ruleset": "unknown"}, {"ruleset": ""}, {"ruleset": "taiwan", "hand_size": 13},
    {"ruleset": "hong_kong", "ruleset_version": 2},
])
def test_invalid_game_is_not_silently_substituted(client, config):
    assert client.post("/api/v1/rooms", json={"config": config}).status_code == 422
    assert client.post("/api/v1/rooms/quick/join", json=config).status_code == 422


def test_same_size_variant_isolated(monkeypatch, client):
    # Reuse HK scoring, opt out of chi and select a different AI.
    variant = replace(HONG_KONG, id="test_no_chi", allow_chi=False, agent="test_bot")
    monkeypatch.setitem(RULESETS, variant.id, variant)
    monkeypatch.setitem(AGENT_FACTORIES, variant.agent, lambda level, seed: RandomAgent(seed))
    response = client.post("/api/v1/rooms", json={"config": {"ruleset": variant.id}})
    assert response.status_code == 201
    public = response.json()["room"]["config"]
    assert (public["ruleset"], public["hand_size"]) == (variant.id, 13)
    config = ConfigIn(ruleset=variant.id).to_config()
    manager = RoomManager()
    room = manager.create("test", "QUICK", config, None)
    assert manager.find_quick(hand_size=13) is None
    assert manager.find_quick(config=config) is room
    assert isinstance(create_agent(2, ruleset=variant.id), RandomAgent)
    assert isinstance(create_agent(2, ruleset="hong_kong"), RuleAgent)
    for spec in (HONG_KONG, variant):
        rules = ScoringRules(ruleset=spec.id)
        s = build(["3m 123p 456p 789s 東東 中白", "12m 345p 678p 123s 中發", FILLER, FILLER],
                  rules=rules)
        s = act(s, 0, ActionType.DISCARD, "3m")
        assert bool(legal_types(s, 1) & set(CHI_ACTIONS)) == spec.allow_chi
        assert masked_state(s, 1)["ruleset"] == spec.id
        assert ScoringRules(**rules.to_dict()).variant == spec


def test_scoring_follows_registered_handler(monkeypatch):
    from engine.rulesets.hong_kong import HongKong

    score = HandScore([], True)
    result = Settlement(0, [], [], 0, {})

    class Custom(HongKong):
        def score(self, ctx, profile):
            return score

        def settle(self, ctx, rules, profile):
            return result

    spec = Custom(**{**asdict(HONG_KONG), "id": "test_score"})
    monkeypatch.setitem(RULESETS, spec.id, spec)
    ctx = WinContext(0, 0, 0, 0, 0, (), (), (), None, ruleset=spec.id)
    assert score_hand(ctx) is score
    assert settle(ctx) is result
    with pytest.raises(ValueError, match="different rulesets"):
        settle(ctx, ScoringRules(hand_size=13))


@pytest.mark.parametrize("size", [13, 16])
def test_old_snapshot_and_replay_rebuild_same_deal(size):
    from backend.replay import ReplayError, _start
    from backend.ws.hub import Room, RoomConfig
    from engine.match import new_match

    room = Room("test", "ABC123", "PRIVATE", RoomConfig(hand_size=size), None)
    room.match = new_match(rounds=1, rules=room.config.scoring_rules())
    room.hand_seed = 123
    room.status = "IN_GAME"
    snap = room.snapshot()
    for obj in [snap["config"], snap["match"]["rules"]]:
        del obj["ruleset"], obj["ruleset_version"]
    restored = Room("test", "ABC123", "PRIVATE", RoomConfig(**snap["config"]), None)
    restored.restore(snap)
    assert restored.game is not None
    meta = dict(seed=123, dealer=room.match.dealer, round_wind=room.match.round_wind,
                dealer_streak=0, game_id="old", rules=snap["match"]["rules"])
    replay = _start(meta)
    assert restored.game.rules.ruleset == replay.rules.ruleset == room.config.ruleset
    assert restored.game.hands == replay.hands
    with pytest.raises(ReplayError):
        _start({**meta, "rules": {"ruleset": "missing"}})


def test_quick_match_compares_game_options(client):
    def join(mode):
        res = client.post("/api/v1/rooms/quick/join",
                          json={"ruleset": "hong_kong", "hk_discard_mode": mode})
        assert res.status_code == 200
        return res.json()["room"]["room_id"]

    assert join("half") != join("full")


@pytest.mark.parametrize(("size", "mode"), [(13, "none"), (16, "renew")])
def test_old_match_adopts_pass_policy_at_next_hand(size, mode):
    import asyncio

    from backend.ws.hub import Room, RoomConfig
    from engine.match import new_match

    async def run():
        room = Room("test", "ABC123", "PRIVATE", RoomConfig(hand_size=size, time_limit=None), None)
        room.match = new_match(rules=ScoringRules.from_snapshot({"hand_size": size}))
        assert room.match.rules.pass_mode == "legacy"
        for seat in range(4):
            room.join(None, f"Guest{seat}", seat)
        room.status = "IN_GAME"
        try:
            await room._new_hand()
            assert room.game.rules.pass_mode == mode
            assert ScoringRules.from_snapshot(room.snapshot()["match"]["rules"]).pass_mode == mode
        finally:
            await room.close()

    asyncio.run(run())
