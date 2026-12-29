"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";
import { TABLE_CLOTHS } from "@/lib/cosmetics";
import { splitLevel, useT } from "@/lib/i18n";
import type { GameView } from "@/lib/protocol";
import { sfx } from "@/lib/sfx";
import { compassSize, type TableLayout, relSeat, seatCorner, seatStamp, tableLayout } from "@/lib/tableLayout";
import { tileName, windName } from "@/lib/tiles";
import { useAccount } from "@/store/accountStore";
import { useGame } from "@/store/gameStore";

/** Tracks the size of the table area so the DOM layers line up with the Pixi canvas.
 * Returns a callback ref: the table element only appears once the game starts. */
export function useTableLayout(handSize: 13 | 16 = 16): [(el: HTMLElement | null) => void, TableLayout | null] {
  const [el, setEl] = useState<HTMLElement | null>(null);
  const [g, setG] = useState<TableLayout | null>(null);
  useEffect(() => {
    if (!el) return;
    const update = () => setG(tableLayout(el.clientWidth, el.clientHeight, handSize));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    // Mobile browsers sometimes keep the old visual viewport for one frame after
    // rotating.  Re-measure on both events so the canvas and DOM overlays never
    // remain locked to the previous orientation.
    const refresh = () => {
      window.setTimeout(update, 80);
      window.setTimeout(update, 420);
    };
    window.addEventListener("orientationchange", refresh);
    window.visualViewport?.addEventListener("resize", refresh);
    return () => {
      ro.disconnect();
      window.removeEventListener("orientationchange", refresh);
      window.visualViewport?.removeEventListener("resize", refresh);
    };
  }, [el, handSize]);
  return [setEl, g];
}

/** One continuous tabletop under the walls, players and our hand. */
export function TableFelt({ g }: { g: TableLayout }) {
  const cloth = useAccount((s) => s.profile?.equipped.table) ?? "emerald";
  const [a, b] = TABLE_CLOTHS[cloth] ?? TABLE_CLOTHS.emerald;
  const rim = g.compact ? 8 : 14;
  return (
    <div data-table-felt aria-hidden="true" className="pointer-events-none absolute rounded-[36px] border-[3px] border-[#a94d11]"
      style={{
        left: 4, top: 4, width: g.W - 8, height: g.H - 8,
        background: "linear-gradient(90deg, #4e2110, #713514 50%, #4e2110)",
        boxShadow: "0 7px 0 #28100a, 0 16px 24px #000a, inset 0 2px 0 #e48b35aa",
      }}>
      <div className="absolute overflow-hidden rounded-[24px] border-2 border-[#2b804e]"
        style={{
          inset: rim,
          backgroundColor: a,
          backgroundImage: `linear-gradient(#ffffff07 1px, transparent 1px), linear-gradient(90deg, #ffffff07 1px, transparent 1px), radial-gradient(ellipse at 50% 45%, ${a}, ${b})`,
          backgroundSize: "33px 33px, 33px 33px, auto",
          boxShadow: "inset 0 0 0 6px #063723, inset 0 0 55px #001f16cc",
        }}>
        <div className="absolute inset-2 rounded-[18px] border border-[#9d612b]/55" />
      </div>
    </div>
  );
}

const STAMP_TEXT: Record<string, { text: string; colors: [string, string] }> = {
  PON: { text: "碰", colors: ["#7dffb5", "#16a874"] },
  CHI: { text: "吃", colors: ["#9fd0ff", "#2f63e8"] },
  KONG: { text: "槓", colors: ["#ffd98a", "#ff7a3d"] },
  TING: { text: "MIGI", colors: ["#ffb3d1", "#e83f88"] },
  FLOWER: { text: "補花", colors: ["#ffe8a3", "#d99a1b"] },
  FLOWER_ROB: { text: "搶花", colors: ["#ffe8a3", "#d99a1b"] },
};

function Stamp({ text, colors }: { text: string; colors: [string, string] }) {
  return (
    <span className="call-plaque animate-stamp font-tile"
      style={{ borderColor: colors[1] }}>
      {text}
    </span>
  );
}

function Abs({ x, y, children, className = "" }: { x: number; y: number; children: ReactNode; className?: string }) {
  return (
    <div className={`absolute -translate-x-1/2 -translate-y-1/2 ${className}`} style={{ left: x, top: y }}>
      {children}
    </div>
  );
}

type Clock = { left: number; frac: number; mine: boolean };

/** Seconds left for every acting seat: the server deadline for us, and for everyone else
 * the room's time limit counted from the moment their turn started. */
