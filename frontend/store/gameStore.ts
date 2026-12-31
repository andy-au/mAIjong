import { announce } from "@/lib/cantonese";
import { liveVoice } from "@/lib/tableVoice";
import { create } from "zustand";
import type { Action, GameView, RoomInfo, ScenarioResult, ServerMessage, WinPayload } from "@/lib/protocol";
import { localName, translate } from "@/lib/i18n";
import { sfx } from "@/lib/sfx";
import { type ProgressEvent, useAccount } from "@/store/accountStore";
import { tileName } from "@/lib/tiles";

export interface ChatLine {
  seat: number;
  message: string;
  at: number;
  audio?: string;
  mime?: string;
}

export interface HintCandidate {
  tile: number;
  name: string;
  shanten_after: number;
  uke_ire: number[];
  uke_count: number;
  danger: number;
  can_declare: boolean;
  waits: number[];
  best_tai: number | null;
}

export interface Hint {
  candidates: HintCandidate[];
  explanation: string;
  remaining: number | null;
}

export interface CoachNoteData {
  seat: number;
  tile: number;
  text: string;
  candidates: HintCandidate[];
  who?: string;
  human?: boolean;
  chosen?: HintCandidate | null;
}

/** A call / event shown as a stamp on the table (chi, pon, kong, ready, flower, win). */
export interface TableEffect {
  id: number;
  kind: string;
  seat: number;
  tile: number | null;
}

/** For each discard that leaves the hand ready: [wait tile, copies not yet seen]. */
export type Waits = Record<string, [number, number][]>;

export interface GameEnd {
  final_scores: number[];
  ranks: number[];
}

type Status = "idle" | "connecting" | "open" | "reconnecting" | "closed";

interface GameState {
  status: Status;
  latency: number | null;
  room: RoomInfo | null;
  seat: number | null;
  view: GameView | null;
  legal: Action[];
  deadline: number | null;
  waits: Waits;
  effects: TableEffect[];
  singleTap: boolean;
  dealAnimation: { dice: [number, number, number]; breakSeat: number; breakStack: number; at: number } | null;
  dealStep: number;
  selected: number | null;
  log: string[];
  chat: ChatLine[];
  seatDraw: { names: string[]; dealer: number; at: number } | null;
  rtcSeat: number | null;
  liveSeat: number | null;
  voicePlayingSeat: number | null;
  resultHidden: boolean;
  win: WinPayload | null;
  drawn: boolean;
  /** ROUND_DRAW details: who was ready and who had declared */
  drawInfo: { tenpai: boolean[]; declared: boolean[] } | null;
  /** epoch ms when the next hand starts (NEXT_HAND_IN), for the result countdown */
  nextHandAt: number | null;
  resultRequired: number[];
  resultConfirmed: number[];
  resultFinal: boolean;
  renewalOpen: boolean;
  hostSeat: number | null;
  gameEnd: GameEnd | null;
  hint: Hint | null;
  coach: CoachNoteData | null;
  /** practice scenarios: how the key move rated */
  scenarioResult: ScenarioResult | null;
  /** seats whose player dropped, with the epoch ms when an AI takes over */
  away: Record<number, number>;
  /** the last hand the server has finished saving, so its replay link opens */
  savedGameId: string | null;
  error: string | null;
  sender: ((msg: object) => void) | null;
  setStatus: (s: Status) => void;
  setSender: (fn: ((msg: object) => void) | null) => void;
  handle: (msg: ServerMessage) => void;
  act: (a: Action) => void;
  select: (tile: number | null) => void;
  sendChat: (text: string) => void;
  sendVoice: (data: string, mime: string, duration_ms: number) => void;
  setVoicePlayingSeat: (seat: number | null) => void;
  setDealStep: (step: number) => void;
  finishDeal: () => void;
  requestHint: () => void;
  /** 包牌責任: offer to cover another player's win */
  declareBao: (target: number) => void;
  closeHint: () => void;
  dismissResult: () => void;
  showResult: () => void;
  confirmResult: () => void;
  rematch: () => void;
  reset: () => void;
}

const SEATS = ["甲", "乙", "丙", "丁"];

function eventLine(ev: Record<string, unknown>, names: string[]): string | null {
  const p = ev.player as number | null;
  const who = p === null || p === undefined ? "" : names[p] ?? SEATS[p];
  const t = ev.tile as number | null;
  const tile = t === null || t === undefined ? "" : tileName(t);
  switch (ev.type) {
    case "DISCARD": return translate("{who} 打出 {tile}", { who, tile });
    case "TING": return translate("{who} 打出 {tile} 並喊 MIGI", { who, tile });
    case "PON": return translate("{who} 碰 {tile}", { who, tile });
    case "CHI": return translate("{who} 吃 {tile}", { who, tile });
    case "KONG": return ev.kind === "AN_KONG" ? translate("{who} 暗槓", { who }) : translate("{who} 槓 {tile}", { who, tile });
    case "FLOWER": return translate("{who} 補花 {tile}", { who, tile });
    case "FLOWER_ROB": return translate("{who} 搶花 {tile}", { who, tile });
    default: return null;
  }
}

