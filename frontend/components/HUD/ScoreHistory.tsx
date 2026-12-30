"use client";

import { SessionStats } from "./SessionStats";
import { apiUrl } from "@/lib/api";
import type { RoomInfo } from "@/lib/protocol";
import { windName } from "@/lib/tiles";
import { useT } from "@/lib/i18n";

export function ScoreHistory({ room, names }: { room: RoomInfo; names: string[] }) {
  const t = useT();
  const history = room.match?.history ?? [];
  return <div className="rounded-xl border border-gold/30 bg-black/25 p-3 text-sm">
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-display text-lg font-black text-gold">{t("每把分數明細")}</h3>
      <a className="rounded-lg border border-gold/50 px-3 py-1 font-bold text-gold hover:bg-gold/10"
        href={`${apiUrl()}/api/v1/rooms/${encodeURIComponent(room.code)}/scores.csv`} download>
        {t("匯出 CSV")}
      </a>
    </div>
    <SessionStats history={history} size={room.config.hand_size} />
    {history.length === 0 ? <p className="text-mist">{t("完成第一把後會顯示分數。")}</p> :
      <div className="max-h-64 overflow-auto">
        <table className="w-full min-w-[480px] text-right tabular">
          <thead className="sticky top-0 bg-felt-deep text-mist">
            <tr><th className="px-2 py-1 text-left">{t("局")}</th>{names.map((_, i) => <th key={i} className="px-2 py-1">{t("座位 {n}", { n: i + 1 })}</th>)}</tr>
          </thead>
          <tbody>
            {history.map((hand) => <tr key={hand.game_id} className="border-t border-white/10">
              <th className="px-2 py-2 text-left font-bold">{t("{wind}風圈・第 {n} 手", { wind: windName(hand.round_wind), n: hand.hand })}</th>
              {hand.payments.map((change, seat) => <td key={seat} className="px-2 py-2">
                <span className="block text-xs text-ivory">{hand.names?.[seat] ?? names[seat]}</span>
                <span className={change > 0 ? "text-jade" : change < 0 ? "text-zhong" : "text-mist"}>
                  {change > 0 ? "+" : ""}{change}
                </span>
                <span className="block text-xs text-mist">{hand.after[seat]}</span>
              </td>)}
            </tr>)}
            <tr className="border-t border-gold/50 font-black text-gold">
              <th className="px-2 py-2 text-left">{t("目前總分")}</th>
              {(room.match?.scores ?? [0, 0, 0, 0]).map((score, seat) => <td key={seat} className="px-2 py-2">
                <span className="block text-xs text-ivory">{names[seat]}</span>{score}
              </td>)}
            </tr>
          </tbody>
        </table>
      </div>}
  </div>;
}
