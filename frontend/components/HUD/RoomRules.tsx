"use client";

import { gameFor } from "@/lib/rulesets";
import { useEffect } from "react";
import type { RoomInfo } from "@/lib/protocol";
import { hkPointsForFaan } from "@/lib/hkScoring";

export function RoomRules({ room, onClose }: { room: RoomInfo; onClose: () => void }) {
  const { config } = room;
  useEffect(() => {
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/75 p-3 sm:p-6" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section role="dialog" aria-modal="true" aria-label="本桌規則" className="max-h-full w-full max-w-xl overflow-y-auto rounded-2xl border border-gold/40 bg-felt-deep p-5 shadow-2xl sm:p-7">
        <div className="flex items-center justify-between gap-3">
          <h2 className="font-display text-2xl font-black text-gold">本桌規則</h2>
          <button autoFocus onClick={onClose} aria-label="關閉規則" className="rounded-lg border border-white/30 px-3 py-1.5">關閉</button>
        </div>
        <p className="mt-2 text-mist">{gameFor(config).label} · {config.rounds} 圈 · {config.time_limit ? `每步 ${config.time_limit} 秒` : "不限時"}</p>
        {gameFor(config).settings === "hong_kong" ? (
          <>
            <div className="mt-5 rounded-xl bg-white/5 p-3 text-sm leading-relaxed">
              <h3 className="font-bold text-gold">基本胡牌與計番</h3>
              <p>通常以四組順子／刻子加一對眼胡牌；十三么屬特殊牌型。達到本桌起糊番數才可胡牌。</p>
              <p>沒有過水。放過胡牌或碰牌後，下次仍可胡牌、自摸或碰牌。</p>
              <p className="mt-1">常見番種：平糊、自摸各 1 番；開花牌時無花 1 番；啟用門前清時計 1 番；混一色、對對糊各 3 番；清一色 7 番；十三么 13 番。牌型可疊加，最終按本桌封頂計分。</p>
            </div>
            <div className="mt-5 grid grid-cols-2 gap-2 text-sm sm:text-base">
              <p>起糊：<strong>{config.hk_min_faan} 番</strong></p><p>封頂：<strong>{config.hk_max_faan} 番</strong></p>
              <p>計分：<strong>{{ half: "半辣", full: "全辣", custom: "自訂" }[config.hk_scoring]}</strong></p>
              <p>花牌：<strong>{config.hk_flowers ? "開" : "關"}</strong></p>
              <p>門前清一番：<strong>{config.hk_closed_faan ? "計" : "不計"}</strong></p>
              <p>出銃支付：<strong>{config.hk_discard_mode === "half" ? "半銃" : "全銃"}</strong></p>
              <p>包牌責任：<strong>{config.hk_bao ? "開" : "關"}</strong>
                {config.hk_bao && <>（{config.hk_bao_covers_discard ? "包自摸及出銃" : "只包自摸"}）</>}</p>
            </div>
            <p className="mt-5 font-bold">番數分數表</p>
            <div className="mt-2 overflow-x-auto rounded-lg border border-white/15">
              <table className="w-full text-right text-sm tabular-nums">
                <thead className="bg-white/10 text-mist"><tr><th className="p-2 text-left">番數</th><th className="p-2">放槍者付</th><th className="p-2">自摸每家付</th><th className="p-2">自摸合計</th></tr></thead>
                <tbody>{Array.from({ length: config.hk_max_faan - config.hk_min_faan + 1 }, (_, i) => config.hk_min_faan + i).map((faan) => {
                  const points = hkPointsForFaan(faan, config);
                  return <tr key={faan} className="border-t border-white/10"><th className="p-2 text-left">{faan}</th><td className="p-2">{points * 2}</td><td className="p-2">{points}</td><td className="p-2">{points * 3}</td></tr>;
                })}</tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="mt-5 space-y-2">
            <p>通常以五組順子／刻子加一對眼胡牌；啟用嚦咕時亦可用七對加一刻胡牌。</p>
            <p>過水期間不能胡牌或自摸。若摸到可胡的牌又打出該牌，須再過一圈，等下次正常摸牌並出牌後才解除。</p>
            <p>結算：底分 {config.base_points} ＋ 台數 × 每台 {config.tai_points} 分</p>
            <p>平胡 2 台，可吃牌。五組順子、數牌做眼、無花、非自摸，須兩面聽且全手只聽兩種牌。三面聽不算（如 6667 聽 5、7、8）。</p>
            <p>MIGI：{config.migi_rounds === 0 ? "關" : `頭 ${config.migi_rounds} 圈（8 台）`} · 嚦咕：{config.ligu ? "開（8 台）" : "關"}</p>
            <p>封頂：{config.tai_cap == null ? "不設封頂" : `${config.tai_cap} 台`}</p>
          </div>
        )}
      </section>
    </div>
  );
}
