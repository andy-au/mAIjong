"use client";

import { GameButton } from "@/components/Game/GameButton";
import { TileImage } from "@/components/Hand/TileImage";
import { HintButton } from "@/components/HUD/HintPanel";
import { useT } from "@/lib/i18n";
import type { Action } from "@/lib/protocol";
import { tileName } from "@/lib/tiles";
import { useGame } from "@/store/gameStore";

const CHI_OFFSETS: Record<string, [number, number, number]> = {
  CHI_LOW: [-2, -1, 0],
  CHI_MID: [-1, 0, 1],
  CHI_HIGH: [0, 1, 2],
};

/** Tiles the hand would wait on after discarding the selected tile, with copies left. */
function WaitsPreview({ tile }: { tile: number }) {
  const t = useT();
  const waits = useGame((s) => s.waits[String(tile)]);
  if (!waits?.length) return null;
  const total = waits.reduce((n, [, left]) => n + left, 0);
  return (
    <div className="panel flex animate-pop-in items-center gap-2 px-3 py-2" aria-live="polite">
      <span className="text-sm font-black text-jade">{t("聽")}</span>
      {waits.map(([w, left]) => (
        <span key={w} className="flex flex-col items-center">
          <TileImage id={w} width={26} />
          <span className={`tabular text-xs font-black ${left === 0 ? "text-zhong" : "text-ivory"}`}>×{left}</span>
        </span>
      ))}
      <span className="text-xs text-mist">{t("共 {n} 張", { n: total })}</span>
    </div>
  );
}

/** Copies of a tile already visible on the table: every river and exposed meld. */
function SeenCount({ tile }: { tile: number }) {
  const t = useT();
  const view = useGame((s) => s.view);
  if (!view || tile >= 34) return null;
  let n = 0;
  for (const p of view.players) {
    n += p.discards.filter((x) => x === tile).length;
    for (const m of p.melds) n += m.tiles.filter((x) => x === tile).length;
  }
  return (
    <span className="panel flex animate-pop-in items-center gap-1.5 px-3 py-2 text-sm font-black">
      <TileImage id={tile} width={20} />
      {t("場上已見 {n} 張", { n })}
    </span>
  );
}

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
  const deadline = useGame((s) => s.deadline);
  const send = useGame((s) => s.sender);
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
  const discard = selected !== null ? find("DISCARD", selected) : undefined;
  const ting = selected !== null ? find("TING", selected) : undefined;
  const lastTile = view.last_discard?.[1] ?? null;
  const chiChoices = chis.length > 0 && lastTile !== null ? chis : [];

  return (
    <div className="flex flex-wrap items-end justify-end gap-1.5 sm:gap-3" role="group" aria-label={t("可執行的動作")}>
      {selected !== null && <SeenCount tile={selected} />}
      {selected !== null && discardPhase && <WaitsPreview tile={selected} />}
      <HintButton />
      {deadline !== null && (
        <GameButton variant="ghost" size="sm" onClick={() => send?.({ type: "EXTEND_TIME" })}>
          {t("延長 15 秒")}
        </GameButton>
      )}
      {chiChoices.length > 0 ? chiChoices.map((action) => (
        <button key={action.action_type} type="button"
          onClick={() => act(action)}
          aria-label={t("吃 {tiles}", { tiles: CHI_OFFSETS[action.action_type].map((offset) => tileName((lastTile as number) + offset)).join("、") })}
          className="table-call-btn chi-sequence-btn flex min-h-12 items-center gap-1.5 rounded-xl border-2 border-sky-300/70 bg-felt-deep px-2 py-1.5 text-ivory shadow-[0_3px_0_#173e67] transition hover:border-sky-200 hover:bg-sky-900/70 active:translate-y-0.5 active:shadow-none">
          <span className="text-sm font-black text-sky-200">{t("吃")}</span>
          <span className="flex items-end gap-0.5">
            {CHI_OFFSETS[action.action_type].map((offset) => <span key={offset} className={offset === 0 ? "rounded-sm ring-2 ring-gold" : ""}>
              <TileImage id={(lastTile as number) + offset} width={30} />
            </span>)}
          </span>
        </button>
      )) : <GameButton variant="blue" size="sm" className="table-call-btn" disabled silent>{t("吃")}</GameButton>}
      {pon && (
        <GameButton variant="green" size="sm" aria-keyshortcuts="P" className="table-call-btn animate-pop-in" onClick={() => act(pon)}>
          {t("碰")}
        </GameButton>
      )}
      {!pon && <GameButton disabled silent variant="green" size="sm" className="table-call-btn">{t("碰")}</GameButton>}
      {kongs.map((a) => (
        <GameButton key={a.tile} variant="green" size="sm" aria-keyshortcuts="K" aria-label={t("槓 {tile}", { tile: tileName(a.tile as number) })}
          className="table-call-btn animate-pop-in"
          onClick={() => act(a)}>
          {t("槓")}{kongs.length > 1 && <small>{tileName(a.tile as number)}</small>}
        </GameButton>
      ))}
      {kongs.length === 0 && <GameButton disabled silent variant="green" size="sm" className="table-call-btn">{t("槓")}</GameButton>}
      {ting && (
        <GameButton variant="pink" size="lg" aria-keyshortcuts="T" className="animate-pop-in" onClick={() => act(ting)}>
          {t("MIGI（打出 {tile}）", { tile: tileName(selected as number) })}
        </GameButton>
      )}
      {discard && (
        <GameButton variant="blue" size="lg" aria-keyshortcuts="Enter" className="animate-pop-in" onClick={() => act(discard)}>
          {t("打出 {tile}", { tile: tileName(selected as number) })}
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
      {!hu && <GameButton disabled silent variant="primary" size="sm" className="table-call-btn">{t("胡")}</GameButton>}
    </div>
  );
}
