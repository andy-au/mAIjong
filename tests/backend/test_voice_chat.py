"""Short voice clips are relayed to the room with server-side bounds."""

import asyncio
import base64

from backend.ws.hub import Room, RoomConfig, Seat


class Socket:
    def __init__(self):
        self.messages = []

    async def send_json(self, message):
        self.messages.append(message)


def test_voice_relay_and_validation():
    async def run():
        room = Room("r", "CODE", "PRIVATE", RoomConfig(), None)
        listeners = [Socket(), Socket()]
        for seat, socket in enumerate(listeners):
            room.seats[seat] = Seat(seat, name=str(seat), sockets=[socket])
        clip = base64.b64encode(b"voice clip").decode()
        await room.handle(0, {"type": "VOICE", "payload": {
            "data": clip, "mime": "audio/webm", "duration_ms": 900,
        }})
        assert all(socket.messages[-1] == {"type": "VOICE", "payload": {
            "seat": 0, "data": clip, "mime": "audio/webm", "duration_ms": 900,
        }} for socket in listeners)
        before = [len(socket.messages) for socket in listeners]
        for bad in (
            {"data": "@", "mime": "audio/webm", "duration_ms": 900},
            {"data": clip, "mime": "text/html", "duration_ms": 900},
            {"data": clip, "mime": "audio/webm", "duration_ms": 13000},
            {"data": "A" * 140001, "mime": "audio/webm", "duration_ms": 900},
        ):
            await room.handle(0, {"type": "VOICE", "payload": bad})
        assert [len(socket.messages) for socket in listeners] == before

    asyncio.run(run())
