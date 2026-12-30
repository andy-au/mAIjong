"use client";

import { useEffect, useRef, useState } from "react";
import { useT } from "@/lib/i18n";
import { useGame } from "@/store/gameStore";

export function SidePanel({ names }: { names: string[] }) {
  const log = useGame((s) => s.log);
  const chat = useGame((s) => s.chat);
  const sendChat = useGame((s) => s.sendChat);
  const setVoicePlayingSeat = useGame((s) => s.setVoicePlayingSeat);
  const t = useT();
  const [tab, setTab] = useState<"log" | "chat">("log");
  const [text, setText] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [log, chat, tab]);
  useEffect(() => () => setVoicePlayingSeat(null), [setVoicePlayingSeat]);

  return (
    <aside className="flex h-full flex-col rounded-xl border border-felt-line bg-felt-deep/80 text-sm">
      <div className="flex border-b border-felt-line" role="tablist">
        {(["log", "chat"] as const).map((tb) => (
          <button key={tb} role="tab" aria-selected={tab === tb} onClick={() => setTab(tb)}
            className={`flex-1 py-2 ${tab === tb ? "text-ivory" : "text-mist"}`}>
            {tb === "log" ? t("牌局紀錄") : `${t("聊天")}${chat.length ? ` (${chat.length})` : ""}`}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-3 py-2">
        {tab === "log"
          ? log.map((l, i) => <p key={i} className="py-0.5 text-mist">{l}</p>)
          : chat.map((c, i) => (
            <div key={i} className="py-0.5"><span className="text-mist">{t("{user}：", { user: names[c.seat] })}</span>{c.audio && c.mime
              ? <audio controls preload="none" className="mt-1 h-9 w-full" src={`data:${c.mime};base64,${c.audio}`} aria-label="語音訊息"
                  onPlay={() => setVoicePlayingSeat(c.seat)} onPause={() => setVoicePlayingSeat(null)}
                  onEnded={() => setVoicePlayingSeat(null)} />
              : c.message}</div>
          ))}
        <div ref={endRef} />
      </div>
      {tab === "chat" && (
        <form className="flex flex-wrap gap-2 border-t border-felt-line p-2" onSubmit={(e) => {
          e.preventDefault();
          sendChat(text);
          setText("");
        }}>
          <div className="flex w-full flex-wrap gap-1">
            {["😂","👍","快啲啦","靚牌","好運"].map(phrase =>
              <button type="button" key={phrase} className="rounded-lg bg-white/10 px-2 py-2"
                onClick={() => sendChat(phrase)}>{phrase}</button>)}
          </div>
          <input value={text} onChange={(e) => setText(e.target.value.slice(0, 200))} aria-label={t("聊天訊息")}
            className="min-w-0 flex-1 rounded-md border border-felt-line bg-felt px-2 py-1.5" placeholder={t("說點什麼")} />
          <button className="rounded-md border border-ivory/30 px-3">{t("送出")}</button>
        </form>
      )}
    </aside>
  );
}
