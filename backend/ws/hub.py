"""In-process room runtime: seats, match flow, bots, timers and broadcasting.

Each room owns an asyncio lock; every state change happens under it. Scheduled bot
moves and turn timers carry the state version they were created for and do nothing
if the game moved on in the meantime.

A Redis-backed implementation can replace RoomManager for multi-instance deployments;
the WebSocket layer only depends on the methods used here.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import dataclasses
import logging
import random
import secrets
import string
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from ai.agents import LEVEL_NAMES, Agent, RuleAgent, create_agent
from ai.explainability.candidate_scorer import score_all_discards
from backend.config import get_settings
from backend.hints.llm_provider import describe_discard, get_provider
from backend.metrics import METRICS
from backend.security_middleware import clean_text
from backend.ws.store import DatabaseStore, NullStore, RoomStore
from backend.ws.view import (
    discard_waits,
    draw_summary,
    legal_actions_payload,
    masked_state,
    visible_event,
)
from engine.actions import Action, ActionType, decode_action, encode_action
from engine.game import (
    GameState,
    IllegalAction,
    Phase,
    acting_players,
    apply_action,
    declare_bao,
    get_legal_actions,
)
from engine.match import MatchState, finish_hand, new_match, ranks, start_hand
from engine.profile import DEFAULT_PROFILE
from engine.score import ScoringRules
from engine.wall import opening_roll

log = logging.getLogger("maijong.hub")

HINT_COOLDOWN = 5.0
HINT_LIMIT_RANKED = 3
QUICK_RATING_RANGE = 200.0  # SPEC 13 OQ-09: quick match pairs within ±200 before bots fill


class Socket(Protocol):
    async def send_json(self, data: Any) -> None: ...


@dataclass
class RoomConfig:
    hand_size: int = 16
    hk_min_faan: int = 3
    hk_max_faan: int = 10
    hk_scoring: str = "half"
    hk_min_points: int = 8
    hk_custom_points: tuple[int, ...] = ()
    hk_flowers: bool = True
    hk_closed_faan: bool = True
    # "full" 全銃 / "half" 半銃, and 包牌責任 (see engine.hk_score)
    hk_discard_mode: str = "full"
    hk_bao: bool = True
    hk_bao_covers_discard: bool = False
    time_limit: float | None = 30.0
    rounds: int = 1
    base_points: int = 100
    tai_points: int = 50
    migi_rounds: int = 0
    ligu: bool = False
    tai_cap: int | None = None
    # Modified in this fork: name of the rules profile that prices the hand
    # (see engine/profile.py) — the tai table is a per-room choice.
    profile: str = DEFAULT_PROFILE
    bot_levels: list[int | None] = field(default_factory=lambda: [None, None, None, None])
    bot_delay: float = 0.6
    next_hand_delay: float = 15.0
    quick_wait: float = 30.0
    public: bool = False
    tutor: bool = False  # guided game: coach notes after every discard


@dataclass
class Seat:
    index: int
    user_id: str | None = None
    name: str = ""
    bot_level: int | None = None  # set for bot seats
    agent: Agent | None = None
    agent_id: str | None = None  # a stored (community or house) agent seated here
    sockets: list[Socket] = field(default_factory=list)
    disconnected_at: float | None = None
    taken_over: bool = False  # bot temporarily plays for a disconnected human
    extension_used: bool = False
    hints_used: int = 0
    last_hint_at: float = 0.0
    title: str = ""
    player_tag: str = field(default_factory=lambda: secrets.token_hex(6))

    @property
    def is_bot(self) -> bool:
        return self.bot_level is not None

    @property
    def bot_controlled(self) -> bool:
        return self.is_bot or self.taken_over

    def public(self) -> dict[str, Any]:
        return {
            "seat": self.index, "name": self.name, "title": self.title, "is_bot": self.is_bot,
            "bot_level": self.bot_level, "connected": bool(self.sockets) or self.is_bot,
            "taken_over": self.taken_over, "user_id": self.user_id, "agent_id": self.agent_id,
        }


SaveHook = Any  # callable(room, game_state) -> None, run in a worker thread


class Room:
    def __init__(self, room_id: str, code: str, kind: str, config: RoomConfig,
                 host_id: str | None, save_hook: SaveHook | None = None,
                 progress_hook: Any = None) -> None:
        self.id = room_id
        self.code = code
        self.kind = kind
        self.config = config
        self.host_id = host_id
        self.host_seat: int | None = None
        self.status = "WAITING"
        self.seats: list[Seat | None] = [None] * 4
        # WS tickets retain their original seat; this maps it to the current drawn seat.
        self.seat_alias = [0, 1, 2, 3]
        self.ticket_epoch = [0] * 4
        self.paused = False
        self.pause_left: float | None = None
        self.disbanded = False
        self.match: MatchState | None = None
        self.game: GameState | None = None
        self.version = 0
        self.lock = asyncio.Lock()
        self.spectators: list[Socket] = []
        self.save_hook = save_hook
        self.progress_hook = progress_hook  # (room, game, final_scores) -> {seat: events}
        self.rng = random.Random()
        self.tasks: set[asyncio.Task[Any]] = set()
        self.deadline: float | None = None
        self.decisions: dict[int, dict[str, Any]] = {}
        self.actions: list[list[int]] = []  # [seat, action_id] for exact replay
        self.arena_agents: dict[int, str] = {}  # seat → agents.id (ARENA rooms)
        self.scenario: dict[str, int] | None = None  # practice: start from (seed, step)
        self.fill_at: float | None = None  # quick match: when bots take the empty seats
        self.scenario_info: dict[str, str] | None = None  # practice: the question shown
        self.scenario_judged = False  # the player's first move is the one that gets marked
        self.match_end_hook: Any = None
        self.store: RoomStore = NullStore()
        self.hand_seed: int | None = None  # seed of the current hand (for recovery)
        self.hand_started_at: float | None = None  # wall clock, for games.result duration_s
        self.result_confirmed: set[int] = set()
        self.result_deadline: float | None = None
        self.renewal_open = False
        self.score_history: list[dict[str, Any]] = []
        self.round_result: tuple[str, dict[str, Any]] | None = None
        self.quick_ratings: list[float] = []  # ratings of people who joined a quick match
        # 包牌責任 declarations of the current hand: (covering player, covered player)
        self.bao_decls: list[tuple[int, int]] = []
        # New players may queue while a hand is in progress.  They are admitted
        # at the next result screen by replacing an actual bot seat.
        self.ended_view: dict[str, Any] | None = None
        self.pending_joins: list[dict[str, Any]] = []
        self._dirty = False
        self._writer_task: asyncio.Task[None] | None = None
        for i, lvl in enumerate(config.bot_levels):
            if lvl is not None:
                self.seats[i] = Seat(i, name=bot_name(i, lvl), bot_level=lvl,
                                     agent=create_agent(lvl, hand_size=config.hand_size))

    # ------------------------------------------------------------ seating
    def attach_agent(self, seat: int, agent_row: Any) -> None:
        """Seat a stored agent (house bot or sandboxed submission)."""
        from backend.arena import agent_for_room

        self.seats[seat] = Seat(seat, name=agent_row.name, bot_level=3,
                                agent=agent_for_room(agent_row), agent_id=agent_row.id)
        self.config.bot_levels[seat] = 3

    def seat_of(self, user_id: str | None) -> int | None:
        for s in self.seats:
            if s and user_id and s.user_id == user_id:
                return s.index
        return None

    def join(self, user_id: str | None, name: str, seat: int | None = None) -> int:
        existing = self.seat_of(user_id)
        if existing is not None:
            return existing
        if self.status != "WAITING":
            raise ValueError("game already started")
        free = [i for i in range(4) if self.seats[i] is None]
        if seat is not None:
            if seat not in free:
                raise ValueError("seat taken")
            idx = seat
        elif free:
            idx = free[0]
        else:
            raise ValueError("room full")
        self.seats[idx] = Seat(idx, user_id=user_id, name=name)
        if (self.kind == "PRIVATE" and self.host_seat is None
                and (self.host_id is None or self.host_id == user_id)):
            self.host_seat = idx
        self._persist()
        return idx

    def _prune_waiters(self) -> None:
        # Waiting clients poll every two seconds. Drop abandoned requests before
        # reserving any AI seats, allowing for brief network interruptions.
        cutoff = time.monotonic() - 30
        self.pending_joins = [r for r in self.pending_joins
                              if r["seat"] is not None or r["seen"] >= cutoff]

    def queue_join(self, user_id: str | None, name: str) -> str:
        if self.status not in ("IN_GAME", "ROUND_END"):
            raise ValueError("game already finished")
        self._prune_waiters()
        for request in self.pending_joins:
            if user_id is not None and request.get("user_id") == user_id:
                return str(request["id"])
        waiting = sum(r["seat"] is None for r in self.pending_joins)
        if self.kind != "PRIVATE" or waiting >= sum(1 for st in self.seats if st and st.is_bot):
            raise ValueError("no bot available")
        request_id = secrets.token_urlsafe(18)
        self.pending_joins.append({"id": request_id, "user_id": user_id, "name": name,
                                   "seat": None, "seen": time.monotonic()})
        if self.status == "ROUND_END":
            self.admit_pending()
        return request_id

    def pending_join(self, request_id: str) -> dict[str, Any] | None:
        for request in self.pending_joins:
            if request["id"] == request_id:
                request["seen"] = time.monotonic()
                return request
        return None

    def admit_pending(self) -> bool:
        self._prune_waiters()
        changed = False
        for request in self.pending_joins:
            if request["seat"] is not None:
                continue
            bot_seat = next((i for i, st in enumerate(self.seats)
                             if st is not None and st.is_bot), None)
            if bot_seat is None:
                break
            old = self.seats[bot_seat]
            if old is not None and old.agent is not None:
                closer = getattr(old.agent, "close", None)
                if callable(closer):
                    closer()
            newcomer = Seat(bot_seat, user_id=request["user_id"], name=request["name"])
            self.seats[bot_seat] = newcomer
            self.config.bot_levels[bot_seat] = None
            self.result_confirmed.discard(bot_seat)
            request["seat"] = bot_seat
            # A browser closed between admission and its next poll must not
            # leave the table waiting forever for an unconnected human.
            since = time.time()
            newcomer.disconnected_at = since
            self._spawn(self._takeover_after_grace(bot_seat, since))
            changed = True
        if changed:
            self._persist()
        return changed

    def public(self) -> dict[str, Any]:
        cfg = self.config
        return {
            "room_id": self.id, "code": self.code, "type": self.kind, "status": self.status,
            "host_id": self.host_id, "paused": self.paused, "disbanded": self.disbanded,
            "host_seat": self.host_seat,
            "seats": [s.public() if s else None for s in self.seats],
            "scenario": self.scenario_info,
            # seconds until bots fill a waiting quick match (relative: clocks differ)
            "fill_in": (max(0.0, round(self.fill_at - time.time(), 1))
                        if self.fill_at is not None and self.status == "WAITING" else None),
            "config": {
                "time_limit": cfg.time_limit, "rounds": cfg.rounds,
                "hand_size": cfg.hand_size,
                "hk_min_faan": cfg.hk_min_faan, "hk_max_faan": cfg.hk_max_faan,
                "hk_scoring": cfg.hk_scoring, "hk_min_points": cfg.hk_min_points,
                "hk_custom_points": list(cfg.hk_custom_points),
                "hk_flowers": cfg.hk_flowers, "hk_closed_faan": cfg.hk_closed_faan,
                "hk_discard_mode": cfg.hk_discard_mode, "hk_bao": cfg.hk_bao,
                "hk_bao_covers_discard": cfg.hk_bao_covers_discard,
                "base_points": cfg.base_points, "tai_points": cfg.tai_points,
                "migi_rounds": cfg.migi_rounds, "ligu": cfg.ligu,
                "tai_cap": cfg.tai_cap, "profile": cfg.profile,
                "bot_levels": cfg.bot_levels,
            },
            "match": None if self.match is None else {
                "first_dealer": self.match.first_dealer,
                "dealer": self.match.dealer, "dealer_streak": self.match.dealer_streak,
                "round_wind": self.match.round_wind, "hands_played": self.match.hands_played,
                "scores": self.match.scores, "finished": self.match.finished,
                "history": self.score_history,
            },
        }

    # ------------------------------------------------------------ connections
    async def connect(self, seat: int | None, ws: Socket, epoch: int = 0) -> bool:
        async with self.lock:
            if self.disbanded or (seat is not None and epoch != self.ticket_epoch[seat]):
                return False
            if seat is not None:
                seat = self.seat_alias[seat]
            if seat is None:
                self.spectators.append(ws)
            else:
                st = self.seats[seat]
                assert st is not None
                newly_online = not st.sockets
                st.sockets.append(ws)
                first_join = any(r["seat"] == seat for r in self.pending_joins)
                self.pending_joins = [r for r in self.pending_joins if r["seat"] != seat]
                since = st.disconnected_at
                reconnect = since is not None and not first_join
                window = get_settings().reconnect_window_sec
                if since is not None and st.taken_over and time.time() - since <= window:
                    st.taken_over = False
                    if self.status == "IN_GAME":
                        self.version += 1
                        self._schedule_actors()
                    if self.status == "ROUND_END":
                        self.result_confirmed.discard(seat)
                        await self._broadcast("RESULT_CONFIRMATIONS", self._result_wait())
                st.disconnected_at = None
                await self._send(ws, "JOINED", {"seat": seat, "room_code": self.code,
                                                "room": self.public()})
                if newly_online:
                    for peer, _ in self._audience():
                        if peer is not ws:
                            await self._send(peer, "ROOM_STATE", self.public())
                if reconnect:
                    await self._broadcast("PLAYER_RECONNECTED", {"seat": seat})
            await self._sync_one(seat, ws)
            return True

    async def disconnect(self, seat: int | None, ws: Socket) -> None:
        async with self.lock:
            if seat is not None:
                seat = self.seat_alias[seat]
            if seat is None:
                with contextlib.suppress(ValueError):
                    self.spectators.remove(ws)
                return
            st = self.seats[seat]
            if st is None or ws not in st.sockets:
                return
            st.sockets.remove(ws)
            if st.sockets or st.is_bot:
                return
            if self.paused and seat == self.host_seat:
                await self._pause(False)
            st.disconnected_at = time.time()
            # the others can show how long until an AI plays this seat (none before the start)
            grace = (get_settings().grace_period_sec
                     if self.status in ("IN_GAME", "ROUND_END") else None)
            await self._broadcast("PLAYER_DISCONNECTED", {"seat": seat, "grace": grace})
            if self.status in ("IN_GAME", "ROUND_END"):
                self._spawn(self._takeover_after_grace(seat, st.disconnected_at))

    async def _takeover_after_grace(self, seat: int, since: float) -> None:
        await asyncio.sleep(get_settings().grace_period_sec)
        async with self.lock:
            st = self.seats[seat]
            if st is None or st.disconnected_at != since \
                    or self.status not in ("IN_GAME", "ROUND_END"):
                return
            st.taken_over = True
            if st.agent is None:
                st.agent = create_agent(get_settings().default_bot_level,
                                        hand_size=self.config.hand_size)
            await self._broadcast("SEAT_BOT_FILL", {"seat": seat,
                                                    "level": get_settings().default_bot_level})
            if self.status == "ROUND_END":
                self.result_confirmed.add(seat)
                await self._broadcast("RESULT_CONFIRMATIONS", self._result_wait())
                if (self.match is not None and (not self.match.finished or self.renewal_open)
                        and self._required_confirmations() <= self.result_confirmed):
                    await self._advance_hand_locked()
            else:
                self._schedule_actors()

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        async with self.lock:
            await self._start_locked()

    async def _start_locked(self) -> None:
        if self.status != "WAITING":
            raise ValueError("already started")
        for i in range(4):
            if self.seats[i] is None:
                lvl = get_settings().default_bot_level
                self.seats[i] = Seat(i, name=bot_name(i, lvl), bot_level=lvl,
                                     agent=create_agent(lvl, hand_size=self.config.hand_size))
                self.config.bot_levels[i] = lvl
                await self._broadcast("SEAT_BOT_FILL", {"seat": i, "level": lvl})
        first_dealer = self.rng.randrange(4)
        if self.kind == "PRIVATE":
            await self._draw_seats_locked(first_dealer)
        cfg = self.config
        self.match = new_match(
            first_dealer=first_dealer, rounds=cfg.rounds,
            rules=ScoringRules(
                base_points=cfg.base_points, tai_points=cfg.tai_points,
                tai_cap=cfg.tai_cap, profile=cfg.profile,
                migi_rounds=cfg.migi_rounds, ligu=cfg.ligu,
                hand_size=cfg.hand_size,
                hk_min_faan=cfg.hk_min_faan, hk_max_faan=cfg.hk_max_faan,
                hk_scoring=cfg.hk_scoring, hk_min_points=cfg.hk_min_points,
                hk_custom_points=cfg.hk_custom_points,
                hk_flowers=cfg.hk_flowers, hk_closed_faan=cfg.hk_closed_faan,
                hk_discard_mode=cfg.hk_discard_mode, hk_bao=cfg.hk_bao,
                hk_bao_covers_discard=cfg.hk_bao_covers_discard,
            ),
        )
        self.status = "IN_GAME"
        await self._broadcast("ROOM_STATE", self.public())
        await self._broadcast("GAME_START", {
            "seats": [s.public() for s in self.seats if s],
            "dealer": self.match.dealer, "round_wind": self.match.round_wind,
        })
        await self._new_hand()

    async def _new_hand(self) -> None:
        assert self.match is not None
        self.bao_decls.clear()
        self.result_confirmed.clear()
        self.result_deadline = None
        self.renewal_open = False
        self.round_result = None
        self.ended_view = None
        if self.scenario is not None and self.match.hands_played == 0:
            from ai.explainability.analysis import _replay_to

            # practice scenario: play on from a recorded self-play position (one hand only)
            self.game = _replay_to(self.scenario["seed"], self.scenario["step"], self.match.rules)
            self.match.dealer = self.game.dealer
        else:
            self.hand_seed = self.rng.randrange(2**62)
            self.game = start_hand(self.match, seed=self.hand_seed)
        self.decisions = {}
        self.actions = []
        self.hand_started_at = time.time()
        self.version += 1
        wall_total = (136 if self.match.rules.hand_size == 13
                      and not self.match.rules.hk_flowers else 144)
        dice, break_seat, break_stack = opening_roll(self.game.seed, self.game.dealer, wall_total)
        for seat in range(4):
            await self._send_seat(seat, "DEAL", {
                "hand": list(self.game.hands[seat]), "flowers": list(self.game.flowers[seat]),
                "dice": list(dice), "break_seat": break_seat, "break_stack": break_stack,
                "wall_total": wall_total,
            })
        await self._after_change([])

    async def _pause(self, paused: bool) -> None:
        if self.paused == paused or self.status != "IN_GAME":
            return
        self.version += 1  # invalidate outstanding bot and timeout tasks
        self.paused = paused
        if paused:
            self.pause_left = max(0, self.deadline - time.time()) if self.deadline else None
            self.deadline = None
        else:
            if self.pause_left is not None:
                self.deadline = time.time() + self.pause_left
            self._schedule_actors()
        await self._broadcast("ROOM_STATE", self.public())
        if not paused and self.game:
            for p in acting_players(self.game):
                if (player := self.seats[p]) and not player.bot_controlled:
                    await self._send_seat(p, "ACTION_REQUEST", self._request(p))

    async def _host_control(self, seat: int, payload: dict[str, Any]) -> None:
        if self.kind != "PRIVATE" or seat != self.host_seat or self.status == "GAME_END":
            return
        op = payload.get("op")
        if op in ("pause", "resume"):
            await self._pause(op == "pause")
            return
        if op == "close":
            self.version += 1
            self.disbanded = True
            self.status = "GAME_END"
            self.paused = False
            self.pending_joins.clear()
            self.deadline = None
            self._close_agents()
            self._persist()
            await self._broadcast("ROOM_STATE", self.public())
            return
        if self.status not in ("WAITING", "ROUND_END"):
            return
        target = payload.get("seat")
        if type(target) is not int or not 0 <= target < 4 or target == seat:
            return
        old = self.seats[target]
        level = payload.get("level")
        if op == "remove":
            if not old or old.is_bot:
                return
            self.ticket_epoch[self.seat_alias.index(target)] += 1
            self.pending_joins = [r for r in self.pending_joins if r["seat"] != target]
            level = None if self.status == "WAITING" else get_settings().default_bot_level
        elif op == "bot":
            if old and not old.is_bot:
                return
            if not (level is None and self.status == "WAITING") and (
                    type(level) is not int or level not in LEVEL_NAMES):
                return
        else:
            return
        if old:
            closer = getattr(old.agent, "close", None)
            if callable(closer):
                closer()
        self.config.bot_levels[target] = level
        self.seats[target] = None if level is None else Seat(
            target, name=bot_name(target, level), bot_level=level,
            agent=create_agent(level, hand_size=self.config.hand_size))
        if old and not old.is_bot:
            for socket in old.sockets:
                await self._send(socket, "REMOVED", {})
        self._persist()
        await self._broadcast("ROOM_STATE", self.public())
        if self.status == "ROUND_END":
            self.result_confirmed.discard(target)
            await self._broadcast("RESULT_CONFIRMATIONS", self._result_wait())
            if (self.match and (not self.match.finished or self.renewal_open)
                    and self._required_confirmations() <= self.result_confirmed):
                await self._advance_hand_locked()

    async def handle(self, seat: int, msg: dict[str, Any], source: Socket | None = None) -> None:
        ticket = seat
        seat = self.seat_alias[ticket]
        owner = self.seats[seat]
        if self.disbanded or (source and (not owner or source not in owner.sockets)):
            return
        kind = msg.get("type")
        payload = msg.get("payload")
        if not isinstance(payload, dict):  # e.g. a bare string: treat as no payload
            payload = {}
        if kind == "PING":
            await self._send_seat(seat, "PONG", {})
            return
        if kind == "JOIN":  # the seat comes from the ws token; answer the handshake again
            await self._send_seat(seat, "JOINED", {"seat": seat, "room_code": self.code,
                                                   "room": self.public()})
            return
        async with self.lock:
            seat = self.seat_alias[ticket]
            current = self.seats[seat]
            if self.disbanded or (source and (not current or source not in current.sockets)):
                return
            if kind == "SET_TITLE" and self.kind == "PRIVATE" and current and not current.is_bot:
                raw = payload.get("title")
                if isinstance(raw, str):
                    title = clean_text(raw, limit=6)
                    if title != current.title:
                        current.title = title
                        self._persist()
                        await self._broadcast("ROOM_STATE", self.public())
                return
            if (kind == "AUTOPLAY" and self.kind == "PRIVATE" and current
                    and not current.is_bot and self.status == "IN_GAME" and not self.paused):
                enabled = payload.get("enabled")
                if type(enabled) is not bool or current.taken_over == enabled:
                    return
                current.taken_over = enabled
                if enabled and current.agent is None:
                    current.agent = create_agent(get_settings().default_bot_level,
                                                 hand_size=self.config.hand_size)
                self.version += 1
                self._schedule_actors()
                await self._broadcast("ROOM_STATE", self.public())
                if not enabled and self.game and seat in acting_players(self.game):
                    await self._send_seat(seat, "ACTION_REQUEST", self._request(seat))
                return
            if current and current.taken_over and kind in ("ACTION", "BAO", "EXTEND_TIME"):
                return
            if kind == "HOST_CONTROL":
                await self._host_control(seat, payload)
                return
            if self.paused and kind in ("ACTION", "EXTEND_TIME", "BAO", "HINT_REQUEST"):
                return
            if kind == "CHAT":
                text = clean_text(str(payload.get("message", "")))
                if text:
                    await self._broadcast("CHAT", {"seat": seat, "message": text})
            elif kind == "RTC":
                target, signal = payload.get("to"), payload.get("kind")
                sdp = payload.get("sdp")
                if (type(target) is int and 0 <= target < 4 and target != seat
                        and signal in ("hello", "ready", "offer", "answer")
                        and (sdp is None or isinstance(sdp, str) and len(sdp) <= 32000)):
                    await self._send_seat(target, "RTC", {"seat": seat, "kind": signal, "sdp": sdp})
            elif kind in ("VOICE_MUTE", "VOICE_UNMUTE"):
                for target in range(4):
                    await self._send_seat(target, kind, {"seat": seat})
            elif kind == "VOICE":
                data = payload.get("data")
                mime = payload.get("mime")
                duration = payload.get("duration_ms")
                if (mime in {"audio/webm", "audio/mp4", "audio/ogg", "audio/wav"}
                        and isinstance(data, str) and len(data) <= 140000
                        and isinstance(duration, int) and 0 < duration <= 12000):
                    try:
                        decoded = base64.b64decode(data, validate=True)
                    except (ValueError, binascii.Error):
                        decoded = b""
                    if 0 < len(decoded) <= 100000:
                        direct = payload.get("direct")
                        for target in range(4):
                            if isinstance(direct, list) and (target == seat or target in direct):
                                continue
                            await self._send_seat(target, "VOICE", {"seat": seat, "data": data,
                                                                   "mime": mime,
                                                                   "duration_ms": duration})
            elif kind == "ACTION":
                await self._human_action(seat, payload)
            elif kind == "EXTEND_TIME":
                st = self.seats[seat]
                if st and not st.extension_used and self.deadline is not None:
                    st.extension_used = True
                    self.deadline += 15
                    self._schedule_actors()
                    await self._send_seat(seat, "ACTION_REQUEST", self._request(seat))
            elif kind == "READY":
                await self._sync_one(seat, None)
            elif kind == "CONFIRM_RESULT":
                seat_state = self.seats[seat]
                if self.status == "ROUND_END" and seat_state is not None \
                        and not seat_state.is_bot \
                        and (not self.match or not self.match.finished or self.renewal_open):
                    if seat not in self.result_confirmed:
                        self.result_confirmed.add(seat)
                        self._persist()
                        await self._broadcast("RESULT_CONFIRMATIONS", self._result_wait())
                    if self._required_confirmations() <= self.result_confirmed:
                        await self._advance_hand_locked()
            elif kind == "REMATCH":
                if (self.kind == "PRIVATE" and self.status == "ROUND_END"
                        and self.match is not None and self.match.finished
                        and seat == self.host_seat and not self.renewal_open):
                    self.renewal_open = True
                    self.result_confirmed.add(seat)
                    self._persist()
                    await self._broadcast("RESULT_CONFIRMATIONS", self._result_wait())
                    if self._required_confirmations() <= self.result_confirmed:
                        await self._advance_hand_locked()
            elif kind == "BAO":
                await self._bao(seat, payload)
            elif kind == "HINT_REQUEST":
                await self._hint(seat)
            else:
                await self._error(seat, "UNKNOWN_MESSAGE", f"unknown type {kind!r}")

    @property
    def ranked(self) -> bool:
        return self.kind in ("QUICK", "ARENA")

    async def _hint(self, seat: int) -> None:
        st = self.seats[seat]
        g = self.game
        if st is None or g is None or g.phase is not Phase.DISCARD or g.turn != seat:
            await self._error(seat, "HINT_UNAVAILABLE", "只有輪到你打牌時可以使用提示")
            return
        now = time.time()
        if now - st.last_hint_at < HINT_COOLDOWN:
            await self._error(seat, "HINT_COOLDOWN", "提示冷卻中，請稍候再試")
            return
        if self.ranked and st.hints_used >= HINT_LIMIT_RANKED:
            await self._error(seat, "HINT_LIMIT", "排名對局每場最多使用 3 次提示")
            return
        st.last_hint_at = now
        st.hints_used += 1
        cands = [c.to_dict() for c in score_all_discards(g, seat)]
        text = await get_provider().explain(cands)
        remaining = HINT_LIMIT_RANKED - st.hints_used if self.ranked else None
        await self._send_seat(seat, "HINT_RESULT", {
            "candidates": cands, "explanation": text, "remaining": remaining,
        })

    async def _bao(self, seat: int, payload: dict[str, Any]) -> None:
        """包牌責任: offer to cover another player's win (Hong Kong tables only)."""
        if self.game is None or self.status != "IN_GAME":
            await self._error(seat, "INVALID_ACTION", "no game in progress")
            return
        raw_target = payload.get("target")
        if raw_target is None:
            await self._error(seat, "INVALID_ACTION", "bad target seat")
            return
        try:
            target = int(raw_target)
        except (TypeError, ValueError):
            await self._error(seat, "INVALID_ACTION", "bad target seat")
            return
        try:
            self.game = declare_bao(self.game, seat, target)
        except IllegalAction as exc:
            await self._error(seat, "BAO_REJECTED", str(exc))
            return
        self.bao_decls.append((seat, target))
        await self._broadcast("BAO", {"target": target, "bao_by": seat})
        # publish the new state without touching the turn clock
        for target_ws, target_seat in self._audience():
            await self._send(target_ws, "STATE_UPDATE", masked_state(self.game, target_seat))
        await self._publish_view()
        self._persist()

    async def _human_action(self, seat: int, payload: dict[str, Any]) -> None:
        if self.game is None or self.status != "IN_GAME":
            await self._error(seat, "INVALID_ACTION", "no game in progress")
            return
        try:
            action = Action.from_dict(payload)
        except (KeyError, ValueError) as e:
            await self._error(seat, "INVALID_ACTION", str(e))
            return
        if seat not in acting_players(self.game):
            # duplicate or late action: ignore and resend the current request
            await self._sync_one(seat, None)
            return
        verdict = None
        if self.scenario is not None and not self.scenario_judged:
            from backend.hints.scenario import judge

            verdict = judge(self.game, seat, action)  # on the position before the move
        try:
            await self._apply(seat, action)
        except IllegalAction as e:
            await self._error(seat, "INVALID_ACTION", str(e))
            await self._sync_one(seat, None)
            return
        if verdict is not None:
            self.scenario_judged = True
            await self._send_seat(seat, "SCENARIO_RESULT", verdict)

    async def _apply(self, seat: int, action: Action, decision: dict[str, Any] | None = None
                     ) -> None:
        assert self.game is not None
        seq = len(self.game.events)
        coach: list[dict[str, Any]] | None = None
        if self.config.tutor and action.type in (ActionType.DISCARD, ActionType.TING):
            coach = [c.to_dict() for c in score_all_discards(self.game, seat)]
        before = set(acting_players(self.game))
        phase = self.game.phase
        self.game, events = apply_action(self.game, seat, action)
        self.actions.append([seat, encode_action(action)])
        if self.game.phase != phase or not set(acting_players(self.game)) <= before:
            self.deadline = None  # someone new must act: restart the clock
        if coach is not None and action.tile is not None:
            st = self.seats[seat]
            human = st is not None and not st.bot_controlled
            who = st.name if st is not None else ""
            # the structured fields let the client word the note in its own language
            note = {"seat": seat, "tile": action.tile,
                    "text": describe_discard(coach, action.tile, who, human),
                    "candidates": coach[:3], "who": who, "human": human,
                    "chosen": next((c for c in coach if c["tile"] == action.tile), None)}
            for s in self.seats:
                if s is not None and not s.is_bot:
                    await self._send_seat(s.index, "TUTOR_NOTE", note)
        if decision is not None:
            self.decisions[seq] = decision
        self.version += 1
        await self._after_change(events)

    async def _after_change(self, events: list[dict[str, Any]]) -> None:
        g = self.game
        assert g is not None
        for target, seat in self._audience():
            for ev in events:
                vis = visible_event(ev, seat)
                if vis is not None and ev["type"] != "HU":
                    await self._send(target, "PLAYER_ACTION", {
                        "player": ev.get("player"), "event": vis,
                    })
        if self._shared:
            for ev in events:
                vis = visible_event(ev, None)
                if vis is not None and ev["type"] != "HU":
                    await self._publish("PLAYER_ACTION", {"player": ev.get("player"),
                                                          "event": vis})
        if g.phase is Phase.ENDED:
            await self._hand_finished()
            return
        for target, seat in self._audience():
            await self._send(target, "STATE_UPDATE", masked_state(g, seat))
        await self._publish_view()
        self._persist()
        self._arm_deadline()  # before the requests go out, so they carry the deadline
        for seat in acting_players(g):
            st = self.seats[seat]
            if st is not None and not st.bot_controlled:
                await self._send_seat(seat, "ACTION_REQUEST", self._request(seat))
        self._schedule_actors()

    def _request(self, seat: int) -> dict[str, Any]:
        assert self.game is not None
        return {
            "player": seat,
            "legal_actions": legal_actions_payload(self.game, seat),
            "deadline": self.deadline,
            "waits": discard_waits(self.game, seat),
        }

    # ------------------------------------------------------------ bots & timers
    def _human_waiting(self) -> bool:
        """Whether a person (not a bot, not a forced ready-hand discard) must act now."""
        g = self.game
        if g is None or g.phase is Phase.ENDED:
            return False
        for seat in acting_players(g):
            st = self.seats[seat]
            if st is None or st.bot_controlled:
                continue
            if not (g.declared_ting[seat] and len(get_legal_actions(g, seat)) == 1):
                return True
        return False

    def _arm_deadline(self) -> None:
        if self.config.time_limit and self.deadline is None and self._human_waiting():
            self.deadline = time.time() + self.config.time_limit

    def _schedule_actors(self) -> None:
        if self.paused or self.disbanded:
            return
        g = self.game
        if g is None or g.phase is Phase.ENDED:
            return
        version = self.version
        human_waiting = False
        for seat in acting_players(g):
            st = self.seats[seat]
            assert st is not None
            legal = get_legal_actions(g, seat)
            forced = g.declared_ting[seat] and len(legal) == 1
            if st.bot_controlled or forced:
                delay = 0.0 if forced and not st.bot_controlled else self.config.bot_delay
                self._spawn(self._auto_move(seat, version, delay, timeout=False))
            else:
                human_waiting = True
        if human_waiting and self.config.time_limit:
            if self.deadline is None:
                self.deadline = time.time() + self.config.time_limit
            self._spawn(self._timeout(version, self.deadline))
        elif not human_waiting:
            self.deadline = None

    async def _auto_move(self, seat: int, version: int, delay: float, timeout: bool) -> None:
        if delay:
            await asyncio.sleep(delay)
        async with self.lock:
            if self.game is None or self.version != version:
                return
            await self._auto_move_locked(seat, timeout)

    async def _auto_move_locked(self, seat: int, timeout: bool) -> None:
        g = self.game
        if g is None or seat not in acting_players(g):
            return
        st = self.seats[seat]
        assert st is not None
        legal = get_legal_actions(g, seat)
        agent: Agent = st.agent if (st.agent and st.bot_controlled) else RuleAgent(0.0)
        try:
            action = agent.act(g, seat, legal)
        except Exception:  # a faulty agent must never stall the table
            log.exception("agent %s failed; falling back", agent.name)
            action = legal[0]
        decision = None
        if isinstance(agent, RuleAgent):
            scores = agent.scores(g, seat, legal)
            decision = {"agent": agent.name, "timeout": timeout,
                        "scores": {_aid(a): round(v, 3) for a, v in scores.items()},
                        "chosen": _aid(action)}
        await self._apply(seat, action, decision)

    async def _timeout(self, version: int, deadline: float) -> None:
        await asyncio.sleep(max(0.0, deadline - time.time()))
        async with self.lock:
            g = self.game
            if g is None or self.version != version or self.deadline != deadline:
                return
            pending = [p for p in acting_players(g)
                       if (st := self.seats[p]) is not None and not st.bot_controlled]
            for seat in pending:
                if self.game is None or seat not in acting_players(self.game):
                    continue  # a higher-priority claim cancelled this response
                await self._error(seat, "TIMEOUT", "時間到，已替你自動行動")
                await self._auto_move_locked(seat, timeout=True)

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self._task_done)

    def _task_done(self, task: asyncio.Task[Any]) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.exception("room task failed", exc_info=task.exception())

    # ------------------------------------------------------------ hand end
    async def _hand_finished(self) -> None:
        g, m = self.game, self.match
        assert g is not None and m is not None and g.result is not None
        self.deadline = None
        result = g.result
        METRICS.hand_finished(str(result["kind"]))
        if result["kind"] == "HU":
            payload = {
                "winner": result["winner"], "loser": result.get("loser"),
                "hand": result["hand"], "melds": result["melds"], "flowers": result["flowers"],
                "win_tile": result["win_tile"], "self_draw": result["self_draw"],
                "flower_win": result["flower_win"],
                "tai_breakdown": result["tai_breakdown"], "dealer_tai": result["dealer_tai"],
                "tai_by_payer": result["tai_by_payer"], "payments": result["payments"],
            }
            self.round_result = ("WIN_DECLARED", payload)
        else:
            self.round_result = ("ROUND_DRAW", draw_summary(g))
        await self._broadcast(*self.round_result)
        for target, seat in self._audience():
            await self._send(target, "STATE_UPDATE", masked_state(g, seat))
        await self._publish_view()
        if self.save_hook is not None:
            seats = [s.public() if s else None for s in self.seats]
            hand_index = m.hands_played
            decisions = dict(self.decisions)
            actions = list(self.actions)
            try:
                await asyncio.to_thread(self.save_hook, self, g, hand_index, seats, decisions,
                                        actions)
            except Exception:  # persistence must not break play
                log.exception("failed to save hand %s", g.game_id)
            else:  # the result screen links to the replay only once it can be opened
                await self._broadcast("HAND_SAVED", {"game_id": g.game_id})
        # Voluntary autoplay lasts one hand. Disconnected seats retain their stand-in.
        for player in self.seats:
            if player and player.sockets:
                player.taken_over = False
        self.match = finish_hand(m, g)
        self.score_history.append({
            "hand": len(self.score_history) + 1,
            "round_wind": m.round_wind, "dealer": m.dealer,
            "kind": result["kind"], "winner": result.get("winner"),
            "winners": result.get("winners"), "loser": result.get("loser"),
            "self_draw": result.get("self_draw", False),
            "breakdown": result.get("tai_breakdown", []),
            "winning_values": [
                {"seat": win["winner"],
                 "value": max(win.get("tai_by_payer", {}).values(), default=0)}
                for win in (result.get("wins") or [result]) if win.get("winner") is not None
            ],
            "dealer_tai": result.get("dealer_tai", 0),
            "players": [st.player_tag if st else "" for st in self.seats],
            "payments": list(result.get("payments") or [0] * 4),
            "before": list(m.scores), "after": list(self.match.scores),
            "names": [st.name if st else "" for st in self.seats],
            "game_id": g.game_id,
        })
        if self.scenario is not None:
            self.match.finished = True  # practice scenarios are a single hand
        if self.progress_hook is not None:
            final = list(self.match.scores) if self.match.finished else None
            try:
                updates = await asyncio.to_thread(self.progress_hook, self, g, final)
            except Exception:  # progression must not break play
                log.exception("progress update failed in room %s", self.id)
                updates = {}
            for seat, events in updates.items():
                await self._send_seat(seat, "PROGRESS", {"events": events})
        admitted = self.admit_pending()
        if admitted:
            await self._broadcast("ROOM_STATE", self.public())
        if self.match.finished:
            self.status = "ROUND_END" if self.kind == "PRIVATE" else "GAME_END"
            METRICS.match_finished()
            await self._broadcast("ROOM_STATE", self.public())
            await self._broadcast("GAME_END", {
                "final_scores": self.match.scores, "ranks": ranks(self.match.scores),
            })
            if self.match_end_hook is not None:
                try:
                    await asyncio.to_thread(self.match_end_hook, self, list(self.match.scores))
                except Exception:
                    log.exception("match end hook failed for room %s", self.id)
            # A private table only waits for a rematch while at least one
            # human is still connected. If everyone has left (the human seat
            # may already be temporarily controlled by an AI), close the
            # finished room instead of leaving an orphaned result screen.
            online_human = any(st is not None and not st.is_bot and st.sockets
                               for st in self.seats)
            if self.kind == "PRIVATE" and (online_human or self.pending_joins):
                self.result_confirmed = {i for i, st in enumerate(self.seats) if st and st.is_bot}
                self.renewal_open = False
                await self._broadcast("NEXT_HAND_IN", self._result_wait())
            else:
                self.status = "GAME_END"
                self._close_agents()
            self._persist()
            return
        self.status = "ROUND_END"
        self.result_confirmed = {i for i, st in enumerate(self.seats) if st and st.is_bot}
        self.result_deadline = (None if self.kind == "PRIVATE" else time.time()
                                + self.config.next_hand_delay)
        self._persist()
        await self._broadcast("ROOM_STATE", self.public())
        await self._broadcast("NEXT_HAND_IN", self._result_wait())
        if self.result_deadline is not None:
            self._spawn(self._next_hand_later(self.version))

    def _required_confirmations(self) -> set[int]:
        return {i for i, st in enumerate(self.seats) if st and not st.is_bot}

    def _result_wait(self) -> dict[str, Any]:
        return {
            "seconds": (None if self.result_deadline is None else
                        max(0.0, self.result_deadline - time.time())),
            "required": sorted(self._required_confirmations()),
            "confirmed": sorted(self.result_confirmed & self._required_confirmations()),
            "is_final": bool(self.match and self.match.finished),
            "renewal_open": self.renewal_open,
            "host_seat": self.host_seat,
            "rounds": self.config.rounds,
        }

    async def _next_hand_later(self, version: int) -> None:
        await asyncio.sleep(max(0.0, (self.result_deadline or time.time()) - time.time()))
        async with self.lock:
            if self.version != version or self.status != "ROUND_END":
                return
            await self._advance_hand_locked()

    async def _advance_hand_locked(self) -> None:
        assert self.match is not None
        if self.match.finished:
            scores = list(self.match.scores)
            self.match = new_match(first_dealer=self.rng.randrange(4),
                                   rounds=self.config.rounds, rules=self.match.rules)
            self.match.scores = scores
            await self._draw_seats_locked()
            await self._broadcast("ROOM_STATE", self.public())
        self.status = "IN_GAME"
        await self._broadcast("NEXT_ROUND", {
            "dealer": self.match.dealer, "dealer_streak": self.match.dealer_streak,
            "round_wind": self.match.round_wind,
        })
        await self._new_hand()

    async def _draw_seats_locked(self, dealer: int | None = None) -> None:
        """Draw positions at each new East round; tickets and scores follow people."""
        order = list(range(4))
        self.rng.shuffle(order)
        old_to_new = {old: new for new, old in enumerate(order)}
        for request in self.pending_joins:
            if request["seat"] is not None:
                request["seat"] = old_to_new[request["seat"]]
        self.seats = [self.seats[old] for old in order]
        for new, st in enumerate(self.seats):
            if st is not None:
                st.index = new
        self.config.bot_levels = [self.config.bot_levels[old] for old in order]
        self.seat_alias = [old_to_new[current] for current in self.seat_alias]
        if self.host_seat is not None:
            self.host_seat = old_to_new[self.host_seat]
        if self.match is not None:
            self.match.scores = [self.match.scores[old] for old in order]
        for st in self.seats:
            if st is not None:
                for ws in st.sockets:
                    await self._send(ws, "JOINED", {"seat": st.index,
                                                     "room_code": self.code,
                                                     "room": self.public()})
        await self._broadcast("SEAT_DRAW", {
            "names": [st.name if st else "" for st in self.seats],
            "dealer": dealer if dealer is not None else self.match.dealer if self.match else 0,
        })

    # ------------------------------------------------------------ messaging
    def _audience(self) -> list[tuple[Socket, int | None]]:
        out: list[tuple[Socket, int | None]] = []
        for st in self.seats:
            if st is not None:
                out.extend((ws, st.index) for ws in st.sockets)
        out.extend((ws, None) for ws in self.spectators)
        return out

    async def _send(self, ws: Socket, kind: str, payload: dict[str, Any]) -> None:
        try:
            await ws.send_json({"type": kind, "payload": payload})
        except Exception:  # closed socket; disconnect() cleans up
            log.debug("send failed", exc_info=True)

    async def _send_seat(self, seat: int, kind: str, payload: dict[str, Any]) -> None:
        st = self.seats[seat]
        if st is not None:
            for ws in list(st.sockets):
                await self._send(ws, kind, payload)

    async def _broadcast(self, kind: str, payload: dict[str, Any]) -> None:
        for ws, _ in self._audience():
            await self._send(ws, kind, payload)
        await self._publish(kind, payload)

    # ------------------------------------------------------------ shared state (Redis)
    @property
    def _shared(self) -> bool:
        """Persisted and relayed: real tables only (not arena or practice scenarios)."""
        return not isinstance(self.store, NullStore) and self.kind != "ARENA" \
            and self.scenario is None

    async def _publish(self, kind: str, payload: dict[str, Any]) -> None:
        if not self._shared:
            return
        try:
            await self.store.publish(self.id, {"type": kind, "payload": payload})
        except Exception:  # Redis trouble must never stop the table
            log.warning("publish failed for room %s", self.id, exc_info=True)

    async def _publish_view(self) -> None:
        if not self._shared or self.game is None:
            return
        view = masked_state(self.game, None)
        try:
            await self.store.set_view(self.id, view)
            await self.store.publish(self.id, {"type": "STATE_UPDATE", "payload": view})
        except Exception:
            log.warning("publish failed for room %s", self.id, exc_info=True)

    def snapshot(self) -> dict[str, Any]:
        return {
            "bao_decls": [list(d) for d in self.bao_decls],
            "id": self.id, "code": self.code, "kind": self.kind, "host_id": self.host_id,
            "host_seat": self.host_seat, "renewal_open": self.renewal_open,
            "score_history": self.score_history,
            "ticket_epoch": self.ticket_epoch,
            "seat_alias": self.seat_alias,
            "ended_view": (masked_state(self.game, None) if self.game and self.status == "ROUND_END"
                           else self.ended_view),
            "status": self.status, "config": asdict(self.config),
            "seats": [None if s is None else {
                "index": s.index, "user_id": s.user_id, "name": s.name, "tag": s.player_tag, "title": s.title,
                "bot_level": s.bot_level, "extension_used": s.extension_used,
                "hints_used": s.hints_used,
            } for s in self.seats],
            "match": None if self.match is None else asdict(self.match),
            "hand_seed": self.hand_seed, "actions": list(self.actions),
            "game_id": self.game.game_id if self.game is not None else None,
            "result_confirmed": sorted(self.result_confirmed),
            "result_deadline": self.result_deadline,
            "round_result": self.round_result,
            "public": self.public(),
            "quick_ratings": list(self.quick_ratings),
        }

    def _persist(self) -> None:
        """Mark the room dirty; one writer task saves the newest snapshot (no reordering)."""
        if not self._shared and not (isinstance(self.store, DatabaseStore)
                                     and self.kind == "PRIVATE" and self.scenario is None):
            return
        self._dirty = True
        if self._writer_task is None or self._writer_task.done():
            try:
                self._writer_task = asyncio.get_running_loop().create_task(self._write())
            except RuntimeError:  # called outside the event loop; the next change saves it
                return

    async def _write(self) -> None:
        while self._dirty:
            self._dirty = False
            try:
                if self.status == "GAME_END":
                    await self.store.delete(self.id)
                else:
                    await self.store.save(self.id, self.snapshot())
            except Exception:
                log.warning("saving room %s failed", self.id, exc_info=True)
                return

    def restore(self, snap: dict[str, Any]) -> None:
        """Rebuild seats, match and the current hand from a snapshot (see RoomManager)."""
        from engine.score import ScoringRules as Rules

        self.status = snap["status"]
        self.ended_view = snap.get("ended_view")
        self.host_seat = snap.get("host_seat")
        self.renewal_open = bool(snap.get("renewal_open", False))
        self.score_history = list(snap.get("score_history") or [])
        self.ticket_epoch = list(snap.get("ticket_epoch") or [0] * 4)
        self.seat_alias = list(snap.get("seat_alias") or [0, 1, 2, 3])
        now = time.time()
        for raw in snap["seats"]:
            if raw is None or raw["bot_level"] is not None:
                if raw is not None and self.seats[raw["index"]] is not None:
                    self.seats[raw["index"]].name = raw["name"]
                    self.seats[raw["index"]].player_tag = raw.get("tag") or secrets.token_hex(6)
                continue  # bots were recreated from config.bot_levels
            self.seats[raw["index"]] = Seat(
                raw["index"], user_id=raw["user_id"], name=raw["name"],
                title=raw.get("title", ""),
                player_tag=raw.get("tag") or secrets.token_hex(6),
                extension_used=raw["extension_used"], hints_used=raw["hints_used"],
                disconnected_at=now if self.status in ("IN_GAME", "ROUND_END") else None)
        if self.kind == "PRIVATE" and self.host_seat is None:
            self.host_seat = next((st.index for st in self.seats if st is not None
                                   and not st.is_bot and (self.host_id is None
                                                          or st.user_id == self.host_id)), None)
        m = snap["match"]
        if m is not None:
            self.match = MatchState(**{**m, "rules": Rules(**m["rules"])})
        self.hand_seed = snap["hand_seed"]
        self.result_confirmed = set(snap.get("result_confirmed") or [])
        self.result_deadline = snap.get("result_deadline")
        raw_result = snap.get("round_result")
        self.round_result = (raw_result[0], raw_result[1]) if raw_result else None
        self.quick_ratings = list(snap.get("quick_ratings") or [])
        self.bao_decls = [(int(a), int(b)) for a, b in snap.get("bao_decls") or []]
        if self.status == "IN_GAME" and self.match is not None and self.hand_seed is not None:
            g = start_hand(self.match, seed=self.hand_seed)
            if snap.get("game_id"):
                g = dataclasses.replace(g, game_id=snap["game_id"])  # replays stay linked
            for seat, aid in snap["actions"]:
                g, _ = apply_action(g, seat, decode_action(aid))
            for bao_by, target in snap.get("bao_decls") or []:
                g.bao[int(target)] = int(bao_by)
            self.game = g
            self.actions = [list(a) for a in snap["actions"]]
        self.version += 1

    async def resume(self) -> None:
        """Restart bots, timers and reconnect windows after a restore."""
        async with self.lock:
            for st in self.seats:
                if st is not None and st.disconnected_at is not None:
                    self._spawn(self._takeover_after_grace(st.index, st.disconnected_at))
            if self.status == "ROUND_END":
                if self.result_deadline is not None:
                    self._spawn(self._next_hand_later(self.version))
            elif self.status == "IN_GAME" and self.game is not None:
                if self.game.phase is Phase.ENDED:
                    await self._hand_finished()
                else:
                    self._schedule_actors()

    async def _error(self, seat: int, code: str, message: str) -> None:
        await self._send_seat(seat, "ERROR", {"code": code, "message": message})

    async def _sync_one(self, seat: int | None, ws: Socket | None) -> None:
        """Send the current state (and pending request) to one seat / socket."""
        targets: list[Socket] = []
        if ws is not None:
            targets = [ws]
        elif seat is not None and (st := self.seats[seat]) is not None:
            targets = list(st.sockets)
        for t in targets:
            await self._send(t, "ROOM_STATE", self.public())
            if self.game is not None:
                await self._send(t, "STATE_UPDATE", masked_state(self.game, seat))
                if (seat is not None and seat in acting_players(self.game)
                        and not self.paused and (actor := self.seats[seat])
                        and not actor.bot_controlled):
                    await self._send(t, "ACTION_REQUEST", self._request(seat))
            elif self.ended_view is not None:
                await self._send(t, "STATE_UPDATE", {**self.ended_view, "you": seat})
            if self.status == "ROUND_END" and self.round_result is not None:
                await self._send(t, *self.round_result)
                if self.match is not None and self.match.finished:
                    await self._send(t, "GAME_END", {
                        "final_scores": self.match.scores, "ranks": ranks(self.match.scores),
                    })
                await self._send(t, "NEXT_HAND_IN", self._result_wait())

    def _close_agents(self) -> None:
        for st in self.seats:
            closer = getattr(st.agent, "close", None) if st else None
            if callable(closer):
                closer()

    async def close(self) -> None:
        for t in list(self.tasks):
            t.cancel()
        if self._writer_task is not None:
            await self._writer_task
        self._close_agents()


