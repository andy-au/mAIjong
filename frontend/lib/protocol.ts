/** Wire types mirroring backend/ws/view.py and backend/ws/hub.py. */

export type ActionType =
  | "DISCARD" | "KONG" | "PON" | "CHI_LOW" | "CHI_MID" | "CHI_HIGH" | "HU" | "PASS" | "TING";

export interface Action {
  action_type: ActionType;
  tile: number | null;
}

export interface MeldView {
  type: "CHI" | "PON" | "MING_KONG" | "ADD_KONG" | "AN_KONG";
  tiles: (number | null)[];
  called: number | null;
  from_player: number | null;
}

export interface PlayerView {
  seat: number;
  seat_wind: number;
  hand: number[] | null;
  hand_count: number;
  melds: MeldView[];
  flowers: number[];
  discards: number[];
  /** per discard: true when it was the tile just drawn (shown greyed out) */
  tsumogiri?: boolean[];
  score: number;
  declared_ting: boolean;
  /** own seat only: [wait tile, copies not yet seen] while the hand is ready */
  waits?: [number, number][];
}

export interface TaiItem {
  id: string;
  name: string;
  tai: number;
}

export interface HandResult {
  kind: "HU" | "DRAW";
  winner?: number;
  loser?: number | null;
  self_draw?: boolean;
  win_tile?: number | null;
  hand?: number[];
  flower_win?: string | null;
  tai_breakdown?: TaiItem[];
  dealer_tai?: number;
  tai_by_payer?: Record<string, number>;
  payments: number[];
  reason?: string;
  /** the player who covered this hand (包牌責任), if any */
  bao_by?: number | null;
}

export type ActionRestriction =
  | {code: "PASS_WIN"; self_draw_blocked: boolean; renewal?: "winning_draw" | "await_draw"}
  | {code: "PASS_PON" | "EXPOSED_KONG_DRAW"}
  | {code: "CALLED_DISCARD"; tiles: number[]}
  | {code: "MIN_POINTS"; actual: number; required: number; unit: "faan" | "tai"};

export interface GameView {
  /** Only the current seat's restrictions; never another player's hand details. */
  action_restrictions?: ActionRestriction[];
  game_id: string;
  ruleset?: import("./rulesets").RulesetId;
  ruleset_version?: number;
  hand_size?: 13 | 16;
  phase: "DISCARD" | "RESPONSE" | "ROB_KONG" | "ENDED";
  turn: number;
  dealer: number;
  dealer_streak: number;
  round_wind: number;
  drawable: number;
  /** Physical wall, including the reserve; optional for older replay frames. */
  wall_total?: number;
  wall_remaining?: number;
  dice?: [number, number, number];
  break_seat?: number;
  break_stack?: number;
  last_discard: [number, number] | null;
  last_draw: number | null;
  acting: number[];
  players: PlayerView[];
  you: number | null;
  result: HandResult | null;
  /** 包牌責任: covered seat (as a string key) -> the player who offered to cover */
  bao?: Record<string, number>;
}

export interface SeatInfo {
  title?: string;
  seat: number;
  name: string;
  is_bot: boolean;
  bot_level: number | null;
  connected: boolean;
  taken_over: boolean;
  user_id: string | null;
}

export interface RoomInfo {
  room_id: string;
  code: string;
  type: string;
  status: "WAITING" | "IN_GAME" | "ROUND_END" | "GAME_END";
  host_id: string | null;
  paused?: boolean;
  disbanded?: boolean;
  host_seat?: number | null;
  seats: (SeatInfo | null)[];
  /** the practice question, for scenario rooms */
  scenario?: ScenarioInfo | null;
  /** seconds until bots fill a waiting quick match; null otherwise */
  fill_in?: number | null;
  config: {
    ruleset?: import("./rulesets").RulesetId;
    ruleset_version?: number;
    hand_size: 13 | 16;
    hk_min_faan: number;
    hk_max_faan: number;
    hk_scoring: "half" | "full" | "custom";
    hk_min_points: number;
    hk_custom_points: number[];
    hk_flowers: boolean;
    hk_closed_faan: boolean;
    /** "full" 全銃 (the discarder pays everything) / "half" 半銃 (the others help) */
    hk_discard_mode: "full" | "half";
    /** 包牌責任: a player may cover another player's win */
    hk_bao: boolean;
    /** whether a 包 also covers a discard win */
    hk_bao_covers_discard: boolean;
    time_limit: number | null;
    rounds: number;
    base_points: number;
    tai_points: number;
    migi_rounds: number;
    ligu: boolean;
    tai_cap: number | null;
    /** rules profile (the tai table) the room plays with */
    profile?: string;
    bot_levels: (number | null)[];
  };
  match: {
    first_dealer?: number;
    dealer: number;
    dealer_streak: number;
    round_wind: number;
    hands_played: number;
    scores: number[];
    finished: boolean;
    history?: ScoreHand[];
  } | null;
}

export interface ScoreHand {
  players?: string[];
  winners?: number[];
  winning_values?: {seat:number; value:number}[];
  loser?: number | null;
  self_draw?: boolean;
  breakdown?: TaiItem[];
  dealer_tai?: number;
  hand: number;
  round_wind: number;
  dealer: number;
  kind: "HU" | "DRAW";
  winner: number | null;
  payments: number[];
  before: number[];
  after: number[];
  names: string[];
  game_id: string;
}

export interface ServerMessage {
  type: string;
  payload: Record<string, unknown>;
}

export interface WinPayload extends HandResult {
  winner: number;
  melds: MeldView[];
  flowers: number[];
}

export interface ScenarioInfo {
  id: string;
  title: string;
  description: string;
  category: string;
}

export interface ScenarioCandidate {
  tile: number;
  shanten_after: number;
  uke_count: number;
  uke_ire: number[];
  waits?: number[];
  best_tai?: number | null;
  danger?: number;
}

/** SCENARIO_RESULT: how the player's key move in a practice scenario rates. */
export interface ScenarioResult {
  kind: "discard" | "call";
  verdict: "best" | "good" | "worse";
  explanation: string;
  // discard drills: candidate rows; call drills: actions as {action_type, tile}
  best: ScenarioCandidate | { action_type: string; tile: number | null };
  chosen: ScenarioCandidate & { action_type?: string };
  candidates?: ScenarioCandidate[];
}
