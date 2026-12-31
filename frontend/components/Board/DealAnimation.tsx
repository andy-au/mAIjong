"use client";

import { useEffect, useState } from "react";
import { type TableLayout, relSeat } from "@/lib/tableLayout";
import { finishes, useTableStyle } from "@/lib/tableStyle";
import { TILE_BACKS, tileBack } from "@/lib/tilePainter";
import { useGame } from "@/store/gameStore";

const PIPS: Record<number, number[]> = {
  1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8],
  5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8],
};

function Die({ value, rolling, index, compact }: {
  value: number; rolling: boolean; index: number; compact: boolean;
}) {
  const size = compact ? 38 : 56;
  return <span className={`grid grid-cols-3 grid-rows-3 gap-0.5 rounded-xl border-2 border-[#ddd] bg-[#fffdf2] p-1.5 shadow-[0_7px_0_#aaa,0_12px_15px_#0008] ${rolling ? "dice-tumble" : ""}`}
    style={{ width: size, height: size, animationDelay: `${index * 100}ms` }} aria-hidden="true">
    {Array.from({ length: 9 }, (_, dot) => <span key={dot}
      className={`rounded-full ${PIPS[value]?.includes(dot) ? dot === 4 ? "bg-red-600" : "bg-ink" : "bg-transparent"}`} />)}
  </span>;
}

function packetTarget(rel: number, g: TableLayout): { x: number; y: number } {
  return [
    { x: g.cx, y: g.H - g.handH - g.handBottom },
    { x: g.cx + g.playW * 0.47, y: g.cy },
    { x: g.cx, y: g.topY },
    { x: g.cx - g.playW * 0.47, y: g.cy },
  ][rel];
}

export function DealAnimation({ g, names }: { g: TableLayout | null; names: string[] }) {
  const {depth, back} = useTableStyle();
  const colors = (depth ? finishes : TILE_BACKS)[back ?? (depth ? "rouge" : tileBack())];
  const deal = useGame((s) => s.dealAnimation);
  const view = useGame((s) => s.view);
  const [elapsed, setElapsed] = useState(0);
  const [faces, setFaces] = useState<[number, number, number]>([1, 2, 3]);

  useEffect(() => {
    if (!deal) return;
    const tick = () => {
      const ms = Date.now() - deal.at;
      setElapsed(ms);
      if (ms < 850) setFaces([1 + Math.floor(Math.random() * 6),
        1 + Math.floor(Math.random() * 6), 1 + Math.floor(Math.random() * 6)]);
      else setFaces(deal.dice);
      const step = ms < 1000 ? 0 : Math.min(5, Math.floor((ms - 1000) / 480) + 1);
      if (useGame.getState().dealStep !== step) useGame.getState().setDealStep(step);
      if (ms >= 3650) useGame.getState().finishDeal();
    };
    tick();
    const timer = setInterval(tick, 75);
    return () => clearInterval(timer);
  }, [deal]);

  if (!deal || !view || !g) return null;
  const rolling = elapsed < 850;
  const diceStage = elapsed < 1000;
  const step = Math.min(5, Math.max(1, Math.floor((elapsed - 1000) / 480) + 1));
  const source = { x: g.cx, y: g.cy };
  const handSize = view.hand_size ?? 16;
  const packetSize = step === 5 || (step === 4 && handSize === 13) ? 1 : 4;
  const recipients = step === 5 ? [view.dealer] : Array.from({ length: 4 }, (_, i) => (view.dealer + i) % 4);
  const opener = names[deal.breakSeat] ?? `座位 ${deal.breakSeat + 1}`;

  return <div aria-live="polite" className="pointer-events-none absolute inset-0 z-20">
    {diceStage && <div className="absolute inset-0 bg-black/20">
      <div aria-hidden="true" className="absolute" style={{left:g.cx,top:g.cy}}>
        {Array.from({length:24}, (_,i) => {
          const angle = i * Math.PI / 12;
          return <span key={i} className="mix-tile absolute" style={{
            background:`linear-gradient(135deg,${colors})`,
            "--x": Math.cos(angle) * Math.min(g.playW*.39, 195) + "px",
            "--y": Math.sin(angle) * Math.min(g.L*.45, 120) + "px",
            "--spin": (i%2 ? 1 : -1) * (80 + i*5) + "deg", animationDelay:i%4*35+"ms",
          } as React.CSSProperties}/>;
        })}
      </div>
    </div>}
    <div className="absolute flex -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-3"
      style={{ left: g.cx, top: diceStage ? g.cy : g.cy - g.L * 0.26 }}>
      <div className="flex gap-3" aria-label={`骰子 ${deal.dice.join("、")}，共 ${deal.dice.reduce((a, b) => a + b, 0)} 點`}>
        {faces.map((value, i) => <Die key={i} value={value} rolling={rolling} index={i} compact={g.compact} />)}
      </div>
      <strong className="rounded-full border border-gold/50 bg-felt-deep/90 px-4 py-1.5 text-center text-sm text-gold shadow-xl sm:text-base">
        {diceStage ? "莊家擲骰…" : `由 ${opener} 開牌 · ${deal.dice.reduce((a, b) => a + b, 0)} 點`}
      </strong>
    </div>
    {!diceStage && recipients.map((seat, index) => {
      const target = packetTarget(relSeat(seat, view.you ?? 0), g);
      return <div key={`${step}-${seat}`} className="deal-packet absolute flex gap-0.5"
        style={{ left: target.x, top: target.y, animationDelay: `${index * 90}ms`,
          ["--from-x" as string]: `${source.x - target.x}px`,
          ["--from-y" as string]: `${source.y - target.y}px` }} aria-hidden="true">
        {Array.from({ length: packetSize }, (_, i) => <span key={i}
          className="mix-tile" style={{background:`linear-gradient(135deg,${colors})`}} />)}
      </div>;
    })}
  </div>;
}
