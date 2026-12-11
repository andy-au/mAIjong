"""Table helpers sent to clients: tsumogiri flags and ready-hand waits."""

from __future__ import annotations

from ai.agents import RuleAgent
from backend.ws.view import discard_flags, discard_waits, draw_summary, masked_state, ready_waits
from engine import tiles
from engine.actions import Action, ActionType
from engine.game import Phase, acting_players, apply_action, get_legal_actions, new_game
from engine.score import ScoringRules
from engine.shanten import shanten
from engine.wall import opening_roll


def test_opening_roll_and_remaining_wall_match_the_game() -> None:
    for rules, total in ((ScoringRules(), 144),
                         (ScoringRules(hand_size=13, hk_flowers=True), 144),
                         (ScoringRules(hand_size=13, hk_flowers=False), 136)):
        game = new_game(seed=41, dealer=2, rules=rules)
        view = masked_state(game, 0)
        dice, break_seat, break_stack = opening_roll(41, 2, total)
        assert view["dice"] == list(dice) and len(dice) == 3
        assert view["break_seat"] == break_seat
        assert view["break_stack"] == break_stack
        assert view["wall_total"] == total
        assert view["wall_remaining"] == len(game.wall)
        assert break_stack == 8
        per_side = total // 8
        used_stacks = (total - len(game.wall)) // 2
        opening = break_seat * per_side + break_stack
        assert sum((seat * per_side + index - opening + per_side * 4) % (per_side * 4)
                   >= used_stacks for index in range(per_side) for seat in [break_seat]) == 8
        assert opening_roll(41, 2, total) == (dice, break_seat, break_stack)

    initial = len(new_game(seed=9).wall)
    assert any(len(state.wall) < initial
               and masked_state(state, 0)["wall_remaining"] == len(state.wall)
               for state in play(9, 30))


def play(seed: int, steps: int = 400):
    s = new_game(seed=seed)
    agents = [RuleAgent(0.0, seed + i) for i in range(4)]
    for _ in range(steps):
        if s.phase is Phase.ENDED:
            break
        p = acting_players(s)[0]
        yield s
        s, _ = apply_action(s, p, agents[p].act(s, p, get_legal_actions(s, p)))


def test_tsumogiri_flags_line_up_with_rivers():
    seen_true = seen_false = False
    for seed in range(5):
        for s in play(seed):
            flags = discard_flags(s)
            for p in range(4):
                assert len(flags[p]) == len(s.discards[p])
                seen_true |= any(flags[p])
                seen_false |= not all(flags[p])
    assert seen_true and seen_false
    view = masked_state(new_game(seed=1), 0)
    assert all(pl["tsumogiri"] == [] for pl in view["players"])


def test_discard_waits_are_real_waits():
    checked = 0
    for seed in range(12):
        for s in play(seed):
            if s.phase is not Phase.DISCARD:
                continue
            seat = s.turn
            waits = discard_waits(s, seat)
            for t_str, ws in waits.items():
                t = int(t_str)
                counts = tiles.to_counts(s.hands[seat])
                counts[t] -= 1
                for w, left in ws:
                    complete = list(counts)
                    complete[w] += 1
                    assert shanten(complete, len(s.melds[seat])) == -1
                    assert 0 <= left <= 4
                checked += 1
    assert checked > 0
    assert discard_waits(new_game(seed=2), 1) == {}  # not this seat's discard turn


def test_ready_waits_only_in_own_view_and_complete_the_hand():
    ready = 0
    for seed in range(12):
        for s in play(seed):
            for seat in range(4):
                waits = ready_waits(s, seat)
                hand = list(s.hands[seat])
                if len(hand) % 3 == 2 and waits:
                    hand.remove(s.last_draw)
                counts = tiles.to_counts(hand)
                for w, left in waits:
                    complete = list(counts)
                    complete[w] += 1
                    assert shanten(complete, len(s.melds[seat])) == -1
                    assert 0 <= left <= 4 - counts[w]
                ready += bool(waits)
            view = masked_state(s, 0)
            assert "waits" in view["players"][0]
            assert all("waits" not in pl for pl in view["players"][1:])
    assert ready > 0
    assert all("waits" not in pl for pl in masked_state(new_game(seed=3), None)["players"])


def test_ligu_migi_shows_its_actual_wait() -> None:
    game = new_game(seed=3, rules=ScoringRules(migi_rounds=1, ligu=True))
    game.hands[0] = sorted(tiles.parse("11m 22m 33m 44p 55p 66s 東東 中中 9s"))
    game.turn = 0
    game.dealer = 0
    game.n_discards = [0] * 4
    discard = tiles.parse("9s")[0]
    wait = tiles.parse("中")[0]
    assert wait in [tile for tile, _ in discard_waits(game, 0)[str(discard)]]
    game, _ = apply_action(game, 0, Action(ActionType.TING, discard))
    assert game.migi[0]
    assert wait in [tile for tile, _ in ready_waits(game, 0)]


def test_draw_summary_marks_ready_hands():
    from engine.ting import is_tenpai

    draws = 0
    for seed in range(40):
        states = list(play(seed, steps=2000))
        s = states[-1] if states else None
        while s is not None and s.phase is not Phase.ENDED:  # play() yields before the final move
            p = acting_players(s)[0]
            s, _ = apply_action(s, p, RuleAgent(0.0, seed).act(s, p, get_legal_actions(s, p)))
        if s is None or s.result is None or s.result["kind"] == "HU":
            continue
        d = draw_summary(s)
        assert d["declared"] == list(s.declared_ting)
        for p in range(4):
            assert d["tenpai"][p] == is_tenpai(tiles.to_counts(s.hands[p]), len(s.melds[p]))
        draws += 1
        if draws >= 3:
            break
    assert draws > 0
