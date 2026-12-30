"use client";

import { Mic } from "lucide-react";
import { useGame } from "@/store/gameStore";

export function VoiceBubble({ names }: { names: string[] }) {
  const mySeat = useGame(s => s.seat);
  const activeSeat = useGame(s => s.voicePlayingSeat ?? s.rtcSeat ?? s.liveSeat);
  if (activeSeat === null || activeSeat === mySeat) return null;
  return <div role="status"
    className="absolute left-1/2 top-20 z-30 flex -translate-x-1/2 items-center gap-2 rounded-2xl border border-gold/70 bg-felt-deep/95 px-4 py-2 text-sm font-bold text-gold shadow-xl">
    <Mic size={18} className="animate-pulse" aria-hidden="true" />
    <span>{names[activeSeat] ?? "玩家"}</span>
    <span className="flex h-4 items-center gap-0.5" aria-hidden="true">
      {[1, 2, 3, 2, 1].map((height, i) => <span key={i} className="w-0.5 animate-pulse rounded bg-gold"
        style={{ height: `${height * 4}px`, animationDelay: `${i * 100}ms` }} />)}
    </span>
  </div>;
}
