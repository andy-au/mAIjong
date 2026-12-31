"use client";

import {useEffect, useRef} from "react";
import {Info, X} from "lucide-react";
import type {ActionRestriction} from "@/lib/protocol";
import {tileName} from "@/lib/tiles";
import {useGame} from "@/store/gameStore";

export function restrictionText(reason: ActionRestriction) {
  switch (reason.code) {
    case "PASS_WIN":
      if (reason.renewal === "winning_draw") return "過水中，這張牌不能自摸。若打出這張牌，要再過一圈，等下次正常摸牌並出牌後才解除。";
      if (reason.renewal === "await_draw") return "過水延長一圈，暫時不能胡牌或自摸。下次正常摸牌並出牌後才解除，吃碰、槓牌或補花都不會提早解除。";
      return reason.self_draw_blocked
      ? "過水中，暫時不能胡牌或自摸。自己打出一張牌後解除；槓牌、補花不會解除。"
      : "過水中，暫時不能胡別人打出的牌，自摸仍可。自己打出一張牌後解除。";
    case "PASS_PON": return "過水碰中，暫時不能碰任何牌。輪到自己正常摸牌後解除。";
    case "MIN_POINTS": {
      const unit = reason.unit === "faan" ? "番" : "台";
      return `這副牌已成胡牌牌型，目前 ${reason.actual} ${unit}，本桌要求至少 ${reason.required} ${unit}，所以暫時不能胡牌。`;
    }
    case "CALLED_DISCARD": return `吃碰後不能立即打出${reason.tiles.map(tileName).join("、")}。請選其他手牌。`;
    case "EXPOSED_KONG_DRAW": return "本桌十六張規則中，明槓後這次補牌不能自摸；請先打出一張牌。";
  }
}

export function ActionRestrictions() {
  const view = useGame(s=>s.view);
  const paused = useGame(s=>s.room?.paused);
  const delegated = useGame(s=>s.seat !== null && s.room?.seats[s.seat]?.taken_over);
  const dialog = useRef<HTMLDialogElement>(null);
  const reasons = view?.action_restrictions ?? [];
  const visible = view?.you !== null && view?.phase !== "ENDED" && !paused && !delegated && reasons.length > 0;
  useEffect(()=>{if(!visible) dialog.current?.close();},[visible]);
  if(!visible)return null;
  const label = reasons.some(r=>r.code==="PASS_WIN") ? "過水"
    : reasons.some(r=>r.code==="MIN_POINTS") ? "未達起糊" : "操作限制";
  return <>
    <button type="button" aria-label={`操作限制：${label}`} aria-haspopup="dialog"
      onClick={()=>dialog.current?.showModal()}
      className="flex min-h-11 shrink-0 items-center gap-1 rounded-lg border border-amber-200/45 bg-[#31251b] px-2 text-xs font-bold text-amber-100">
      <Info size={15}/>{label}
    </button>
    <dialog ref={dialog} aria-label="操作限制" className="m-auto max-h-[85dvh] w-[min(92vw,360px)] overflow-y-auto rounded-2xl border border-gold/60 bg-[#142c27] p-5 text-ivory shadow-2xl backdrop:bg-black/50">
      <div className="flex items-center justify-between"><h2 className="text-lg font-bold text-gold">操作限制</h2>
        <button autoFocus aria-label="關閉操作限制" className="p-2" onClick={()=>dialog.current?.close()}><X size={20}/></button>
      </div>
      <ul className="mt-3 space-y-3 text-sm leading-6">{reasons.map(r=><li key={r.code} className="rounded-lg bg-black/20 p-3">{restrictionText(r)}</li>)}</ul>
      <p className="mt-4 text-xs text-mist">限制解除後，標記會自動消失。可操作的按鈕仍按本桌規則顯示。</p>
    </dialog>
  </>;
}