function useTurnClock(view: GameView, timeLimit: number | null): Record<number, Clock> {
  const deadline = useGame((s) => s.deadline);
  const me = view.you ?? -1;
  const [now, setNow] = useState(() => Date.now() / 1000);
  const starts = useRef(new Map<number, number>());
  const total = useRef<{ deadline: number; total: number } | null>(null);
  const actingKey = view.phase === "ENDED" ? "" : view.acting.join(",");
  useEffect(() => {
    const t0 = Date.now() / 1000;
    const acting = new Set(actingKey ? actingKey.split(",").map(Number) : []);
    for (const seat of [...starts.current.keys()]) if (!acting.has(seat)) starts.current.delete(seat);
    for (const seat of acting) if (!starts.current.has(seat)) starts.current.set(seat, t0);
    setNow(t0);
  }, [actingKey]);
  const ticking = actingKey !== "" && (deadline !== null || timeLimit !== null);
  useEffect(() => {
    if (!ticking) return;
    const id = setInterval(() => setNow(Date.now() / 1000), 250);
    return () => clearInterval(id);
  }, [ticking]);
  const out: Record<number, Clock> = {};
  if (deadline !== null && view.acting.includes(me)) {
    if (total.current?.deadline !== deadline) {
      total.current = { deadline, total: Math.max(1, deadline - Date.now() / 1000) };
    }
    const left = Math.max(0, deadline - now);
    out[me] = { left: Math.ceil(left), frac: Math.min(1, left / total.current.total), mine: true };
  }
  if (timeLimit) {
    for (const [seat, t0] of starts.current) {
      if (seat === me) continue;
      const left = Math.max(0, timeLimit - (now - t0));
      out[seat] = { left: Math.ceil(left), frac: left / timeLimit, mine: false };
    }
  }
  return out;
}

function TablePortrait({ name, size, active }: { name: string; size: number; active: boolean }) {
  const code = [...name].reduce((n, ch) => n + (ch.codePointAt(0) ?? 0), 0);
  const shirt = ["#366db2", "#9a5362", "#327f75", "#7857a9"][code % 4];
  const hair = ["#2b211d", "#4b2a23", "#221d2d", "#573b2a"][code % 4];
  const skin = ["#edbc8f", "#e8ac82", "#d99b75", "#f0c49d"][code % 4];
  return <svg aria-hidden="true" viewBox="0 0 48 48"
    className={`shrink-0 rounded-lg border-2 border-[#e9cb8c] shadow-[0_2px_0_#513821] ${active ? "animate-pulse-glow" : ""}`}
    style={{ width: size, height: size }}>
    <rect width="48" height="48" fill="#7897a6" />
    <path d="M0 42C9 33 17 34 24 35s16-2 24 7v6H0Z" fill={shirt} />
    <path d="M19 29h10v10H19z" fill={skin} />
    <ellipse cx="24" cy="22" rx="12" ry="14" fill={skin} />
    <path d="M12 21C10 8 17 5 24 5c8 0 14 4 12 16l-3-5-4-3-9 2-6-2Z" fill={hair} />
    <path d="M17 19h5m5 0h5" stroke={hair} strokeWidth="1.5" strokeLinecap="round" />
    <circle cx="19" cy="22" r="1.1" fill="#252628" />
    <circle cx="29" cy="22" r="1.1" fill="#252628" />
    <path d="M24 23l-1 4h2m-5 3q4 3 8 0" fill="none" stroke="#975d55" strokeWidth="1" strokeLinecap="round" />
  </svg>;
}

