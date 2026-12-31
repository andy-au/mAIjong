"use client";
import { gameFor } from "@/lib/rulesets";
import { ActionRestrictions } from "./ActionRestrictions";

import { chiOrder } from "@/lib/chi";

import { GameButton } from "@/components/Game/GameButton";
import { TileImage } from "@/components/Hand/TileImage";
import { useT } from "@/lib/i18n";
import type { Action } from "@/lib/protocol";
import { tileName } from "@/lib/tiles";
import { useGame } from "@/store/gameStore";

const CHI_OFFSETS: Record<string, [number, number, number]> = {
  CHI_LOW: [-2, -1, 0],
  CHI_MID: [-1, 0, 1],
  CHI_HIGH: [0, 1, 2],
};

/** After calling MIGI, the waits and copies left stay on screen. */
export function ReadyWaits() {
  const t = useT();
  const me = useGame((s) => (s.view && s.view.you !== null ? s.view.players[s.view.you] : null));
  const ended = useGame((s) => s.view?.phase === "ENDED");
  if (!me?.declared_ting || !me.waits?.length || ended) return null;
  const total = me.waits.reduce((n, [, left]) => n + left, 0);
  return (
    <div className="panel flex animate-pop-in items-center gap-2 px-3 py-2" role="status" aria-label={t("MIGI 中")}>
      <span className="rounded-md bg-pink px-1.5 text-sm font-black">{t("MIGI 中")}</span>
      {me.waits.map(([w, left]) => (
        <span key={w} className="flex flex-col items-center">
          <TileImage id={w} width={24} />
          <span className={`tabular text-xs font-black ${left === 0 ? "text-zhong" : "text-ivory"}`}>×{left}</span>
        </span>
      ))}
      <span className="text-xs text-mist">{t("共 {n} 張", { n: total })}</span>
    </div>
  );
}

export function ActionBar() {
  const legal = useGame((s) => s.legal);
  const selected = useGame((s) => s.selected);
  const view = useGame((s) => s.view);
  const act = useGame((s) => s.act);
  const t = useT();
  if (!view) return null;

  const discardPhase = view.phase === "DISCARD";
  const find = (type: Action["action_type"], tile: number | null = null) =>
    legal.find((a) => a.action_type === type && (tile === null || a.tile === tile));
  const hu = find("HU");
  const pass = find("PASS");
  const pon = find("PON");
  const kongs = legal.filter((a) => a.action_type === "KONG");
  const chis = legal.filter((a) => a.action_type.startsWith("CHI"));
  const ting = selected !== null ? find("TING", selected) : undefined;
  const lastTile = view.last_discard?.[1] ?? null;
  const chiChoices = chis.length > 0 && lastTile !== null ? chis : [];

  return (
    <div className="flex flex-wrap items-end justify-end gap-1.5 sm:gap-3" role="group" aria-label={t("可執行的動作")}>
      <ActionRestrictions />
      {chiChoices.length > 0 ? chiChoices.map((action) => (
        <button key={action.action_type} type="button"
          onClick={() => act(action)}
          aria-label={t("吃 {tiles}", { tiles: chiOrder(CHI_OFFSETS[action.action_type], 0, gameFor(view).center_claim).map((offset) => tileName((lastTile as number) + offset)).join("、") })}
          className="table-call-btn chi-sequence-btn flex min-h-12 items-center gap-1.5 rounded-xl border-2 border-sky-300/70 bg-felt-deep px-2 py-1.5 text-ivory shadow-[0_3px_0_#173e67] transition hover:border-sky-200 hover:bg-sky-900/70 active:translate-y-0.5 active:shadow-none">
          <span className="text-sm font-black text-sky-200">{t("吃")}</span>
          <span className="flex items-end gap-0.5">
            {chiOrder(CHI_OFFSETS[action.action_type], 0, gameFor(view).center_claim).map((offset) => <span key={offset} className={offset === 0 ? "rounded-sm ring-2 ring-gold" : ""}>
              <TileImage id={(lastTile as number) + offset} width={30} />
            </span>)}
          </span>
        </button>
      )) : null}
      {pon && (
        <GameButton variant="green" size="sm" aria-keyshortcuts="P" className="table-call-btn animate-pop-in" onClick={() => act(pon)}>
          {t("碰")}
        </GameButton>
      )}
      {kongs.map((a) => (
        <GameButton key={a.tile} variant="green" size="sm" aria-keyshortcuts="K" aria-label={t("槓 {tile}", { tile: tileName(a.tile as number) })}
          className="table-call-btn animate-pop-in"
          onClick={() => act(a)}>
          {t("槓")}{kongs.length > 1 && <small>{tileName(a.tile as number)}</small>}
        </GameButton>
      ))}
      {ting && (
        <GameButton variant="pink" size="lg" aria-keyshortcuts="T" className="animate-pop-in" onClick={() => act(ting)}>
          {t("MIGI（打出 {tile}）", { tile: tileName(selected as number) })}
        </GameButton>
      )}
      {pass && (
        <GameButton variant="ghost" size="sm" aria-keyshortcuts="X" className="table-call-btn" onClick={() => act(pass)}>
          {t("過")}
        </GameButton>
      )}
      {hu && (
        <GameButton variant="primary" size="sm" aria-keyshortcuts="H" className="table-call-btn animate-pulse-glow"
          onClick={() => act(hu)}>
          {discardPhase ? t("自摸") : t("胡")}
        </GameButton>
      )}
    </div>
  );
}
