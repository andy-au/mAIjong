"use client";
import { gameFor } from "@/lib/rulesets";
import { HostControls } from "@/components/HUD/HostControls";
import { Invite } from "@/components/HUD/Invite";

import { useEffect, useMemo, useState } from "react";
import { PlayerBar } from "@/components/Account/PlayerBar";
import { Avatar } from "@/components/Game/Avatar";
import { GameButton } from "@/components/Game/GameButton";
import { rooms } from "@/lib/api";
import { localName, useT } from "@/lib/i18n";
import type { RoomInfo } from "@/lib/protocol";
import { sfx } from "@/lib/sfx";

const LEVEL = ["", "初學", "入門", "普通", "進階", "高手"];

export function WaitingRoom({ room, seat }: { room: RoomInfo; seat: number | null }) {
  const t = useT();
  const game = gameFor(room.config);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      await rooms.start(room.room_id);
    } catch (e) {
      sfx.error();
      setError(e instanceof Error ? e.message : t("無法開始"));
      setBusy(false);
    }
  };
  const link = typeof window !== "undefined" ? window.location.href : "";
  const quick = room.type === "QUICK";
  // a fresh deadline each time the server reports how long is left (no clock comparison)
  const fillAt = useMemo(() => (room.fill_in != null ? Date.now() + room.fill_in * 1000 : null), [room]);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (fillAt === null) return;
    const id = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(id);
  }, [fillAt]);
  const left = fillAt === null ? null : Math.max(0, Math.ceil((fillAt - now) / 1000));
  return (
    <main className="mx-auto max-w-3xl px-4 pt-4 pb-12 sm:px-8">
      <header className="flex justify-end"><PlayerBar compact /></header>
      <section className="panel mt-8 animate-pop-in p-6 sm:p-8">
        <h1 className="font-display text-5xl font-black">{quick ? t("配對中…") : t("等待開局")}</h1>
        <p className="mt-2 font-bold text-gold">{t(game.label)}・{game.settings === "hong_kong"
          ? t("{min} 番起糊", { min: room.config.hk_min_faan }) : t("台數制")}</p>
        <p className="mt-2 text-mist">
          {quick
            ? left !== null && left > 0
              ? t("正在找實力相近的玩家；{n} 秒後由 AI 補滿空位。", { n: left })
              : t("沒有等到其他玩家，AI 正在入座。")
            : t("把房間碼給朋友，或直接開始，空位會由 AI 補上。")}
        </p>
        {quick && left !== null && (
          <div className="mt-4 h-2 overflow-hidden rounded-full bg-black/30" aria-hidden="true">
            <div className="h-full rounded-full bg-gradient-to-r from-gold to-amber transition-[width] duration-500"
              style={{ width: `${Math.min(100, (left / 30) * 100)}%` }} />
          </div>
        )}
        {!quick && <div className="mt-6 flex flex-wrap items-center gap-4">
          <span className="tabular rounded-2xl bg-black/30 px-5 py-2 font-display text-5xl font-black tracking-[0.18em] text-gold">
            {room.code}
          </span>
          <Invite room={room} />
          <HostControls />
          <GameButton variant="ghost" size="sm" onClick={() => {
            navigator.clipboard?.writeText(link).then(() => setCopied(true));
          }}>
            {copied ? t("已複製連結") : t("複製邀請連結")}
          </GameButton>
        </div>}
        {game.settings === "hong_kong" ?
          <div className="mt-5 rounded-xl border border-white/10 bg-black/20 p-3 text-sm text-ivory-dim">
            <span className="font-bold text-ivory">{t("港牌設定")}</span>
            <p className="mt-1">{t("{min} 番起糊・{max} 番封頂・{mode}", {
              min: room.config.hk_min_faan, max: room.config.hk_max_faan,
              mode: t(room.config.hk_scoring === "half" ? "半辣" : room.config.hk_scoring === "full" ? "全辣" : "自訂逐番分數"),
            })}</p>
            <p>{t("花牌：{flowers}・門清番：{closed}", {
              flowers: t(room.config.hk_flowers ? "開啟" : "關閉"),
              closed: t(room.config.hk_closed_faan ? "開啟" : "關閉"),
            })}</p>
            {room.config.hk_scoring === "custom" ? <p>{t("各番分數：{points}", {
              points: room.config.hk_custom_points.slice(room.config.hk_min_faan - 1, room.config.hk_max_faan)
                .map((points, i) => `${i + room.config.hk_min_faan}→${points}`).join("、"),
            })}</p> : <p>{t("起糊每家 {n} 分", { n: room.config.hk_min_points })}</p>}
          </div> : !quick && <div className="mt-5 rounded-xl border border-white/10 bg-black/20 p-3 text-sm text-ivory-dim">
          <span className="font-bold text-ivory">{t("台牌設定")}</span>
          <p className="mt-1">{t("底分 {base}・每台 {tai} 分", {
            base: room.config.base_points, tai: room.config.tai_points,
          })}</p>
          <p>{t("MIGI：{mode}・嚦咕：{ligu}", {
            mode: t(room.config.migi_rounds === 1 ? "頭圈" : room.config.migi_rounds === 2 ? "頭二圈" : "關閉"),
            ligu: t(room.config.ligu ? "開啟" : "關閉"),
          })}</p>
        </div>}
        <ul className="mt-6 grid gap-3 sm:grid-cols-2">
          {room.seats.map((s, i) => (
            <li key={i} className={`flex animate-rise items-center gap-3 rounded-2xl p-3 ${seat === i ? "bg-gold/15 ring-1 ring-gold/60" : "bg-black/20"}`}
              style={{ animationDelay: `${i * 70}ms` }}>
              {s ? <Avatar name={s.name} size={40} /> : (
                <span className="flex size-[48px] items-center justify-center rounded-full border-2 border-dashed border-white/25 text-mist">?</span>
              )}
              <span className="flex-1">
                <span className="block text-sm text-mist">{t("座位 {n}", { n: i + 1 })}{seat === i ? t("（你）") : ""}</span>
                <span className="block font-black">
                  {s === null ? t("空位") : s.is_bot ? t("AI {level}", { level: t(LEVEL[s.bot_level ?? 3]) }) : localName(s.name)}
                </span>
              </span>
            </li>
          ))}
        </ul>
        {error && <p role="alert" className="mt-4 animate-wiggle font-bold text-zhong">{error}</p>}
        <GameButton size="xl" className="mt-8 w-full" onClick={start} disabled={busy || (!quick && room.host_seat != null && room.host_seat !== seat)}>
          {busy ? t("開局中…") : quick ? t("不等了，直接和 AI 開打") : t("開始")}
        </GameButton>
      </section>
    </main>
  );
}