/** Seat panels, the centre compass and call stamps, drawn over the canvas. */
export function TableHud({ g, view, names, roundNumber = 1, timeLimit = null,
  baoBy, canBao, onBao }: {
  g: TableLayout; view: GameView; names: string[]; roundNumber?: number; timeLimit?: number | null;
  /** covered seat (as a string key) -> the player who offered to cover */
  baoBy?: Record<string, number>;
  /** whether this seat may still be covered by me */
  canBao?: (seat: number) => boolean;
  onBao?: (seat: number) => void;
}) {
  const t = useT();
  const effects = useGame((s) => s.effects);
  const clocks = useTurnClock(view, timeLimit);
  const me = view.you ?? 0;
  return (
    <div className="pointer-events-none absolute inset-0">
      {view.players.map((p) => {
        const rel = relSeat(p.seat, me);
        const pos = seatCorner(rel, g);
        const acting = view.acting.includes(p.seat) && view.phase !== "ENDED";
        const clock = acting ? clocks[p.seat] : undefined;
        const name = names[p.seat] ?? `#${p.seat + 1}`;
        return (
          <Abs key={p.seat} x={pos.x} y={pos.y}>
            <div data-seat-panel={rel} aria-label={name} className={`table-seat-card relative flex items-center gap-1.5 rounded-lg px-1.5 py-1 transition-colors duration-300 ${
              acting ? "ring-2 ring-[#e5b760]" : ""}`} style={{ width: g.compact ? 112 : 144, height: g.compact ? 34 : 44 }}>
              <TablePortrait name={name} size={g.compact ? 24 : 30} active={acting && !clock} />
              <div className="min-w-0 flex-1 leading-tight">
                <div className="flex items-center gap-0.5">
                  <span className="rounded bg-ivory/90 px-0.5 text-[10px] font-black text-ink">{windName(p.seat_wind)}</span>
                  <span className="min-w-0 flex-1 truncate text-[11px] font-bold" title={name}>{splitLevel(name).base}</span>
                  {clock && !clock.mine && (
                    <span className={`tabular text-[10px] font-black ${clock.left <= 5 ? "text-zhong" : "text-cyan"}`}>{clock.left}</span>
                  )}
                </div>
                <div className="flex items-center gap-1">
                  <span className={`tabular text-[11px] font-black ${p.score > 0 ? "text-jade" : p.score < 0 ? "text-zhong" : "text-mist"}`}>
                    {p.score > 0 ? `+${p.score}` : p.score}
                  </span>
                  {view.dealer === p.seat && <span className="rounded bg-zhong px-0.5 text-[9px] font-black">{t("莊")}</span>}
                  {view.break_seat === p.seat && <span className="rounded bg-gold px-0.5 text-[9px] font-black text-ink">開牌</span>}
                  {p.declared_ting && <span className="rounded bg-pink px-0.5 text-[9px] font-black">{t("MIGI")}</span>}
                  {p.flowers.length > 0 && (
                    <span title={p.flowers.map(tileName).join("、")}
                      className="rounded border border-gold/70 bg-gold/20 px-0.5 text-[9px] font-black text-gold">
                      {t("花")}{p.flowers.length}
                    </span>
                  )}
                  {baoBy?.[String(p.seat)] !== undefined && (
                    <span className="rounded bg-gold px-0.5 text-[9px] font-black text-ink">{t("包")}</span>
                  )}
                </div>
              </div>
              {onBao && canBao?.(p.seat) && (
                <button type="button" onClick={() => onBao(p.seat)}
                  aria-label={t("包 {who} 的胡", { who: name })}
                  className="pointer-events-auto absolute -top-1.5 -right-1.5 rounded-full border border-gold bg-[#10251e] px-1.5 py-0.5 text-[9px] font-black text-gold shadow">
                  {t("包")}
                </button>
              )}
            </div>
          </Abs>
        );
      })}
      <Compass g={g} view={view} roundNumber={roundNumber} clocks={clocks} />
      {effects.map((e) => {
        const rel = relSeat(e.seat, me);
        const pos = seatStamp(rel, g);
        const st = STAMP_TEXT[e.kind];
        return st ? (
          <Abs key={e.id} x={pos.x} y={pos.y} className={g.compact ? "scale-75" : ""}>
            <Stamp text={t(st.text)} colors={st.colors} />
          </Abs>
        ) : null;
      })}
    </div>
  );
}

