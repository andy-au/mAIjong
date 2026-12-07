"""The hand inspector API: the web face of the engine's inspection core."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_a_hand_is_inspected(client: TestClient) -> None:
    r = client.post("/api/v1/inspect", json={"hand": "123m 456m 789m 123p 55p 99s"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["shanten"] == 0
    assert {w["tile"] for w in body["waits"]} == {17, 22}  # 9條 and 5筒


def test_melds_are_written_the_same_way_as_on_the_command_line(client: TestClient) -> None:
    r = client.post("/api/v1/inspect", json={"hand": "1m 3m 3m 3m 4m 4m 4m 5m 5m 5m 6m 6m 6m",
                                             "melds": "pon 1m"})
    assert r.status_code == 200, r.text
    body = r.json()
    # the pon holds three of the four 1m, so the wall has none left
    assert body["melds"] == 1
    assert body["shanten"] == 0
    assert {w["tile"] for w in body["waits"]} == {1}  # 2m


def test_the_profile_decides_the_tai(client: TestClient) -> None:
    hand = "東東東 南南南 西西西 北北北 中中中 發"
    standard = client.post("/api/v1/inspect", json={"hand": hand, "win": "發",
                                                     "profile": "taiwan-standard"}).json()
    compat = client.post("/api/v1/inspect", json={"hand": hand, "win": "發",
                                                  "profile": "maijong-compat"}).json()
    assert standard["win"]["tai"] > compat["win"]["tai"]
    assert any(i["id"] == "T23" for i in standard["win"]["items"])  # 字一色


def test_a_bad_hand_is_refused(client: TestClient) -> None:
    r = client.post("/api/v1/inspect", json={"hand": "123m"})
    assert r.status_code == 422
    r = client.post("/api/v1/inspect", json={"hand": "123m 456m", "profile": "nope"})
    assert r.status_code == 422


def test_the_profiles_are_listed(client: TestClient) -> None:
    r = client.get("/api/v1/inspect/profiles")
    assert r.status_code == 200
    names = {p["name"] for p in r.json()}
    assert {"taiwan-standard", "maijong-compat"} <= names
