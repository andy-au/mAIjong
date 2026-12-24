"""包牌責任 over the wire: the offer is announced, rejected when it must be, and kept."""

from __future__ import annotations

import asyncio

from backend.ws.hub import Room, RoomConfig, Seat
from engine import tiles
from engine.game import new_game
from engine.match import new_match
from engine.score import ScoringRules


class Socket:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_json(self, data: dict) -> None:
        self.messages.append(data)


def _room(hand_size: int = 13, hk_bao: bool = True) -> tuple[Room, Socket]:
    """A started Hong Kong table with a human in seat 0 and bots in the rest."""
    config = RoomConfig(hand_size=hand_size, hk_bao=hk_bao, time_limit=None)
    room = Room("r1", "ABC123", "PRIVATE", config, None)
    room.seats[0] = Seat(0, name="human")
    for i in (1, 2, 3):
        room.seats[i] = Seat(i, name=f"bot{i}", bot_level=1)
    sock = Socket()
    room.seats[0].sockets.append(sock)
    room.status = "IN_GAME"
    room.game = new_game(7, rules=ScoringRules(hand_size=hand_size, hk_bao=hk_bao))
    # seat 2 waits on 5s; seat 1 waits on nothing
    room.game.hands[2] = sorted(tiles.parse("123m 456m 789p 123s 5s"))
    room.game.hands[1] = sorted(tiles.parse("123m 456m 789p 12s 56s"))
    return room, sock


def test_a_declared_bao_is_announced_to_the_table() -> None:
    async def run() -> None:
        room, sock = _room()
        await room.handle(0, {"type": "BAO", "payload": {"target": 2}})
        kinds = [m["type"] for m in sock.messages]
        assert "BAO" in kinds, kinds
        bao = next(m for m in sock.messages if m["type"] == "BAO")
        assert bao["payload"] == {"target": 2, "bao_by": 0}
        # the view every seat reads carries the same declaration
        updates = [m for m in sock.messages if m["type"] == "STATE_UPDATE"]
        assert updates, kinds
        assert updates[-1]["payload"]["bao"] == {"2": 0}
        assert room.bao_decls == [(0, 2)]

    asyncio.run(run())


def test_bao_is_rejected_when_the_covered_player_is_not_waiting() -> None:
    async def run() -> None:
        room, sock = _room()
        await room.handle(0, {"type": "BAO", "payload": {"target": 1}})
        err = next(m for m in sock.messages if m["type"] == "ERROR")
        assert err["payload"]["code"] == "BAO_REJECTED", err
        assert room.bao_decls == []

    asyncio.run(run())


def test_a_player_cannot_cover_their_own_win() -> None:
    async def run() -> None:
        room, sock = _room()
        room.game.hands[0] = sorted(tiles.parse("123m 456m 789p 123s 5s"))
        await room.handle(0, {"type": "BAO", "payload": {"target": 0}})
        err = next(m for m in sock.messages if m["type"] == "ERROR")
        assert err["payload"]["code"] == "BAO_REJECTED", err

    asyncio.run(run())


def test_bao_is_refused_on_a_sixteen_tile_table() -> None:
    async def run() -> None:
        room, sock = _room(hand_size=16)
        room.game.hands[2] = sorted(tiles.parse("123m 456m 789p 123s 5s"))
        await room.handle(0, {"type": "BAO", "payload": {"target": 2}})
        err = next(m for m in sock.messages if m["type"] == "ERROR")
        assert err["payload"]["code"] == "BAO_REJECTED", err
        assert "13-tile" in err["payload"]["message"], err

    asyncio.run(run())


def test_bao_is_refused_when_the_table_turned_the_rule_off() -> None:
    async def run() -> None:
        room, sock = _room(hk_bao=False)
        await room.handle(0, {"type": "BAO", "payload": {"target": 2}})
        err = next(m for m in sock.messages if m["type"] == "ERROR")
        assert err["payload"]["code"] == "BAO_REJECTED", err
        assert "does not allow" in err["payload"]["message"], err

    asyncio.run(run())


def test_the_first_offer_stands() -> None:
    async def run() -> None:
        room, sock = _room()
        await room.handle(0, {"type": "BAO", "payload": {"target": 2}})
        second = Socket()
        room.seats[1].sockets.append(second)
        await room.handle(1, {"type": "BAO", "payload": {"target": 2}})
        err = next(m for m in second.messages if m["type"] == "ERROR")
        assert err["payload"]["code"] == "BAO_REJECTED", err
        assert room.bao_decls == [(0, 2)]

    asyncio.run(run())


def test_a_bao_survives_a_snapshot_round_trip() -> None:
    """A table that restarts keeps the offer, so the payer still covers the win."""
    async def run() -> None:
        room, _ = _room()
        await room.handle(0, {"type": "BAO", "payload": {"target": 2}})
        room.match = new_match(rounds=1, rules=ScoringRules(hand_size=13))
        room.hand_seed = 7
        snap = room.snapshot()
        assert snap["bao_decls"] == [[0, 2]]

        revived = Room("r1", "ABC123", "PRIVATE", RoomConfig(hand_size=13), None)
        revived.restore(snap)
        assert revived.bao_decls == [(0, 2)]
        assert revived.game is not None
        assert revived.game.bao == {2: 0}

    asyncio.run(run())
