"""Hong Kong bots must plan for a legal three-faan win, not just tenpai."""

from ai.agents import create_agent
from ai.agents.rule_agent import RuleAgent
from engine import tiles
from engine.actions import Action, ActionType
from engine.game import Phase, get_legal_actions, new_game
from engine.score import ScoringRules


def test_discard_values_three_faan_wait_over_unwinnable_tenpai() -> None:
    game = new_game(42, rules=ScoringRules(hand_size=13))
    seat = game.dealer
    game.flowers[seat] = [35]  # wrong flower: neither 正花 nor 無花
    discard = Action(ActionType.DISCARD, tiles.parse("北")[0])
    agent = RuleAgent()

    game.hands[seat] = sorted(tiles.parse("123m 456m 789p 11s 55s 北"))
    low = agent.scores(game, seat, [discard])[discard]
    game.hands[seat] = sorted(tiles.parse("123m 456m 789m 東東 55m 北"))
    high = agent.scores(game, seat, [discard])[discard]

    assert low < 0 < high
    assert high - low > 10


def test_call_avoids_opening_a_hand_without_three_faan_route() -> None:
    game = new_game(42, rules=ScoringRules(hand_size=13))
    seat = (game.dealer + 1) % 4
    game.phase = Phase.RESPONSE
    game.turn = game.dealer
    game.flowers[seat] = [35]
    agent = RuleAgent()
    action = Action(ActionType.PON)

    game.hands[seat] = sorted(tiles.parse("123m 456m 789p 55s 55p"))
    game.last_discard = (game.dealer, tiles.parse("5p")[0])
    assert agent._hk_call_score(game, seat, action, [0] * 34, 2.0) < 0

    game.hands[seat] = sorted(tiles.parse("123m 456m 789m 55m 66m"))
    game.last_discard = (game.dealer, tiles.parse("6m")[0])
    assert agent._hk_call_score(game, seat, action, [0] * 34, 2.0) > 0


def test_beginner_bot_takes_a_legal_three_faan_win() -> None:
    game = new_game(42, rules=ScoringRules(hand_size=13))
    bot = create_agent(1, seed=1, hand_size=13)
    legal = [Action(ActionType.PASS), Action(ActionType.HU)]
    assert bot.act(game, game.dealer, legal) == Action(ActionType.HU)


def test_hong_kong_settings_do_not_change_sixteen_tile_ai() -> None:
    plain = new_game(42, rules=ScoringRules(hand_size=16))
    modified = new_game(42, rules=ScoringRules(
        hand_size=16, hk_min_faan=1, hk_max_faan=13, hk_scoring="full",
        hk_min_points=123, hk_flowers=False, hk_closed_faan=False))
    assert plain.hands == modified.hands
    assert plain.wall == modified.wall
    seat = plain.dealer
    legal = get_legal_actions(plain, seat)
    agent = RuleAgent(seed=7)
    assert agent.scores(plain, seat, legal) == agent.scores(modified, seat, legal)


def test_fourth_copy_may_still_complete_a_sequence():
    from ai.danger import suspected_danger

    game = new_game(9)
    seen = [0] * 34
    seen[4] = seen[27] = 4
    assert suspected_danger(game, 4, seen, [1]) > 0
    assert suspected_danger(game, 27, seen, [1]) == 0
    seen[3] = seen[5] = 4
    assert suspected_danger(game, 4, seen, [1]) == 0


def test_dead_dragon_pair_loses_triplet_bonus():
    from ai.agents.rule_agent import _hk_faan_path_bonus

    game = new_game(7, rules=ScoringRules(hand_size=13))
    counts = tiles.to_counts(tiles.parse("123m 456m 789m 11s 中中"))
    seen = counts.copy()
    live = _hk_faan_path_bonus(game, 0, counts, seen)
    seen[31] = 4
    assert live > _hk_faan_path_bonus(game, 0, counts, seen)