_SEAT_NUMERALS = "一二三四"


def bot_name(seat: int, level: int) -> str:
    return f"電腦{_SEAT_NUMERALS[seat]}號（{LEVEL_NAMES.get(level, '')}）"


def _aid(a: Action) -> int:
    return encode_action(a)


class RoomManager:
    def __init__(self, save_hook: SaveHook | None = None, store: RoomStore | None = None,
                 progress_hook: Any = None) -> None:
        self.rooms: dict[str, Room] = {}
        self.by_code: dict[str, str] = {}
        self.save_hook = save_hook
        self.store: RoomStore = store or NullStore()
        self.progress_hook = progress_hook
        self._quick_lock = asyncio.Lock()

    def _code(self) -> str:
        alphabet = string.ascii_uppercase + string.digits
        while True:
            code = "".join(secrets.choice(alphabet) for _ in range(6))
            if code not in self.by_code:
                return code

    def create(self, room_id: str, kind: str, config: RoomConfig, host_id: str | None,
               code: str | None = None) -> Room:
        code = code or self._code()
        room = Room(room_id, code, kind, config, host_id, self.save_hook, self.progress_hook)
        room.store = self.store
        self.rooms[room_id] = room
        self.by_code[code] = room_id
        return room

    def get(self, room_id: str) -> Room | None:
        return self.rooms.get(room_id)

    def get_by_code(self, code: str) -> Room | None:
        rid = self.by_code.get(code.upper())
        return self.rooms.get(rid) if rid else None

    def find_quick(self, rating: float = 1500.0, hand_size: int = 16,
                   config: RoomConfig | None = None) -> Room | None:
        """A waiting quick-match room whose players average within ±QUICK_RATING_RANGE of
        `rating` (the closest one); None means open a new room."""
        best: tuple[float, Room] | None = None
        for r in self.rooms.values():
            if (r.kind != "QUICK" or r.status != "WAITING"
                    or r.config.hand_size != hand_size or all(s is not None for s in r.seats)):
                continue
            if config is not None and hand_size == 13 and any(
                (tuple(getattr(r.config, key)) if key == "hk_custom_points"
                 else getattr(r.config, key)) != getattr(config, key) for key in (
                    "hk_min_faan", "hk_max_faan", "hk_scoring", "hk_min_points",
                    "hk_custom_points", "hk_flowers", "hk_closed_faan"
                )
            ):
                continue
            if config is not None and hand_size == 16 and any(
                getattr(r.config, key) != getattr(config, key) for key in (
                    "base_points", "tai_points", "migi_rounds", "ligu"
                )
            ):
                continue
            avg = sum(r.quick_ratings) / len(r.quick_ratings) if r.quick_ratings else rating
            gap = abs(avg - rating)
            if gap <= QUICK_RATING_RANGE and (best is None or gap < best[0]):
                best = (gap, r)
        return best[1] if best else None

    async def schedule_quick_start(self, room: Room) -> None:
        room.fill_at = time.time() + room.config.quick_wait

        async def later() -> None:
            await asyncio.sleep(room.config.quick_wait)
            async with room.lock:
                if room.status == "WAITING":
                    await room._start_locked()

        room._spawn(later())

    async def restore(self) -> int:
        """Bring back this instance's rooms from Redis after a restart; returns the count."""
        restored = 0
        for snap in await self.store.load_owned():
            if snap.get("status") == "GAME_END":
                await self.store.delete(snap["id"])
                continue
            try:
                cfg = RoomConfig(**snap["config"])
                room = self.create(snap["id"], snap["kind"], cfg, snap["host_id"], snap["code"])
                room.restore(snap)
                await room.resume()
                restored += 1
            except Exception:  # a broken snapshot must not block startup
                log.exception("could not restore room %s", snap.get("id"))
                self.rooms.pop(snap.get("id", ""), None)
                await self.store.delete(snap.get("id", ""))
        return restored

    async def shutdown(self) -> None:
        for r in self.rooms.values():
            await r.close()
        await self.store.close()
