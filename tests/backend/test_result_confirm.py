"""Private hands wait for people; timed rooms retain their deadline."""

import asyncio
import time
from unittest.mock import AsyncMock

from backend.ws.hub import Room, RoomConfig, Seat
from engine.match import new_match


class Socket:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_json(self, data: dict) -> None:
        self.messages.append(data)


def waiting_room() -> tuple[Room, Socket, Socket]:
    room = Room("r1", "ABC123", "PRIVATE", RoomConfig(), None)
    room.join(None, "A", 0)
    room.join(None, "B", 1)
    room.seats[2] = Seat(2, name="bot", bot_level=1)
    room.seats[3] = Seat(3, name="bot", bot_level=1)
    first, second = Socket(), Socket()
    room.seats[0].sockets.append(first)
    room.seats[1].sockets.append(second)
    room.match = new_match(rounds=1)
    room.status = "ROUND_END"
    room.version = 7
    room.result_deadline = time.time() + 15
    room.result_confirmed = {2, 3}
    room.round_result = ("ROUND_DRAW", {"tenpai": [False] * 4})
    room._new_hand = AsyncMock()
    return room, first, second


def test_next_hand_waits_for_both_humans() -> None:
    async def run() -> None:
        room, first, second = waiting_room()
        assert room.config.next_hand_delay == 15
        await room._sync_one(0, first)
        assert [m["type"] for m in first.messages[-2:]] == ["ROUND_DRAW", "NEXT_HAND_IN"]
        assert first.messages[-1]["payload"]["required"] == [0, 1]

        await room.handle(0, {"type": "CONFIRM_RESULT"})
        assert room.status == "ROUND_END"
        assert first.messages[-1]["payload"]["confirmed"] == [0]
        before = len(first.messages)
        await room.handle(0, {"type": "CONFIRM_RESULT"})
        assert len(first.messages) == before  # duplicate tab/click is idempotent

        await room.handle(1, {"type": "CONFIRM_RESULT"})
        assert room.status == "IN_GAME"
        assert any(m["type"] == "NEXT_ROUND" for m in first.messages)
        assert any(m["type"] == "NEXT_ROUND" for m in second.messages)
        assert not any(m["type"] == "SEAT_DRAW" for m in first.messages)
        room._new_hand.assert_awaited_once()

    asyncio.run(run())


def test_deadline_advances_without_confirmation() -> None:
    async def run() -> None:
        room, first, _ = waiting_room()
        room.kind = "QUICK"
        room.result_deadline = time.time() - 0.01
        await room._next_hand_later(room.version)
        assert room.status == "IN_GAME"
        assert any(m["type"] == "NEXT_ROUND" for m in first.messages)
        room._new_hand.assert_awaited_once()

    asyncio.run(run())


def test_private_final_hand_requires_host_renewal_then_every_human() -> None:
    async def run() -> None:
        room, first, second = waiting_room()
        assert room.match is not None
        room.match.finished = True
        room.match.scores = [120, -40, -30, -50]
        room.host_seat = 0
        room.result_deadline = None
        room.rng.seed(7)
        await room.handle(1, {"type": "CONFIRM_RESULT"})
        assert room.result_confirmed == {2, 3}
        await room.handle(1, {"type": "REMATCH"})
        assert not room.renewal_open
        await room.handle(0, {"type": "REMATCH"})
        assert room.renewal_open and room.status == "ROUND_END"
        assert room.result_confirmed == {0, 2, 3}
        assert first.messages[-1]["payload"]["seconds"] is None
        await room.handle(1, {"type": "CONFIRM_RESULT"})
        assert room.status == "IN_GAME"
        assert room.match is not None and not room.match.finished
        assert sorted(room.match.scores) == [-50, -40, -30, 120]
        assert room.host_seat == room.seat_alias[0]
        assert any(m["type"] == "SEAT_DRAW" for m in second.messages)
        room._new_hand.assert_awaited_once()

    asyncio.run(run())


