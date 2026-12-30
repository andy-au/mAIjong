from __future__ import annotations

import csv
import io
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.params import Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.deps import OptionalUserDep, SessionDep
from backend.models import Game, User, new_id
from backend.models import Room as RoomRow
from backend.security import create_ws_token
from backend.ws.hub import Room, RoomConfig, RoomManager
from engine.profile import DEFAULT_PROFILE, ProfileError, get_profile

router = APIRouter(prefix="/rooms", tags=["rooms"])


def get_manager(request: Request) -> RoomManager:
    manager: RoomManager = request.app.state.rooms
    return manager


ManagerDep = Annotated[RoomManager, Depends(get_manager)]


def _no_bots() -> list[int | None]:
    return [None, None, None, None]


class ConfigIn(BaseModel):
    hand_size: Literal[13, 16] = 16
    hk_min_faan: int = Field(3, ge=1, le=13)
    hk_max_faan: int = Field(10, ge=1, le=13)
    hk_scoring: Literal["half", "full", "custom"] = "half"
    hk_min_points: int = Field(8, ge=1, le=1000000)
    hk_custom_points: tuple[int, ...] = ()
    hk_flowers: bool = True
    hk_closed_faan: bool = True
    hk_discard_mode: Literal["full", "half"] = "full"
    hk_bao: bool = True
    hk_bao_covers_discard: bool = False
    time_limit: float | None = Field(30, description="seconds per action; null = unlimited")
    rounds: int = Field(1, ge=1, le=4)
    base_points: int = Field(100, ge=0, le=1000000)
    tai_points: int = Field(50, ge=0, le=1000000)
    migi_rounds: int = Field(
        0, ge=0, le=2, description="0=off, 1=first circuit, 2=first two circuits"
    )
    ligu: bool = False
    tai_cap: int | None = Field(None, ge=1)
    # Modified in this fork: the room picks the rules profile (the tai table).
    profile: str = Field(DEFAULT_PROFILE, description="rules profile (tai table)")
    bot_levels: list[int | None] = Field(default_factory=lambda: _no_bots())
    bot_delay: float = Field(0.6, ge=0, le=5)
    next_hand_delay: float = Field(15.0, ge=0, le=30)
    quick_wait: float = Field(30.0, ge=0, le=120)
    public: bool = False
    tutor: bool = False

    def to_config(self) -> RoomConfig:
        if self.hk_max_faan < self.hk_min_faan:
            raise HTTPException(422, "maximum faan must be at least the minimum")
        if self.hk_scoring == "custom" and (
            len(self.hk_custom_points) != 13
            or any(not 1 <= points <= 1000000 for points in self.hk_custom_points)
        ):
            raise HTTPException(422, "custom scoring needs 13 positive point values")
        if self.hand_size == 13 and (self.migi_rounds or self.ligu):
            raise HTTPException(422, "MIGI and 嚦咕 are only available in 16-tile rooms")
        if len(self.bot_levels) != 4 or any(
            lvl is not None and not 1 <= lvl <= 5 for lvl in self.bot_levels
        ):
            raise HTTPException(422, "bot_levels must have 4 entries of null or 1-5")
        if self.time_limit is not None and self.time_limit < 1:
            raise HTTPException(422, "invalid time_limit")
        try:
            get_profile(self.profile)
        except ProfileError as exc:
            raise HTTPException(422, str(exc)) from None
        return RoomConfig(**self.model_dump())


class CreateIn(BaseModel):
    type: Literal["PRIVATE", "QUICK", "PRACTICE"] = "PRIVATE"
    config: ConfigIn = Field(default_factory=lambda: ConfigIn())


class JoinIn(BaseModel):
    seat: int | None = Field(None, ge=0, le=3)
    name: str | None = Field(None, max_length=30)
    hand_size: Literal[13, 16] = 16
    hk_min_faan: int = Field(3, ge=1, le=13)
    hk_max_faan: int = Field(10, ge=1, le=13)
    hk_scoring: Literal["half", "full", "custom"] = "half"
    hk_min_points: int = Field(8, ge=1, le=1000000)
    hk_custom_points: tuple[int, ...] = ()
    hk_flowers: bool = True
    hk_closed_faan: bool = True
    base_points: int = Field(100, ge=0, le=1000000)
    tai_points: int = Field(50, ge=0, le=1000000)
    migi_rounds: int = Field(0, ge=0, le=2)
    ligu: bool = False


class JoinOut(BaseModel):
    seat: int | None = None
    ws_token: str | None = None
    room: dict[str, Any]
    pending: bool = False
    request_id: str | None = None


def _display_name(user: User | None, name: str | None) -> str:
    if name and name.strip():
        return name.strip()
    if user is not None:
        return user.username
    return name or f"訪客{secrets.randbelow(10000):04d}"


def _room_or_404(manager: RoomManager, room_id: str) -> Room:
    room = manager.get(room_id)
    if room is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "room not found")
    return room


