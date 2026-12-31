"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";
import { TileImage } from "@/components/Hand/TileImage";
import { useTableStyle, restoreStyle, tableCloths } from "@/lib/tableStyle";
import { TABLE_CLOTHS } from "@/lib/cosmetics";
import { splitLevel, useT } from "@/lib/i18n";
import type { GameView } from "@/lib/protocol";
import { sfx } from "@/lib/sfx";
import { type TableLayout, relSeat, seatCorner, seatStamp, tableLayout } from "@/lib/tableLayout";
import { windName } from "@/lib/tiles";
import { useAccount } from "@/store/accountStore";
import { useGame } from "@/store/gameStore";

/** Tracks the size of the table area so the DOM layers line up with the Pixi canvas.
 * Returns a callback ref: the table element only appears once the game starts. */
export function useTableLayout(handSize: 13 | 16 = 16): [(el: HTMLElement | null) => void, TableLayout | null] {
  const depth = useTableStyle(s => s.depth);
  useEffect(restoreStyle, []);
  const [el, setEl] = useState<HTMLElement | null>(null);
  const [g, setG] = useState<TableLayout | null>(null);
  useEffect(() => {
    if (!el) return;
    const update = () => setG(tableLayout(el.clientWidth, el.clientHeight, handSize, depth));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, [el, handSize, depth]);
  return [setEl, g];
}

/** One continuous tabletop under the walls, players and our hand. */
export function TableFelt({ g }: { g: TableLayout }) {
  const { depth, cloth: custom } = useTableStyle();
  const cloth = useAccount((s) => s.profile?.equipped.table) ?? "emerald";
  const [a, b] = tableCloths[custom ?? (depth ? "sandalwood" : cloth)] ?? TABLE_CLOTHS.emerald;
  if (depth) {
    const W = g.W, H = g.H;
    const top = W * (g.portrait ? .07 : .12);
    const rail = Math.max(7, Math.min(19, W * .016));
    const shape = (inset: number) => `M ${top+inset},${inset+2} H ${W-top-inset} L ${W-inset},${H-inset-12} Q ${W-inset},${H-inset} ${W-inset-12},${H-inset} H ${inset+12} Q ${inset},${H-inset} ${inset},${H-inset-12} Z`;
    return <div data-table-felt aria-hidden="true" className="palace-table">
      <svg width="100%" height="100%" viewBox={`0 0 ${W} ${H}`} className="absolute inset-0">
        <defs>
          <linearGradient id="palace-wood" x2=".25" y2="1">
            <stop stopColor="#bd4d32"/><stop offset=".18" stopColor="#5e1f17"/>
            <stop offset=".6" stopColor="#8f3725"/><stop offset="1" stopColor="#431713"/>
          </linearGradient>
          <radialGradient id="palace-felt" cx=".48" cy=".25" r=".86">
            <stop stopColor={a}/><stop offset="1" stopColor={b}/>
          </radialGradient>
          <pattern id="palace-grain" width="97" height="7" patternUnits="userSpaceOnUse">
            <path d="M0 2 Q24 0 48 2 T97 2 M9 6 H73" stroke="#34160e" strokeOpacity=".1" fill="none"/>
          </pattern>
          <pattern id="palace-key" width="36" height="15" patternUnits="userSpaceOnUse">
            <path d="M0 14V1H28V11H8V5H20V8" stroke="#edba64" strokeWidth="1" fill="none" opacity=".5"/>
          </pattern>
          <filter id="palace-shadow" x="-.1" y="-.1" width="1.2" height="1.3">
            <feDropShadow dy="6" stdDeviation="5" floodOpacity=".65"/>
          </filter>
        </defs>
        <path d={shape(1)} fill="url(#palace-wood)" stroke="#daa366" strokeWidth="2" filter="url(#palace-shadow)"/>
        <path d={shape(rail*.65)} fill="none" stroke="#e4a25b" strokeOpacity=".5"/>
        <path d={shape(rail)} fill="url(#palace-felt)" stroke="#542b1b" strokeWidth="4"/>
        <path d={shape(rail)} fill="url(#palace-grain)"/>
        <path d={shape(rail+6)} fill="none" stroke="#78512e" strokeWidth="1.3" opacity=".7"/>
        <path d={shape(rail+10)} fill="none" stroke="#f7dc9c" strokeWidth="1" opacity=".55"/>
        <path d={`M20 ${H-rail*.65} H${W-20}`} stroke="url(#palace-key)" strokeWidth="13"/>
        {[0,1,2,3].map(i=><g key={i} transform={`translate(${i%2 ? W-(i<2 ? top : 0)-rail-13 : (i<2 ? top : 0)+rail+13},${i<2 ? rail+15 : H-rail-17}) scale(${i%2?-1:1},${i<2?1:-1})`}>
          <path d="M0 67V0H67 M5 55V5H55 M0 20H30V30H20V0 M10 10H20V20H10Z M37 5L43 11L49 5" fill="none" stroke="#79512f" strokeWidth="2" opacity=".6"/>
        </g>)}
      </svg>
    </div>;
  }
  const rim = 3;
  return (
    <div data-table-felt aria-hidden="true" className="pointer-events-none absolute rounded-[20px] border border-[#b99755]"
      style={{
        left: 4, top: 4, width: g.W - 8, height: g.H - 8,
        background: "linear-gradient(90deg, #4e2110, #713514 50%, #4e2110)",
        boxShadow: "0 7px 0 #28100a, 0 16px 24px #000a, inset 0 2px 0 #e48b35aa",
      }}>
      <div className="absolute overflow-hidden rounded-[16px] border-2 border-[#2b804e]"
        style={{
          inset: rim,
          backgroundColor: a,
          backgroundImage: `linear-gradient(#ffffff07 1px, transparent 1px), linear-gradient(90deg, #ffffff07 1px, transparent 1px), radial-gradient(ellipse at 50% 45%, ${a}, ${b})`,
          backgroundSize: "33px 33px, 33px 33px, auto",
          boxShadow: "inset 0 0 0 6px #063723, inset 0 0 55px #001f16cc",
        }}>
        <div className="absolute inset-1 rounded-[12px] border border-[#9d612b]/55" />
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

/** Seat panels, the centre compass and call stamps, drawn over the canvas. */
export function TableHud({ g, view, names, roundNumber = 1, timeLimit = null,
  canBao, onBao }: {
  g: TableLayout; view: GameView; names: string[]; roundNumber?: number; timeLimit?: number | null;
  /** whether this seat may still be covered by me */
  canBao?: (seat: number) => boolean;
  onBao?: (seat: number) => void;
}) {
  const t = useT();
  const effects = useGame((s) => s.effects);
  const title = useTableStyle(s => s.title);
  const sender = useGame(s => s.sender);
  const room = useGame(s => s.room);
  const seat = useGame(s => s.seat);
  const person = seat === null ? undefined : room?.seats[seat];
  const personal = person && !person.is_bot ? (person.title ?? "") : null;
  const privateRoom = room?.type === "PRIVATE";
  useEffect(() => {
    if (!sender || !privateRoom || personal === null || personal === title.trim()) return;
    const timer = setTimeout(() => sender({type:"SET_TITLE", payload:{title:title.trim()}}), 450);
    return () => clearTimeout(timer);
  }, [sender, privateRoom, personal, title]);
  const clocks = useTurnClock(view, timeLimit);
  const me = view.you ?? 0;
  return (
    <div className="pointer-events-none absolute inset-0">
      {view.players.map((p) => {
        const rel = relSeat(p.seat, me);
        const pos = seatCorner(rel, g);
        const acting = view.acting.includes(p.seat) && view.phase !== "ENDED";
        const clock = acting ? clocks[p.seat] : undefined;
        const badge = view.you === p.seat ? title : room?.seats[p.seat]?.title;
        const name = names[p.seat] ?? `#${p.seat + 1}`;
        return (
          <Abs key={p.seat} x={pos.x} y={pos.y}>
            <div data-seat-panel={rel} aria-label={name} className={`table-seat-card relative flex items-center gap-1.5 rounded-lg px-1.5 py-1 transition-colors duration-300 ${
              acting ? "ring-2 ring-[#e5b760]" : ""}`} style={{ width: g.panel, height: g.compact ? 32 : 38,
                transform: !g.portrait && rel % 2 ? `rotate(${rel === 3 ? 90 : -90}deg)` : undefined }}>
              <div className="min-w-0 flex-1 leading-tight">
                <div className="flex items-center gap-0.5">
                  <span className="rounded bg-ivory/90 px-0.5 text-[10px] font-black text-ink">{windName(p.seat_wind)}</span>
                  <span className="min-w-0 flex-1 truncate text-[11px] font-bold" title={name}>{splitLevel(name).base}</span>
                  {clock && !clock.mine && (
                    <span className={`tabular text-[10px] font-black ${clock.left <= 5 ? "text-zhong" : "text-cyan"}`}>{clock.left}</span>
                  )}
                </div>
                <div className="flex items-center gap-0.5 whitespace-nowrap">
                  <span className={`tabular min-w-0 truncate text-[11px] font-black ${p.score > 0 ? "text-jade" : p.score < 0 ? "text-zhong" : "text-mist"}`}>
                    {p.score > 0 ? `+${p.score}` : p.score}
                  </span>
                  {view.dealer === p.seat && <span className="rounded bg-zhong px-0.5 text-[9px] font-black">{t("莊")}</span>}
                  {view.break_seat === p.seat && <span className="rounded bg-gold px-0.5 text-[9px] font-black text-ink">開牌</span>}
                  {badge && <span className="min-w-0 truncate text-[9px] text-[#f5cb78]" title={badge}>{badge}</span>}
                  {p.declared_ting && <span className="rounded bg-pink px-0.5 text-[9px] font-black">{t("MIGI")}</span>}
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
  const size = g.compass;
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
  const latest = useGame(s => s.effects.at(-1));
  const flash = latest && (latest.kind === "DISCARD" || latest.kind === "TING")
    && latest.tile != null && view.last_discard?.[0] === latest.seat && view.last_discard[1] === latest.tile;
  const preview = (width: number) => flash && latest ? (
    <div key={latest.id} className="flex items-center gap-1 text-xs font-bold text-gold" role="status">
      {windName(view.players[latest.seat].seat_wind)}
      <TileImage id={latest.tile} width={width} className="rounded-sm shadow-[0_0_8px_#ffca48aa]" />
    </div>
  ) : null;
  const dice = view.dice ?? [2, 4, 6];
  if (size < 106 && g.middle >= 148) {
    const wind = (rel: number) => {
      const seat = (me + rel) % 4;
      return <span className={view.turn === seat ? "text-cyan" : "text-gold"}>
        {windName(view.players[seat].seat_wind)}
        {seat === view.dealer && <b className="text-red-300">莊{view.dealer_streak || ""}</b>}
        {seat === view.break_seat && "開"}
      </span>;
    };
    return <Abs x={g.cx} y={g.cy}>
      <div data-dice-compass data-opening-seat={view.break_seat ?? ""}
        className="grid grid-cols-[1fr_auto_1fr] items-center justify-items-center rounded-xl border border-gold/60 bg-[#09221e] text-[10px] font-bold shadow-lg"
        style={{width: Math.min(196, g.middle - 6), height: Math.max(58, size), transform: `scale(${Math.min(1, size / 58)})`}}>
        <span>{windName(view.round_wind)}{roundNumber}局</span>{wind(2)}
        <span className="text-gold">{left !== null && `${left}秒`}</span>
        {wind(3)}{preview(19) ?? <div className="flex gap-1" aria-label={`骰子 ${dice.join("、")}`}>
          {dice.map((face, i) => <MiniDie key={i} value={face} />)}
        </div>}{wind(1)}
        <span />{wind(0)}<span>餘 {view.wall_remaining ?? view.drawable}</span>
      </div>
    </Abs>;
  }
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
        style={{ width: 132, height: 132, transform: `scale(${size / 132})` }}>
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
          {preview(34) ?? <div className="my-[1px] flex items-center gap-1" aria-label={`骰子 ${dice.join("、")}`}>
            {dice.map((face, i) => <MiniDie key={i} value={face} />)}
          </div>}
          <span className={`text-[10px] leading-none font-bold tracking-tight ${
            (view.wall_remaining ?? view.drawable) <= 16 ? "animate-pulse text-[#ff6b6b]" : "text-emerald-100/90"}`}>
            餘<strong className="mx-[1px] font-black text-[#00e5ff]">{view.wall_remaining ?? view.drawable}</strong>張
          </span>
        </div>
        {left !== null && clock && <span className={`absolute top-0 right-0 z-30 rounded-full border-2 border-[#e9b925] bg-[#101b2b] px-1 text-xs font-black shadow-[0_3px_8px_#0009] ${left <= 5 ? "text-zhong" : "text-[#ffd04c]"}`}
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
