"use client";

import { useEffect, useRef, useState } from "react";
import { Mic } from "lucide-react";
import { useGame } from "@/store/gameStore";
import { useT } from "@/lib/i18n";

type PlayingVoice = { seat: number; audio: HTMLAudioElement };

export function VoiceBubble({ names }: { names: string[] }) {
  const t = useT();
  const last = useGame((s) => s.chat.findLast((line) => Boolean(line.audio)));
  const mySeat = useGame((s) => s.seat);
  const manualSeat = useGame((s) => s.voicePlayingSeat);
  const [playing, setPlaying] = useState<PlayingVoice | null>(null);
  const seen = useRef<number | null>(null);

  useEffect(() => {
    if (!last?.audio || !last.mime || last.seat === mySeat || last.at === seen.current) return;
    seen.current = last.at;
    const audio = new Audio(`data:${last.mime};base64,${last.audio}`);
    audio.onended = () => setPlaying((current) => current?.audio === audio ? null : current);
    audio.onerror = () => setPlaying((current) => current?.audio === audio ? null : current);
    setPlaying({ seat: last.seat, audio });
    void audio.play().catch(() => { /* tap the bubble if autoplay is blocked */ });
    return () => { audio.pause(); audio.onended = null; audio.onerror = null; };
  }, [last, mySeat]);

  const activeSeat = manualSeat !== null && manualSeat !== mySeat ? manualSeat : playing?.seat;
  if (activeSeat === undefined || activeSeat === null) return null;
  return <button type="button" onClick={() => { if (playing) void playing.audio.play(); }}
    aria-label={t("{who} 的語音，點擊播放", { who: names[activeSeat] ?? t("玩家") })}
    className="absolute left-1/2 top-20 z-30 flex -translate-x-1/2 items-center gap-2 rounded-2xl border border-gold/70 bg-felt-deep/95 px-4 py-2 text-sm font-bold text-gold shadow-xl">
    <Mic size={18} className="animate-pulse" aria-hidden="true" />
    <span>{names[activeSeat] ?? t("玩家")}</span>
    <span className="flex h-4 items-center gap-0.5" aria-hidden="true">
      {[1, 2, 3, 2, 1].map((height, i) => <span key={i} className="w-0.5 animate-pulse rounded bg-gold"
        style={{ height: `${height * 4}px`, animationDelay: `${i * 100}ms` }} />)}
    </span>
  </button>;
}