let effectSeq = 0;
const STAMPED = new Set(["DISCARD", "PON", "CHI", "KONG", "TING", "FLOWER", "FLOWER_ROB"]);

/** Sounds for every event; stamps for calls (removed again after the animation). */
function effectFor(ev: Record<string, unknown>, get: () => GameState,
  set: (s: Partial<GameState>) => void) {
  const kind = String(ev.type);
  const seat = ev.player as number | null;
  if (kind === "DISCARD") sfx.discard();
  else if (kind === "DRAW" && seat === get().seat) sfx.draw();
  else if (kind === "TING") { sfx.discard(); sfx.ting(); }
  else if (kind === "PON" || kind === "CHI" || kind === "KONG") sfx.call();
  else if (kind === "FLOWER" && !get().dealAnimation) sfx.flower();
  if (seat === null || seat === undefined || !STAMPED.has(kind)) return;
  const id = ++effectSeq;
  set({ effects: [...get().effects.slice(-4), { id, kind, seat, tile: (ev.tile as number | null) ?? null }] });
  setTimeout(() => set({ effects: get().effects.filter((e) => e.id !== id) }), 1400);
}

const initial = {
  status: "idle" as Status,
  latency: null,
  room: null,
  seat: null,
  view: null,
  legal: [],
  deadline: null,
  waits: {},
  effects: [],
  singleTap: false,
  dealAnimation: null,
  dealStep: 0,
  selected: null,
  log: [],
  chat: [],
  seatDraw: null,
  rtcSeat: null,
  liveSeat: null,
  voicePlayingSeat: null,
  resultHidden: false,
  win: null,
  drawn: false,
  drawInfo: null,
  nextHandAt: null,
  resultRequired: [],
  resultConfirmed: [],
  resultFinal: false,
  renewalOpen: false,
  hostSeat: null,
  gameEnd: null,
  hint: null,
  coach: null,
  away: {},
  scenarioResult: null,
  savedGameId: null,
  error: null,
  sender: null,
};

