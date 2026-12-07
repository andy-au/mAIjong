"use client";

/** The hand inspector: the web face of the engine's inspection core.
 *
 * Added in this fork: the page sends the same notation as the command line
 * (`python -m engine.inspect "123m 456m ..."`), so a rule question can be
 * answered in the browser and checked on the terminal with the same code. */

import Link from "next/link";
import { useState } from "react";
import { GameIcon } from "@/components/Game/GameIcon";
import { PageShell } from "@/components/Game/PageShell";
import { Panel } from "@/components/Game/Panel";
import { TileImage } from "@/components/Hand/TileImage";
import { ApiError, inspect, type InspectResult } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { ScanSearch } from "lucide-react";

const PROFILES = ["taiwan-standard", "maijong-compat"];

function shantenText(sh: number) {
  if (sh < 0) return "已胡牌";
  if (sh === 0) return "聽牌";
  return `${sh} 向聽`;
}

export default function InspectPage() {
  const t = useT();
  const [hand, setHand] = useState("123m 456m 789m 123p 55p 99s");
  const [melds, setMelds] = useState("");
  const [profile, setProfile] = useState(PROFILES[0]);
  const [win, setWin] = useState("");
  const [selfDraw, setSelfDraw] = useState(false);
  const [result, setResult] = useState<InspectResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = () => {
    setBusy(true);
    setError(null);
    inspect
      .run({ hand, melds, profile, win: win || null, self_draw: selfDraw })
      .then(setResult)
      .catch((e) => {
        setResult(null);
        setError(e instanceof ApiError ? e.message : t("連不上伺服器"));
      })
      .finally(() => setBusy(false));
  };

  return (
    <PageShell
      icon={<GameIcon icon={ScanSearch} tone="blue" size={60} />}
      title={t("手牌檢查")}
      subtitle={t("輸入一副手牌，看它的向聽數、聽牌與台數。規則可以在不同 profile 之間切換。")}
    >
      <Panel title={t("牌局資料")}>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="grid gap-1">
            <span className="text-sm text-mist">{t("手牌")}</span>
            <input
              value={hand}
              onChange={(e) => setHand(e.target.value)}
              placeholder="123m 456m 789m 123p 55p"
              className="rounded-xl bg-black/25 px-3 py-2 font-mono outline-none focus:ring-2 focus:ring-gold"
            />
          </label>
          <label className="grid gap-1">
            <span className="text-sm text-mist">{t("副露")}</span>
            <input
              value={melds}
              onChange={(e) => setMelds(e.target.value)}
              placeholder={"chi 123m / pon 5m / kong 5m"}
              className="rounded-xl bg-black/25 px-3 py-2 font-mono outline-none focus:ring-2 focus:ring-gold"
            />
          </label>
          <label className="grid gap-1">
            <span className="text-sm text-mist">{t("和的牌（可留空）")}</span>
            <input
              value={win}
              onChange={(e) => setWin(e.target.value)}
              placeholder="5p"
              className="rounded-xl bg-black/25 px-3 py-2 font-mono outline-none focus:ring-2 focus:ring-gold"
            />
          </label>
          <label className="grid gap-1">
            <span className="text-sm text-mist">{t("規則")}</span>
            <select
              value={profile}
              onChange={(e) => setProfile(e.target.value)}
              className="rounded-xl bg-black/25 px-3 py-2 outline-none focus:ring-2 focus:ring-gold"
            >
              {PROFILES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={selfDraw} onChange={(e) => setSelfDraw(e.target.checked)} />
            {t("假設自摸")}
          </label>
          <button
            onClick={run}
            disabled={busy}
            className="rounded-full bg-gold px-5 py-2 font-black text-ink disabled:opacity-50"
          >
            {busy ? t("檢查中") : t("檢查")}
          </button>
        </div>
      </Panel>

      {error && (
        <p role="alert" className="mt-4 text-zhong">
          {error}
        </p>
      )}

      {result && (
        <Panel className="mt-6" title={t("結果")}>
          <p className="font-display text-3xl font-black">{shantenText(result.shanten)}</p>
          <p className="mt-1 text-sm text-mist">
            {t("規則 {p}｜手牌 {n} 張｜副露 {m} 組", { p: result.profile, n: result.tiles, m: result.melds })}
          </p>

          {result.win && (
            <div className="mt-4 rounded-2xl bg-black/25 p-4">
              <p className="font-display text-2xl font-black text-jade">
                {t("{n} 台", { n: result.win.tai })}
              </p>
              <p className="mt-1 text-sm text-mist">
                {result.win.items.length
                  ? result.win.items.map((i) => `${i.name} ${i.tai}`).join(" + ")
                  : t("無台")}
              </p>
            </div>
          )}

          {result.waits && (
            <div className="mt-4">
              <h3 className="font-black">{result.waits.length ? t("聽牌") : t("還沒聽牌")}</h3>
              <ul className="mt-2 flex flex-wrap gap-4">
                {result.waits.map((w) => (
                  <li key={w.tile} className="flex items-center gap-2">
                    <TileImage id={w.tile} width={34} />
                    <span className="tabular">{t("{n} 台", { n: w.tai })}</span>
                    {w.live !== undefined && (
                      <span className="text-xs text-mist">{t("尚有 {n} 張", { n: w.live })}</span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {result.discards && (
            <div className="mt-4">
              <h3 className="font-black">{t("打牌建議")}</h3>
              <table className="mt-2 w-full text-left text-sm">
                <thead className="text-mist">
                  <tr>
                    <th className="py-2">{t("打出")}</th>
                    <th>{t("之後")}</th>
                    <th>{t("進張")}</th>
                    <th>{t("聽牌時的台數")}</th>
                  </tr>
                </thead>
                <tbody>
                  {result.discards.map((d, i) => (
                    <tr key={d.tile} className={`border-t border-felt-line ${i === 0 ? "bg-jade/15" : ""}`}>
                      <td className="py-1.5">
                        <TileImage id={d.tile} width={28} />
                      </td>
                      <td>{shantenText(d.shanten_after)}</td>
                      <td className="tabular">{t("{n} 張", { n: d.live })}</td>
                      <td className="tabular">
                        {d.best_tai === null || d.best_tai === undefined ? "—" : d.best_tai}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <p className="mt-4 text-xs text-mist">
            {t("同一套引擎：命令列 python -m engine.inspect「{h}」", { h: hand })}
          </p>
          <Link href="/tutor/analyze" className="mt-2 inline-block text-sm text-jade underline">
            {t("改用點選牌張的分析工具")}
          </Link>
        </Panel>
      )}
    </PageShell>
  );
}
