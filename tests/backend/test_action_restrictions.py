"""Only the owner receives rule restrictions; explanations follow legal actions."""
from dataclasses import replace

from backend.ws.view import masked_state
from engine.actions import ActionType as A
from engine.game import Phase, action_restrictions, apply_action, get_legal_actions
from engine.score import ScoringRules
from tests.engine.test_game_rules import FILLER, TENPAI_6S, act, build


def test_pass_win_reason_follows_lock_and_is_private():
    s = build(["6s 123m 456m 789m 111p 東東 中", TENPAI_6S, FILLER, FILLER],
              wall="6s 東南西北中發白東南西北")
    s = act(s, 0, A.DISCARD, "6s")
    s = act(s, 1, A.PASS)
    reason = {"code": "PASS_WIN", "self_draw_blocked": True, "renewal": "winning_draw"}
    assert reason in masked_state(s, 1)["action_restrictions"]
    assert reason not in masked_state(s, 0)["action_restrictions"]
    assert masked_state(s, None)["action_restrictions"] == []
    assert A.HU not in {a.type for a in get_legal_actions(s, 1)}
    s = act(s, 1, A.DISCARD, "6s")
    assert {**reason, "renewal": "await_draw"} in action_restrictions(s, 1)


def test_concealed_kong_does_not_clear_pass_win_reason():
    s = build(["1111p 123m 456m 789m 456s 東", FILLER, FILLER, FILLER])
    s.pass_lock[0] = s.passed_win[0] = True
    s = act(s, 0, A.KONG, "1p")
    assert {"code": "PASS_WIN", "self_draw_blocked": True} in action_restrictions(s, 0)


def test_pass_pon_reason_lifts_at_normal_turn():
    s = build(["9s 123m 456m 789m 111p 東東 中", FILLER,
               "99s 12m 345m 789m 1p 2p 3p 中 白 發", FILLER], wall="東南西北中發白東南西北")
    s = act(s, 0, A.DISCARD, "9s")
    s = act(s, 2, A.PASS)
    assert {"code": "PASS_PON"} in action_restrictions(s, 2)
    discard = next(a for a in get_legal_actions(s, 1) if a.type is A.DISCARD)
    s, _ = apply_action(s, 1, discard)
    while s.phase is Phase.RESPONSE:
        s = act(s, next(p for p in s.pending_responses if p not in s.responses), A.PASS)
    assert s.turn == 2
    assert {"code": "PASS_PON"} not in action_restrictions(s, 2)


def low_faan_game():
    s = build(["123m 456m 789p 123s 東東", FILLER, FILLER, FILLER],
              last_draw="東", rules=ScoringRules(hand_size=13, hk_min_faan=3,
                                               hk_closed_faan=False, hk_flowers=False))
    s.n_discards[0] = 1
    s.n_draws[0] = 2
    return s


def test_minimum_explains_only_a_completed_hand_with_actual_score():
    s = low_faan_game()
    reasons = action_restrictions(s, 0)
    minimum = next(r for r in reasons if r["code"] == "MIN_POINTS")
    assert minimum["required"] == 3 and minimum["unit"] == "faan"
    assert minimum["actual"] < 3
    assert A.HU not in {a.type for a in get_legal_actions(s, 0)}
    s.rules = replace(s.rules, hk_min_faan=minimum["actual"])
    assert not action_restrictions(s, 0)
    assert A.HU in {a.type for a in get_legal_actions(s, 0)}
    s.hands[0].pop()
    assert not action_restrictions(s, 0)


def test_minimum_reason_uses_discard_scoring_and_is_not_shared():
    s = low_faan_game()
    s.hands[0].pop()
    s.phase = Phase.RESPONSE
    s.last_discard = (1, 27)
    notice = next(r for r in action_restrictions(s, 0) if r["code"] == "MIN_POINTS")
    assert notice["actual"] < notice["required"]
    assert masked_state(s, None)["action_restrictions"] == []
    assert not any(r["code"] == "MIN_POINTS" for r in masked_state(s, 2)["action_restrictions"])


def test_ended_hand_has_no_restrictions():
    s = low_faan_game()
    s.pass_lock[0] = s.passed_win[0] = s.pon_lock[0] = True
    s.phase = Phase.ENDED
    assert not action_restrictions(s, 0)
