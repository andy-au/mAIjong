"""Custom table options survive room creation and reach the hand engine."""

import asyncio
import csv
import io

import pytest

from backend import db as dbmod
from backend.models import Game
from backend.routers.rooms import ConfigIn
from backend.ws.hub import Room, RoomConfig, RoomManager


def test_custom_table_options_reach_the_match_and_public_room() -> None:
    async def run() -> None:
        config = ConfigIn(
            base_points=200, tai_points=30, migi_rounds=2, ligu=True,
            bot_levels=[None, 1, 1, 1], bot_delay=5,
        ).to_config()
        room = Room("r1", "ABC123", "PRIVATE", config, None)
        room.join(None, "Player", 0)
        assert room.public()["config"]["migi_rounds"] == 2
        assert room.public()["config"]["ligu"] is True
        await room.start()
        assert room.match is not None and room.game is not None
        assert room.match.rules.base_points == 200
        assert room.game.rules.tai_points == 30
        assert room.game.rules.migi_rounds == 2
        assert room.game.rules.ligu is True
        await room.close()

    asyncio.run(run())


def test_private_room_allows_guest_name_and_exports_database_scores(client) -> None:
    created = client.post("/api/v1/rooms", json={"type": "PRIVATE"}).json()
    room_id, code = created["room_id"], created["code"]
    joined = client.post(f"/api/v1/rooms/{room_id}/join",
                         json={"name": "阿明"}).json()
    assert joined["room"]["seats"][0]["name"] == "阿明"
    with dbmod.session_factory()() as db:
        db.add(Game(room_id=room_id, round_wind=0, dealer_seq=0, seed="1",
                    seats=[{"name": name, "seat_wind": i} for i, name in
                           enumerate(["阿明", "阿美", "阿強", "阿蘭"])],
                    result={"kind": "HU", "winner": 0, "payments": [300, -100, -100, -100],
                            "final_scores": [300, -100, -100, -100]}))
        db.commit()
    response = client.get(f"/api/v1/rooms/{code}/scores.csv")
    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == 4
    assert rows[0]["player"] == "阿明" and rows[0]["change"] == "300"
    assert rows[0]["before"] == "0" and rows[0]["after"] == "300"


def test_signed_in_player_can_choose_table_name(client) -> None:
    from tests.backend.conftest import auth, register

    token, _ = register(client, "accountname")
    room = client.post("/api/v1/rooms", json={"type": "PRIVATE"},
                       headers=auth(token)).json()
    joined = client.post(f"/api/v1/rooms/{room['room_id']}/join",
                         json={"name": "牌桌暱稱"}, headers=auth(token)).json()
    assert joined["room"]["seats"][0]["name"] == "牌桌暱稱"


def test_hong_kong_room_config_and_quick_match_isolation() -> None:
    hk = ConfigIn(hand_size=13, bot_levels=[None, None, 3, 3]).to_config()
    manager = RoomManager()
    room_13 = manager.create("hk", "QUICK", hk, None)
    room_13.join(None, "A", 0)
    room_13.quick_ratings.append(1500)
    room_16 = manager.create("tw", "QUICK", RoomConfig(), None)
    room_16.join(None, "B", 0)
    room_16.quick_ratings.append(1500)
    assert manager.find_quick(1500, 13) is room_13
    assert manager.find_quick(1500, 16) is room_16
    assert room_13.public()["config"]["hand_size"] == 13

    async def run() -> None:
        await room_13.start()
        assert room_13.game is not None and room_13.game.rules.hand_size == 13
        assert sorted(len(h) for h in room_13.game.hands) == [13, 13, 13, 14]
        await room_13.close()

    asyncio.run(run())


def test_quick_join_api_keeps_variants_separate(client) -> None:
    hk = client.post("/api/v1/rooms/quick/join",
                     json={"name": "HK", "hand_size": 13})
    tw = client.post("/api/v1/rooms/quick/join",
                     json={"name": "TW", "hand_size": 16})
    assert hk.status_code == tw.status_code == 200
    assert hk.json()["room"]["config"]["hand_size"] == 13
    assert tw.json()["room"]["config"]["hand_size"] == 16
    assert hk.json()["room"]["room_id"] != tw.json()["room"]["room_id"]


def test_taiwan_quick_join_preserves_settings_and_separates_rooms(client) -> None:
    settings = {"hand_size": 16, "base_points": 200, "tai_points": 30,
                "migi_rounds": 2, "ligu": True}
    first = client.post("/api/v1/rooms/quick/join", json={"name": "A", **settings})
    second = client.post("/api/v1/rooms/quick/join", json={"name": "B", **settings})
    different = client.post("/api/v1/rooms/quick/join",
                            json={"name": "C", **settings, "ligu": False})
    assert first.status_code == second.status_code == different.status_code == 200
    assert first.json()["room"]["config"]["migi_rounds"] == 2
    assert first.json()["room"]["config"]["ligu"] is True
    assert first.json()["room"]["config"]["base_points"] == 200
    assert first.json()["room"]["config"]["tai_points"] == 30
    assert first.json()["room"]["room_id"] == second.json()["room"]["room_id"]
    assert first.json()["room"]["room_id"] != different.json()["room"]["room_id"]


def test_hong_kong_options_reach_match_and_isolate_quick_rooms() -> None:
    settings = dict(hand_size=13, hk_min_faan=4, hk_max_faan=8,
                    hk_scoring="full", hk_min_points=12,
                    hk_flowers=False, hk_closed_faan=False)
    config = ConfigIn(**settings).to_config()
    manager = RoomManager()
    room = manager.create("hk-options", "QUICK", config, None)
    room.join(None, "A", 0)
    room.quick_ratings.append(1500)
    assert manager.find_quick(1500, 13, config) is room
    assert manager.find_quick(1500, 13, RoomConfig(hand_size=13)) is None
    assert room.public()["config"]["hk_flowers"] is False

    async def run() -> None:
        await room.start()
        assert room.game is not None
        assert room.game.rules.hk_min_faan == 4
        assert room.game.rules.hk_max_faan == 8
        assert room.game.rules.hk_scoring == "full"
        assert not any(room.game.flowers)
        await room.close()

    asyncio.run(run())


def test_hong_kong_option_validation() -> None:
    with pytest.raises(Exception, match="maximum faan"):
        ConfigIn(hand_size=13, hk_min_faan=8, hk_max_faan=7).to_config()
    with pytest.raises(Exception, match="13 positive"):
        ConfigIn(hand_size=13, hk_scoring="custom").to_config()


def test_custom_hong_kong_settings_survive_rest_and_quick_api(client) -> None:
    settings = {
        "hand_size": 13, "hk_min_faan": 2, "hk_max_faan": 7,
        "hk_scoring": "custom", "hk_custom_points": [n * 5 for n in range(1, 14)],
        "hk_flowers": False, "hk_closed_faan": False,
    }
    created = client.post("/api/v1/rooms", json={"type": "PRIVATE", "config": settings})
    assert created.status_code == 201, created.text
    config = created.json()["room"]["config"]
    assert all(config[key] == value for key, value in settings.items())

    first = client.post("/api/v1/rooms/quick/join", json={"name": "A", **settings})
    second = client.post("/api/v1/rooms/quick/join", json={"name": "B", **settings})
    different = client.post("/api/v1/rooms/quick/join",
                            json={"name": "C", **{**settings, "hk_flowers": True}})
    assert first.status_code == second.status_code == different.status_code == 200
    assert first.json()["room"]["room_id"] == second.json()["room"]["room_id"]
    assert first.json()["room"]["room_id"] != different.json()["room"]["room_id"]