@router.post("/quick/join", response_model=JoinOut)
async def quick_join(body: JoinIn, user: OptionalUserDep, manager: ManagerDep) -> JoinOut:
    """Quick match: join a waiting room of players within ±200 rating, or open one; bots fill
    the empty seats after `quick_wait` seconds (SPEC 13 OQ-09)."""
    rating = float(user.elo_human) if user else 1500.0
    config = ConfigIn(**{key: getattr(body, key) for key in (
        "hand_size", "hk_min_faan", "hk_max_faan", "hk_scoring", "hk_min_points",
        "hk_custom_points", "hk_flowers", "hk_closed_faan",
        "base_points", "tai_points", "migi_rounds", "ligu"
    )}).to_config()
    room = manager.find_quick(rating, body.hand_size, config)
    created = room is None
    if room is None:
        room = manager.create(new_id(), "QUICK", config, None)
    out = _join(room, user, JoinIn(seat=None, name=body.name))
    room.quick_ratings.append(rating)
    if created:
        await manager.schedule_quick_start(room)
    elif all(s is not None for s in room.seats):
        await room.start()
    return out


@router.post("", status_code=status.HTTP_201_CREATED)
def create_room(body: CreateIn, db: SessionDep, user: OptionalUserDep,
                manager: ManagerDep) -> dict[str, Any]:
    cfg = body.config.to_config()
    room_id = new_id()
    room = manager.create(room_id, body.type, cfg, user.id if user else None)
    db.add(RoomRow(id=room_id, code=room.code, type=body.type,
                   config=body.config.model_dump(), created_by=user.id if user else None))
    db.commit()
    return {"room_id": room_id, "code": room.code, "room": room.public()}


@router.get("/{code}")
def get_room(code: str, manager: ManagerDep) -> dict[str, Any]:
    room = manager.get_by_code(code) or manager.get(code)
    if room is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "room not found")
    return room.public()


@router.get("/{code}/scores.csv")
def export_scores(code: str, db: SessionDep) -> Response:
    """One database-backed row per player and hand, suitable for importing elsewhere."""
    room = db.scalar(select(RoomRow).where(RoomRow.code == code.upper()))
    if room is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "room not found")
    games = db.scalars(select(Game).where(Game.room_id == room.id)
                       .order_by(Game.created_at, Game.id)).all()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("room_code", "hand", "round_wind", "dealer", "seat",
                     "player", "result", "winner", "before", "change", "after", "game_id"))
    for hand, game in enumerate(games, 1):
        result = game.result or {}
        changes = result.get("payments") or [0] * 4
        after = result.get("final_scores") or [0] * 4
        dealer = next((seat for seat, player in enumerate(game.seats)
                       if player and player.get("seat_wind") == 0), "")
        for seat in range(4):
            player = (game.seats[seat] if seat < len(game.seats) else None) or {}
            writer.writerow((room.code, hand, game.round_wind, dealer,
                             seat, player.get("name", ""), result.get("kind", ""),
                             result.get("winner", ""), after[seat] - changes[seat],
                             changes[seat], after[seat], game.id))
    return Response(
        "\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{room.code}-scores.csv"'},
    )


def _seat_token(room: Room, seat: int, user_id: str | None, name: str) -> str:
    # WebSocket connections resolve the original ticket index through seat_alias.
    ticket = room.seat_alias.index(seat)
    return create_ws_token(room.id, ticket, user_id, name, room.ticket_epoch[ticket])


def _join(room: Room, user: User | None, body: JoinIn) -> JoinOut:
    name = _display_name(user, body.name)
    try:
        seat = room.join(user.id if user else None, name, body.seat)
    except ValueError as e:
        if str(e) == "game already started":
            try:
                request_id = room.queue_join(user.id if user else None, name)
            except ValueError as queued:
                raise HTTPException(status.HTTP_409_CONFLICT, str(queued)) from queued
            request = room.pending_join(request_id)
            if request is not None and request.get("seat") is not None:
                assigned = int(request["seat"])
                token = _seat_token(room, assigned, request.get("user_id"), name)
                return JoinOut(seat=assigned, ws_token=token, room=room.public(),
                               request_id=request_id)
            return JoinOut(room=room.public(), pending=True, request_id=request_id)
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    token = _seat_token(room, seat, user.id if user else None, name)
    return JoinOut(seat=seat, ws_token=token, room=room.public())


@router.post("/{room_id}/join", response_model=JoinOut)
async def join_room(room_id: str, body: JoinIn, user: OptionalUserDep,
              manager: ManagerDep) -> JoinOut:
    room = _room_or_404(manager, room_id)
    async with room.lock:
        result = _join(room, user, body)
        if result.request_id and not result.pending:
            await room._broadcast("ROOM_STATE", room.public())
            await room._broadcast("RESULT_CONFIRMATIONS", room._result_wait())
        return result


@router.get("/{room_id}/join-status/{request_id}", response_model=JoinOut)
async def join_status(room_id: str, request_id: str, user: OptionalUserDep,
                manager: ManagerDep) -> JoinOut:
    room = _room_or_404(manager, room_id)
    async with room.lock:
        request = room.pending_join(request_id)
        if request is None or (user is not None and request.get("user_id") not in (None, user.id)):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "join request not found")
        seat = request.get("seat")
        if seat is None:
            return JoinOut(room=room.public(), pending=True, request_id=request_id)
        token = _seat_token(room, int(seat), request.get("user_id"), request["name"])
        return JoinOut(seat=int(seat), ws_token=token, room=room.public(), request_id=request_id)


@router.post("/{room_id}/start")
async def start_room(room_id: str, user: OptionalUserDep, manager: ManagerDep
                     ) -> dict[str, Any]:
    room = _room_or_404(manager, room_id)
    if room.host_id is not None and (user is None or user.id != room.host_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only the host can start")
    try:
        await room.start()
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    return room.public()