function Compass({ g, view, roundNumber, clocks }: {
  g: TableLayout; view: GameView; roundNumber: number; clocks: Record<number, Clock>;
}) {
  const t = useT();
  const canChi = useGame((s) => s.legal.some((action) => action.action_type.startsWith("CHI")));
  const me = view.you ?? 0;
  const size = compassSize(g);
  // our own countdown wins; otherwise show whoever is on the clock
  const clock = clocks[me] ?? view.acting.map((s) => clocks[s]).find(Boolean);
  const left = clock?.left ?? null;
  const lastTick = useRef<number | null>(null);
  useEffect(() => {
    if (clock?.mine && left !== null && left > 0 && lastTick.current !== left) {
      if (canChi && left <= 10 && (left <= 5 || left % 2 === 0)) sfx.chiTick();
      else if (!canChi && left <= 5) sfx.tick();
    }
    lastTick.current = left;
  }, [left, clock?.mine, canChi]);
  const dice = view.dice ?? [2, 4, 6];
  const edges = [
    { rel: 2, position: "top-1 left-1/2 -translate-x-1/2", vertical: false },
    { rel: 0, position: "bottom-1 left-1/2 -translate-x-1/2", vertical: false },
    { rel: 3, position: "left-1 top-1/2 -translate-y-1/2", vertical: true },
    { rel: 1, position: "right-1 top-1/2 -translate-y-1/2", vertical: true },
  ];
  return (
    <Abs x={g.cx} y={g.cy}>
      <div data-dice-compass data-opening-seat={view.break_seat ?? ""}
        className="relative flex select-none items-center justify-center rounded-xl border border-[#d4af37]/80 bg-gradient-to-b from-[#0b291f] to-[#061812] shadow-[0_4px_20px_#000c]"
        style={{ width: size, height: size }}>
        {edges.map(({ rel, position, vertical }) => {
          const seat = (me + rel) % 4;
          const p = view.players[seat];
          const isTurn = view.turn === seat && view.phase !== "ENDED";
          const isDealer = view.dealer === seat;
          const isOpen = view.break_seat === seat;
          return (
            <div key={rel} className={`absolute z-20 flex items-center gap-[2px] ${vertical ? "flex-col" : "flex-row"} ${position}`}>
              <span className={`rounded-[3px] px-1 py-[2px] text-[10px] leading-none font-black ${isTurn
                ? "bg-[#00e5ff] text-[#041a13] shadow-[0_0_8px_#00e5ff]"
                : "bg-black/50 text-[#d4af37]"}`}>
                {windName(p.seat_wind)}
              </span>
              {isDealer && <span className="whitespace-nowrap rounded-[3px] border border-[#facc15]/50 bg-[#b91c1c] px-1 py-[2px] text-[9px] leading-none font-extrabold text-[#fde047]">
                莊{!vertical && view.dealer_streak > 0 ? `連${view.dealer_streak}` : ""}
              </span>}
              {isDealer && vertical && view.dealer_streak > 0 && <span className="rounded-[3px] bg-[#b91c1c] px-1 py-[2px] text-[9px] leading-none font-extrabold text-[#fde047]">連{view.dealer_streak}</span>}
              {isOpen && <span className="rounded-[3px] border border-[#fbbf24]/60 bg-[#d97706]/30 px-1 py-[2px] text-[9px] leading-none font-extrabold text-[#fbbf24]">開</span>}
            </div>
          );
        })}
        <div className="z-10 flex flex-col items-center gap-1">
          <span className="rounded border border-[#d4af37]/40 bg-[#133b2e]/90 px-1.5 py-[2px] text-[10px] leading-none font-extrabold tracking-wider text-[#fde68a]">
            {windName(view.round_wind)}{roundNumber}局
          </span>
          <div className="my-[1px] flex items-center gap-1" aria-label={`骰子 ${dice.join("、")}`}>
            {dice.map((face, i) => <MiniDie key={i} value={face} />)}
          </div>
          <span className={`text-[10px] leading-none font-bold tracking-tight ${
            (view.wall_remaining ?? 0) <= 16 ? "animate-pulse text-[#ff6b6b]" : "text-emerald-100/90"}`}>
            餘<strong className="mx-[1px] font-black text-[#00e5ff]">{view.wall_remaining ?? 0}</strong>張
          </span>
        </div>
        {left !== null && clock && <span className={`absolute -top-2 -right-2 z-30 rounded-full border-2 border-[#e9b925] bg-[#101b2b] px-1 text-xs font-black shadow-[0_3px_8px_#0009] ${left <= 5 ? "text-zhong" : "text-[#ffd04c]"}`}
          aria-label={t("剩餘 {n} 秒", { n: left })}>{left}秒</span>}
      </div>
    </Abs>
  );
}

const DIE_PIPS: Record<number, number[]> = {
  1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8],
  5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8],
};

function MiniDie({ value }: { value: number }) {
  return <span className="grid h-[19px] w-[19px] grid-cols-3 grid-rows-3 place-items-center rounded-[4px] border border-[#b8b09c] bg-[#faf8f2] p-[2px] shadow-[0_2px_0_#8c8470]" aria-hidden="true">
    {Array.from({ length: 9 }, (_, i) => <span key={i}
      className={`rounded-full ${DIE_PIPS[value]?.includes(i)
        ? value === 1 ? "h-[5px] w-[5px] bg-[#dc2626]"
          : value === 4 ? "h-[3px] w-[3px] bg-[#dc2626]" : "h-[3px] w-[3px] bg-[#1e293b]"
        : "invisible h-[3px] w-[3px]"}`} />)}
  </span>;
}