export const useGame = create<GameState>((set, get) => ({
  ...initial,
  setStatus: (status) => set({ status }),
  setSender: (sender) => set({ sender }),
  setDealStep: (dealStep) => set({ dealStep }),
  finishDeal: () => set({ dealAnimation: null, dealStep: 5 }),
  reset: () => set({ ...initial }),
  select: (selected) => set({ selected }),
  dismissResult: () => set({ resultHidden: true }),
  showResult: () => set({ resultHidden: false }),
  confirmResult: () => {
    const { seat, resultRequired, resultConfirmed, nextHandAt, sender, resultFinal, renewalOpen } = get();
    if (seat !== null && nextHandAt !== null && resultRequired.includes(seat)
        && !resultConfirmed.includes(seat) && (!resultFinal || renewalOpen)) sender?.({ type: "CONFIRM_RESULT" });
  },
  rematch: () => get().sender?.({ type: "REMATCH" }),
  act: (a) => {
    if (get().room?.paused) return;
    get().sender?.({ type: "ACTION", payload: a });
    set({ legal: [], deadline: null, waits: {}, selected: null, hint: null });
  },
  requestHint: () => {
    set({ error: null });
    get().sender?.({ type: "HINT_REQUEST" });
  },
  closeHint: () => set({ hint: null }),
  declareBao: (target: number) => {
    set({ error: null });
    get().sender?.({ type: "BAO", payload: { target } });
  },
  sendChat: (message) => {
    const text = message.trim();
    if (text) get().sender?.({ type: "CHAT", payload: { message: text } });
  },
  sendVoice: (data, mime, duration_ms) => get().sender?.({ type: "VOICE", payload: { data, mime, duration_ms } }),
  setVoicePlayingSeat: (seat) => set({ voicePlayingSeat: seat }),
  handle: (msg) => {
    const p = msg.payload ?? {};
    const names = (get().room?.seats ?? []).map((s, i) => (s ? localName(s.name) : SEATS[i]));
    switch (msg.type) {
      case "JOINED":
        set({ seat: p.seat as number, room: p.room as RoomInfo, error: null });
        break;
      case "SCENARIO_RESULT":
        set({ scenarioResult: p as unknown as ScenarioResult });
        break;
      case "HAND_SAVED":
        set({ savedGameId: String(p.game_id) });
        break;
      case "ROOM_STATE": {
        const room = p as unknown as RoomInfo;
        const me = get().seat;
        const inactive = room.paused || (me !== null && room.seats[me]?.taken_over);
        set({room, ...(inactive ? {legal:[], selected:null, deadline:null, waits:{}} : {})});
      }
        break;
      case "GAME_START":
      case "NEXT_ROUND": {
        const room = get().room;
        useAccount.getState().resetHandRewards();
        set({
          effects: [], resultHidden: false, win: null, drawn: false, drawInfo: null, nextHandAt: null,
          resultRequired: [], resultConfirmed: [], resultFinal: false,
          renewalOpen: false, hostSeat: null, log: [], gameEnd: null,
          dealAnimation: null, dealStep: 0,
          room: room ? { ...room, status: "IN_GAME" } : room,
        });
        break;
      }
      case "DEAL":
        sfx.shuffle();
        set({ selected: null, dealStep: 0, dealAnimation: {
          dice: Array.isArray(p.dice) && p.dice.length === 3
            ? [Number(p.dice[0]), Number(p.dice[1]), Number(p.dice[2])] : [1, 1, 1],
          breakSeat: Number(p.break_seat ?? 0), breakStack: Number(p.break_stack ?? 0), at: Date.now(),
        } });
        break;
      case "STATE_UPDATE": {
        const view = p as unknown as GameView;
        const room = get().room;
        if (room && room.status === "WAITING") set({ room: { ...room, status: "IN_GAME" } });
        const mine = get().seat;
        const stillActing = mine !== null && view.acting.includes(mine);
        set({ view, ...(stillActing ? {} : { legal: [], deadline: null }) });
        break;
      }
      case "ACTION_REQUEST":
        if (p.player === get().seat) {
          set({ legal: p.legal_actions as Action[], deadline: (p.deadline as number | null) ?? null,
            waits: (p.waits as Waits | undefined) ?? {} });
        }
        break;
      case "PLAYER_ACTION": {
        const ev = p.event as Record<string, unknown>;
        const line = eventLine(ev, names);
        if (line) set({ log: [...get().log.slice(-60), line] });
        if (get().seat !== null && !get().dealAnimation) announce(String(ev.type), ev.tile as number);
        effectFor(ev, get, set);
        break;
      }
      case "WIN_DECLARED":
        if (!get().win && get().seat !== null) announce(p.self_draw ? "TSUMO" : "HU");
        set({ resultHidden: false, win: p as unknown as WinPayload, legal: [], deadline: null, waits: {} });
        break;
      case "ROUND_DRAW":
        set({ resultHidden: false, drawn: true, legal: [], deadline: null,
          drawInfo: Array.isArray(p.tenpai)
            ? { tenpai: p.tenpai as boolean[], declared: (p.declared as boolean[] | undefined) ?? [] } : null });
        break;
      case "NEXT_HAND_IN":
      case "RESULT_CONFIRMATIONS":
        set({ nextHandAt: typeof p.seconds === "number" ? Date.now() + p.seconds * 1000 : 0,
          resultRequired: Array.isArray(p.required) ? p.required as number[] : [],
          resultConfirmed: Array.isArray(p.confirmed) ? p.confirmed as number[] : [],
          resultFinal: Boolean(p.is_final), renewalOpen: Boolean(p.renewal_open),
          hostSeat: typeof p.host_seat === "number" ? p.host_seat : null });
        break;
      case "GAME_END":
        set({ resultHidden: false, gameEnd: p as unknown as GameEnd });
        break;
      case "CHAT":
        set({ chat: [...get().chat.slice(-100), { seat: p.seat as number, message: p.message as string, at: Date.now() }] });
        break;
      case "RTC":
        liveVoice.dispatchEvent(new CustomEvent("signal", {detail:p}));
        break;
      case "VOICE_UNMUTE":
      case "VOICE_MUTE":
        liveVoice.dispatchEvent(new CustomEvent("mute", {detail:{seat:p.seat, muted:msg.type === "VOICE_MUTE"}}));
        liveVoice.dispatchEvent(new CustomEvent("packet", { detail: { seat: p.seat } }));
        break;
      case "VOICE":
        if (typeof p.data === "string" && typeof p.mime === "string") {
          if (p.seat !== get().seat) liveVoice.dispatchEvent(new CustomEvent("packet", { detail: p }));
          set({ chat: [...get().chat.slice(-30), { seat: p.seat as number, message: "", audio: p.data, mime: p.mime, at: Date.now() }] });
        }
        break;
      case "SEAT_DRAW":
        set({ seatDraw: { names: Array.isArray(p.names) ? p.names as string[] : [],
          dealer: Number(p.dealer ?? 0), at: Date.now() } });
        break;
      case "PLAYER_DISCONNECTED": {
        const grace = typeof p.grace === "number" ? p.grace : null;
        if (grace !== null) set({ away: { ...get().away, [p.seat as number]: Date.now() + grace * 1000 } });
        get().sender?.({ type: "READY" });
        break;
      }
      case "SEAT_BOT_FILL":
      case "PLAYER_RECONNECTED": {
        const rest = { ...get().away };
        delete rest[p.seat as number];
        set({ away: rest });
        get().sender?.({ type: "READY" });
        break;
      }
      case "TUTOR_NOTE":
        set({ coach: p as unknown as CoachNoteData });
        break;
      case "PROGRESS":
        useAccount.getState().applyProgress((p.events ?? []) as ProgressEvent[]);
        break;
      case "HINT_RESULT":
        set({ hint: p as unknown as Hint });
        break;
      case "ERROR":
        set({ error: `${p.message ?? p.code}` });
        setTimeout(() => {
          if (get().error === `${p.message ?? p.code}`) set({ error: null });
        }, 4000);
        break;
    }
  },
}));