def test_drawn_seats_keep_original_websocket_tickets_and_scores() -> None:
    async def run() -> None:
        room, first, second = waiting_room()
        assert room.match is not None
        room.match.scores = [30, -10, -10, -10]
        room.host_seat = 0
        room.rng.seed(7)
        async with room.lock:
            await room._draw_seats_locked()
        assert room.match.scores[room.seat_alias[0]] == 30
        assert room.match.scores[room.seat_alias[1]] == -10
        assert room.host_seat == room.seat_alias[0]
        await room.handle(0, {"type": "PING"})
        assert first.messages[-1]["type"] == "PONG"
        assert second.messages[-1]["type"] == "SEAT_DRAW"

    asyncio.run(run())


def test_host_remove_revokes_ticket_and_does_not_block_next_hand():
    async def run():
        room, _, second = waiting_room()
        remove = {"type": "HOST_CONTROL", "payload": {"op": "remove", "seat": 1}}
        await room.handle(1, remove)
        assert not room.seats[1].is_bot
        await room.handle(0, {"type": "CONFIRM_RESULT"})
        await room.handle(0, remove)
        assert room.seats[1].is_bot and second.messages[-1]["type"] == "REMOVED"
        assert not await room.connect(1, Socket())
        assert room.status == "IN_GAME"
        await room.close()

    asyncio.run(run())


def test_pause_survives_queued_bot_move_and_resumes_on_disconnect():
    async def run():
        room = Room("r", "ABC123", "PRIVATE", RoomConfig(bot_delay=20), None)
        room.join(None, "host")
        socket = Socket()
        await room.connect(0, socket)
        await room.start()
        version = room.version
        await room.handle(0, {"type": "HOST_CONTROL", "payload": {"op": "pause"}})
        assert room.paused and room.deadline is None
        await room._auto_move(room.game.turn, version, 0, False)
        assert not room.actions
        await room.disconnect(0, socket)
        assert not room.paused
        await room.close()

    asyncio.run(run())


def test_host_edits_waiting_room_and_disbands():
    async def run():
        room = Room("r", "ABC123", "PRIVATE", RoomConfig(hand_size=13), None)
        room.join(None, "host")
        room.join(None, "guest")
        bot = {"type": "HOST_CONTROL", "payload": {"op": "bot", "seat": 2, "level": 4}}
        close = {"type": "HOST_CONTROL", "payload": {"op": "close"}}
        await room.handle(1, bot)
        await room.handle(1, close)
        assert room.seats[2] is None and room.status == "WAITING"
        await room.handle(0, bot)
        assert room.seats[2].bot_level == 4
        await room.handle(0, close)
        assert not await room.connect(1, Socket())
        assert room.status == "GAME_END"
        await room.close()

    asyncio.run(run())


def test_voluntary_autoplay_cancels_queued_bot_when_reclaimed():
    async def run():
        room = Room("r", "ABC123", "PRIVATE", RoomConfig(bot_delay=30), None)
        room.join(None, "host")
        await room.connect(0, Socket())
        await room.start()
        me = room.seats[room.seat_alias[0]]
        await room.handle(0, {"type": "AUTOPLAY", "payload": {"enabled": True}})
        assert me.taken_over and me.agent
        version = room.version
        await room.handle(0, {"type": "AUTOPLAY", "payload": {"enabled": False}})
        await room._auto_move(me.index, version, 0, False)
        assert not room.actions and not me.taken_over
        await room.close()

    asyncio.run(run())


def test_title_updates_only_own_seat_and_survives_snapshot() -> None:
    async def run() -> None:
        room, first, second = waiting_room()
        change = {"type": "SET_TITLE", "payload": {"seat": 1, "title": "一二三四五六七"}}
        await room.handle(0, change, first)
        assert second.messages[-1]["payload"]["seats"][0]["title"] == "一二三四五六"
        assert room.snapshot()["seats"][1]["title"] == ""
        assert room.snapshot()["seats"][0]["title"] == "一二三四五六"
        await room.handle(0, {"type": "SET_TITLE", "payload": {"title": ""}}, first)
        assert room.public()["seats"][0]["title"] == ""

    asyncio.run(run())
