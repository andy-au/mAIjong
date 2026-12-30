"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { PlayerBar } from "@/components/Account/PlayerBar";
import { CoinIcon } from "@/components/Game/CoinCounter";
import { GameButton } from "@/components/Game/GameButton";
import { QueLongLogo } from "@/components/Game/QueLongLogo";
import { Panel } from "@/components/Game/Panel";
import { ProgressBar } from "@/components/Game/ProgressBar";
import { TileImage } from "@/components/Hand/TileImage";
import { ApiError, profileApi, rooms, saveTicket, pendingTicket, loadTicket } from "@/lib/api";
import { hkPointsForFaan } from "@/lib/hkScoring";
import { translate, useT } from "@/lib/i18n";
import { sfx } from "@/lib/sfx";
import { useAccount } from "@/store/accountStore";
import { GameIcon } from "@/components/Game/GameIcon";
import { Award, Bot, Check, FlaskConical, Gift, GraduationCap, type LucideIcon, Palette, ScanSearch, Target, Users } from "lucide-react";

// a real 平胡 hand: 123萬 456萬 789筒 234條 678條 + 55筒
const SAMPLE_HAND = [0, 1, 2, 3, 4, 5, 24, 25, 26, 10, 11, 12, 14, 15, 16, 22, 22];
const SAMPLE_HAND_13 = [0, 1, 2, 3, 4, 5, 24, 25, 26, 9, 10, 11, 22, 22];
const FLOATING = [31, 27, 22, 9, 33, 4];
const SHOW_EXTRA_FEATURES = false;
const LEVELS = [
  { v: 1, label: "初學" },
  { v: 2, label: "入門" },
  { v: 3, label: "普通" },
  { v: 4, label: "進階" },
  { v: 5, label: "高手" },
];
/* Every form control shares one height and one rhythm so a row of fields reads as
   a single aligned block instead of a scattering of differently sized boxes.
   44px tall, 12px gutters, and the same border/ink treatment everywhere. */
const field =
  "h-11 w-full rounded-xl border border-white/10 bg-felt-deep px-3 text-sm text-ivory " +
  "transition-colors placeholder:text-mist/70 hover:border-white/20 focus:border-gold/70 " +
  "focus:outline-none focus-visible:ring-2 focus-visible:ring-gold";
const fieldLabel = "flex min-w-0 flex-col gap-1.5 text-sm text-ivory-dim";
/* The button's 5px bottom lip is painted below its box, so the box is 5px shorter
   and lifted 5px, keeping the painted edge flush with the input rows beside it. */
const fieldButton = "mb-[5px] h-[39px] shrink-0";

export default function Lobby() {
  const router = useRouter();
  const t = useT();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [joinName, setJoinName] = useState("");
  const [hostName, setHostName] = useState("");
  const [timeLimit, setTimeLimit] = useState<number | null>(30);
  const [rounds, setRounds] = useState(1);
  const [handSize, setHandSize] = useState<13 | 16>(16);
  const [basePoints, setBasePoints] = useState(100);
  const [taiPoints, setTaiPoints] = useState(50);
  const [migiRounds, setMigiRounds] = useState<0 | 1 | 2>(0);
  const [ligu, setLigu] = useState(false);
  const [hkMinFaan, setHkMinFaan] = useState(3);
  const [hkMaxFaan, setHkMaxFaan] = useState(10);
  const [hkScoring, setHkScoring] = useState<"half" | "full" | "custom">("half");
  const [hkMinPoints, setHkMinPoints] = useState(8);
  const [hkCustomPoints, setHkCustomPoints] = useState<number[]>(
    [2, 4, 8, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384]);
  const [hkFlowers, setHkFlowers] = useState(true);
  const [hkClosedFaan, setHkClosedFaan] = useState(true);
  const [hkDiscardMode, setHkDiscardMode] = useState<"full" | "half">("full");
  const [hkBao, setHkBao] = useState(true);
  const [hkBaoCoversDiscard, setHkBaoCoversDiscard] = useState(false);
  const [seats, setSeats] = useState<(number | null)[]>([null, 3, 3, 3]);
  const hkConfig = {
    hk_min_faan: hkMinFaan, hk_max_faan: hkMaxFaan,
    hk_scoring: hkScoring, hk_min_points: hkMinPoints,
    hk_custom_points: hkScoring === "custom" ? hkCustomPoints : [],
    hk_flowers: hkFlowers, hk_closed_faan: hkClosedFaan,
    hk_discard_mode: hkDiscardMode, hk_bao: hkBao,
    hk_bao_covers_discard: hkBaoCoversDiscard,
  };
  const hkValid = Number.isInteger(hkMinFaan) && Number.isInteger(hkMaxFaan)
    && hkMinFaan >= 1 && hkMaxFaan <= 13 && hkMaxFaan >= hkMinFaan
    && Number.isInteger(hkMinPoints) && hkMinPoints >= 1 && hkMinPoints <= 1000000
    && (hkScoring !== "custom" || hkCustomPoints.every((n) =>
      Number.isInteger(n) && n >= 1 && n <= 1000000));
  const taiConfig = {
    base_points: basePoints, tai_points: taiPoints,
    migi_rounds: migiRounds, ligu,
  };
  const taiValid = Number.isInteger(basePoints) && Number.isInteger(taiPoints)
    && basePoints >= 0 && taiPoints >= 0
    && basePoints <= 1000000 && taiPoints <= 1000000;
  const hkPoints = (faan: number) => hkPointsForFaan(faan, hkConfig);

  async function run(label: string, fn: () => Promise<void>) {
    setBusy(label);
    setError(null);
    try {
      await fn();
    } catch (e) {
      sfx.error();
      setError(e instanceof ApiError ? describeError(e) : t("連不上伺服器，請確認後端已啟動。"));
      setBusy(null);
    }
  }

  // Only restore settings from successfully opened tables, never the player's identity.
  useEffect(() => {
    try {
      const common = JSON.parse(localStorage.getItem("quelong.table.v1") || "null");
      if (common && [13,16].includes(common.handSize) && common.seats?.length === 4) {
        setHandSize(common.handSize);
        setRounds(common.rounds);
        setTimeLimit(common.timeLimit);
        setSeats(common.seats);
      }
      const hk = JSON.parse(localStorage.getItem("quelong.rules.13") || "null");
      if (hk) {
        setHkMinFaan(hk.hk_min_faan);
        setHkMaxFaan(hk.hk_max_faan);
        setHkMinPoints(hk.hk_min_points);
        setHkScoring(hk.hk_scoring);
        if (hk.hk_custom_points?.length === 13) setHkCustomPoints(hk.hk_custom_points);
        setHkDiscardMode(hk.hk_discard_mode);
        setHkFlowers(hk.hk_flowers);
        setHkClosedFaan(hk.hk_closed_faan);
        setHkBao(hk.hk_bao);
        setHkBaoCoversDiscard(hk.hk_bao_covers_discard);
      }
      const tw = JSON.parse(localStorage.getItem("quelong.rules.16") || "null");
      if (tw) {
        setBasePoints(tw.base_points);
        setTaiPoints(tw.tai_points);
        setLigu(tw.ligu);
        setMigiRounds(tw.migi_rounds);
      }
    } catch { /* storage may be unavailable */ }
  }, []);

  const create = () =>
    run("create", async () => {
      const r = await rooms.create("PRIVATE", {
        hand_size: handSize,
        time_limit: timeLimit, rounds, bot_levels: seats,
        ...(handSize === 16 ? taiConfig : {}),
        ...(handSize === 13 ? hkConfig : {}),
      });
      const j = await rooms.join(r.room_id, hostName.trim() || undefined, 0);
      saveTicket(r.room_id, j);
      try {
        localStorage.setItem("quelong.table.v1", JSON.stringify({ handSize, rounds, timeLimit, seats }));
        localStorage.setItem("quelong.rules."+handSize, JSON.stringify(handSize === 16
          ? taiConfig : {...hkConfig, hk_custom_points: hkCustomPoints}));
      } catch { /* optional browser preferences */ }
      router.push(`/room/${r.room_id}`);
    });

  const [resume, setResume] = useState<{ id: string; code: string }[]>([]);
  useEffect(() => {
    let live = true;
    try {
      for (const key of Object.keys(localStorage).filter(k => k.startsWith("maijong.ticket.")).reverse().slice(0, 12)) {
        const id = key.slice("maijong.ticket.".length);
        if (!loadTicket(id)) continue;
        void rooms.get(id).then(r => {
          if (live && r.type === "PRIVATE" && r.status !== "GAME_END")
            setResume(prev => [...prev, { id, code: r.code }]);
        }).catch(() => undefined);
      }
    } catch { /* storage disabled */ }
    return () => { live = false; };
  }, []);

  const joinByCode = () =>
    run("code", async () => {
      const room = await rooms.get(code.trim().toUpperCase());
      if (!loadTicket(room.room_id) && !pendingTicket(room.room_id)) {
        const j = await rooms.join(room.room_id, joinName.trim() || undefined);
        saveTicket(room.room_id, j);
      }
      router.push(`/room/${room.room_id}`);
    });

  return (
    <main className="mx-auto max-w-7xl px-4 pt-4 pb-12 sm:px-8">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/" aria-label="雀龍 Powered by 麥醬"><QueLongLogo size="nav" /></Link>
        <PlayerBar />
      </header>
      {resume.map(r => <Link key={r.id} href={`/room/${r.id}`}
        className="mt-3 flex items-center justify-between rounded-xl border border-gold/50 bg-felt-deep px-5 py-3 font-bold text-gold">
        返回未完成牌局 <span className="tracking-widest">{r.code} →</span>
      </Link>)}

      <section className="relative mt-8 grid items-center gap-8 lg:grid-cols-[1.2fr_1fr]">
        <div className="min-w-0 animate-rise">
          <h1 aria-label="雀龍"><QueLongLogo /></h1>
          <p className="mt-4 max-w-lg text-lg text-ivory-dim">
            {t("選擇十三張香港麻雀或十六張台灣麻將，和 AI 練功或邀朋友同桌。")}
          </p>
          <fieldset className="mt-5 flex flex-wrap gap-2" aria-label={t("選擇玩法")}>
            <legend className="sr-only">{t("選擇玩法")}</legend>
            {([13, 16] as const).map((size) => (
              <button key={size} type="button" aria-pressed={handSize === size}
                onClick={() => setHandSize(size)}
                className={`rounded-xl border px-4 py-2 text-sm font-black transition ${handSize === size
                  ? "border-gold bg-gold text-ink shadow-[0_3px_0_#b87916]"
                  : "border-white/20 bg-white/5 text-ivory hover:bg-white/10"}`}>
                {size === 13 ? t("香港十三張") : t("台灣十六張")}
              </button>
            ))}
          </fieldset>
          <div className="mt-6 flex max-w-full gap-[2px] overflow-x-auto pb-2" aria-label={t("平胡牌型範例")}>
            {(handSize === 13 ? SAMPLE_HAND_13 : SAMPLE_HAND).map((tile, i) => (
              <TileImage key={i} id={tile} width={34} className={`shrink-0 ${i === (handSize === 13 ? 13 : 16) ? "ml-2 -translate-y-2" : ""}`} />
            ))}
          </div>
        </div>
        <div className="relative hidden h-56 lg:block" aria-hidden="true">
          {FLOATING.map((tile, i) => (
            <span key={i} className="absolute animate-float"
              style={{ left: `${8 + (i % 3) * 30}%`, top: `${i < 3 ? 6 : 46}%`, animationDelay: `${i * 0.4}s` }}>
              <span className="block" style={{ transform: `rotate(${(i % 2 ? 1 : -1) * (6 + i * 2)}deg)` }}>
                <TileImage id={tile} width={70} />
              </span>
            </span>
          ))}
        </div>
      </section>

      {error && (
        <p role="alert" className="mt-6 animate-wiggle rounded-2xl border border-zhong/60 bg-zhong/15 px-4 py-3 font-bold">
          {error}
        </p>
      )}

      <Panel className="mt-6 border border-gold/40 bg-gold/10">
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] items-center lg:gap-8">
          <div className="min-w-0">
            <h2 className="font-display text-xl font-black">{t("用房間碼加入")}</h2>
            <p className="mt-1 text-sm text-ivory-dim">{t("輸入朋友分享的六碼房間碼。")}</p>
          </div>
          <form className="grid min-w-0 gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-end"
            onSubmit={(e) => {
              e.preventDefault();
              if (code.trim().length === 6) joinByCode();
            }}>
            <label className={fieldLabel}>
              {t("加入時名字")}
              <input value={joinName} maxLength={20} onChange={(e) => setJoinName(e.target.value)}
                placeholder={t("輸入暱稱（選填）")} className={field} />
            </label>
            <label className={fieldLabel}>
              {t("六碼房間碼")}
              <input value={code} onChange={(e) => setCode(e.target.value.toUpperCase().slice(0, 6))}
                placeholder="XK49AB"
                className={`${field} tabular tracking-[0.18em] uppercase`} />
            </label>
            <GameButton type="submit" variant="ghost" className={`${fieldButton} whitespace-nowrap`}
              disabled={busy !== null || code.trim().length !== 6}>
              {t("加入")}
            </GameButton>
          </form>
        </div>
      </Panel>

      {handSize === 13 && <fieldset className="mt-8 rounded-2xl border border-gold/40 bg-black/20 p-4 sm:p-5">
        <legend className="px-2 font-display text-xl font-black text-gold">{t("港牌設定")}</legend>
        <p className="mb-4 text-sm text-ivory-dim">{t("以下設定會用於新開的十三張房間。")}</p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className={fieldLabel}>
            {t("起糊番數")}
            <select value={hkMinFaan} onChange={(e) => {
              const next = Number(e.target.value);
              setHkMinFaan(next);
              setHkMaxFaan(Math.max(next, hkMaxFaan));
            }} className={field}>
              {Array.from({ length: 13 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{t("{n} 番", { n })}</option>)}
            </select>
          </label>
          <label className={fieldLabel}>
            {t("最高番數")}
            <select value={hkMaxFaan} onChange={(e) => {
              const next = Number(e.target.value);
              setHkMaxFaan(next);
              setHkMinFaan(Math.min(next, hkMinFaan));
            }} className={field}>
              {Array.from({ length: 13 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{t("{n} 番", { n })}</option>)}
            </select>
          </label>
          <label className={fieldLabel}>
            {t("計分方法")}
            <select value={hkScoring} onChange={(e) => setHkScoring(e.target.value as "half" | "full" | "custom")} className={field}>
              <option value="half">{t("半辣")}</option>
              <option value="full">{t("全辣")}</option>
              <option value="custom">{t("自訂逐番分數")}</option>
            </select>
          </label>
          {hkScoring !== "custom" && <label className={fieldLabel}>
            {t("起糊番數分數（每家）")}
            <input type="number" min={1} max={1000000} step={1} value={hkMinPoints}
              onChange={(e) => setHkMinPoints(Number(e.target.value))} className={field} />
          </label>}
          <label className={fieldLabel}>
            {t("出銃支付")}
            <select value={hkDiscardMode}
              onChange={(e) => setHkDiscardMode(e.target.value as "full" | "half")} className={field}>
              <option value="full">{t("全銃（放銃者付全部）")}</option>
              <option value="half">{t("半銃（其餘兩家各付一份）")}</option>
            </select>
          </label>
          <RuleSwitch label={t("花牌")} checked={hkFlowers} onChange={setHkFlowers} />
          <RuleSwitch label={t("門前清計一番")} checked={hkClosedFaan} onChange={setHkClosedFaan} />
          <RuleSwitch label={t("包牌責任")} checked={hkBao} onChange={setHkBao} />
          {hkBao && (
            <RuleSwitch label={t("包牌同時包出銃")} checked={hkBaoCoversDiscard}
              onChange={setHkBaoCoversDiscard} />
          )}
        </div>
        {hkScoring === "custom" && <div className="mt-4">
          <p className="mb-2 text-sm font-bold text-ivory">{t("逐番分數（每家）")}</p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
            {Array.from({ length: hkMaxFaan - hkMinFaan + 1 }, (_, i) => i + hkMinFaan).map((faan) => (
              <label key={faan} className="flex flex-col gap-1 text-xs text-white/80">
                {t("{n} 番", { n: faan })}
                <input type="number" min={1} max={1000000} step={1} value={hkCustomPoints[faan - 1]}
                  onChange={(e) => setHkCustomPoints(hkCustomPoints.map((v, i) => i === faan - 1 ? Number(e.target.value) : v))}
                  className={field} />
              </label>
            ))}
          </div>
        </div>}
        {hkValid && <div className="mt-4 max-h-64 overflow-auto rounded-xl border border-white/10 bg-black/20">
          <table className="w-full min-w-[460px] text-left text-xs sm:text-sm">
            <caption className="px-3 pt-3 text-left font-bold text-ivory">{t("分數明細")}</caption>
            <thead className="sticky top-0 bg-felt-deep text-mist">
              <tr><th className="px-3 py-2">{t("番數")}</th><th>{t("放槍者付")}</th><th>{t("自摸每家付")}</th><th>{t("自摸合計")}</th>{hkDiscardMode === "half" && <th>{t("半銃合計")}</th>}</tr>
            </thead>
            <tbody>
              {Array.from({ length: hkMaxFaan - hkMinFaan + 1 }, (_, i) => i + hkMinFaan).map((faan) => (
                <tr key={faan} className="border-t border-white/10">
                  <th className="px-3 py-1.5">{t("{n} 番", { n: faan })}</th>
                  <td>{hkPoints(faan) * 2}</td><td>{hkPoints(faan)}</td><td>{hkPoints(faan) * 3}</td>
                  {hkDiscardMode === "half" && <td>{hkPoints(faan) * 4}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>}
        <p className="mt-3 text-xs text-mist">
          {t("關花時使用 136 張牌。")}
          {hkDiscardMode === "half"
            ? t("半銃：放銃者付兩份，其餘兩家各付一份，胡牌者共收四份。")
            : t("全銃：放銃者付兩份，其餘兩家不用付，胡牌者共收兩份。")}
        </p>
      </fieldset>}

      {handSize === 16 && <fieldset className="mt-8 rounded-2xl border border-gold/40 bg-black/20 p-4 sm:p-5">
        <legend className="px-2 font-display text-xl font-black text-gold">{t("台牌設定")}</legend>
        <p className="mb-4 text-sm text-ivory-dim">{t("以下設定會用於新開的十六張房間。")}</p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className={fieldLabel}>
            {t("底分")}
            <input type="number" min={0} max={1000000} step={10} value={basePoints}
              onChange={(e) => setBasePoints(Number(e.target.value))} className={field} />
          </label>
          <label className={fieldLabel}>
            {t("每台分數")}
            <input type="number" min={0} max={1000000} step={10} value={taiPoints}
              onChange={(e) => setTaiPoints(Number(e.target.value))} className={field} />
          </label>
          <RuleSwitch label={t("MIGI 玩法")} checked={migiRounds > 0}
            onChange={(checked) => setMigiRounds(checked ? 1 : 0)} />
          <RuleSwitch label={t("嚦咕嚦咕")} checked={ligu} onChange={setLigu} />
          {migiRounds > 0 && <label className={fieldLabel}>
            {t("MIGI 適用圈數")}
            <select value={migiRounds} onChange={(e) => setMigiRounds(Number(e.target.value) as 1 | 2)} className={field}>
              <option value={1}>{t("頭圈")}</option>
              <option value={2}>{t("頭二圈")}</option>
            </select>
          </label>}
        </div>
        <p className="mt-3 text-xs text-mist">{t("每家付款＝底分＋台數×每台分數")}</p>
        <p className="mt-1 text-xs text-mist">{t("MIGI：指定圈內、無吃碰槓時宣告聽牌，8 台。嚦咕：七對加一刻，8 台。")}</p>
      </fieldset>}

      <section className={`mt-5 grid gap-5 ${SHOW_EXTRA_FEATURES
        ? "lg:grid-cols-[minmax(0,1fr)_340px]"
        : ""}`}>
        <ModeCard tone="blue" icon={Users}>
          <h2 className="font-display text-3xl font-black">{t("開一桌")}</h2>
          <p className="mt-1 text-sm font-bold text-white/85">{handSize === 13 ? t("香港十三張・{min} 番起糊", { min: hkMinFaan }) : t("台灣十六張・台數制")}</p>
          <label className="mt-4 flex flex-col gap-1.5 text-sm text-ivory-dim">
            {t("開桌者名字")}
            <input value={hostName} maxLength={20} onChange={(e) => setHostName(e.target.value)}
              placeholder={t("輸入暱稱（選填）")} className={field} />
          </label>
          <fieldset className="mt-4">
            <legend className="text-sm text-white/80">{t("座位")}</legend>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {seats.map((lvl, i) => (
                <select key={i} aria-label={t("座位 {n}", { n: i + 1 })}
                  value={i === 0 ? "me" : lvl === null ? "open" : String(lvl)} disabled={i === 0}
                  onChange={(e) => {
                    const v = e.target.value;
                    setSeats(seats.map((x, j) => (j === i ? (v === "open" ? null : Number(v)) : x)));
                  }} className={field}>
                  {i === 0 && <option value="me">{t("你")}</option>}
                  <option value="open">{t("留給玩家")}</option>
                  {LEVELS.map((l) => (
                    <option key={l.v} value={l.v}>{t("AI {level}", { level: t(l.label) })}</option>
                  ))}
                </select>
              ))}
            </div>
          </fieldset>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <label className={fieldLabel}>
              {t("每次行動時限")}
              <select value={timeLimit ?? "none"} className={field}
                onChange={(e) => setTimeLimit(e.target.value === "none" ? null : Number(e.target.value))}>
                <option value={15}>{t("{n} 秒", { n: 15 })}</option>
                <option value={30}>{t("{n} 秒", { n: 30 })}</option>
                <option value={60}>{t("{n} 秒", { n: 60 })}</option>
                <option value="none">{t("不限時")}</option>
              </select>
            </label>
            <label className={fieldLabel}>
              {t("打幾圈")}
              <select value={rounds} onChange={(e) => setRounds(Number(e.target.value))} className={field}>
                <option value={1}>{t("東風圈")}</option>
                <option value={2}>{t("東南兩圈")}</option>
                <option value={3}>{t("三圈")}</option>
                <option value={4}>{t("一將（四圈）")}</option>
              </select>
            </label>
          </div>
          <div className="mt-auto pt-6">
            <GameButton variant="blue" size="lg" className="w-full" onClick={create}
              disabled={busy !== null || (handSize === 13 && !hkValid) || (handSize === 16 && !taiValid)}>
              {busy === "create" ? t("開桌中…") : t("開桌")}
            </GameButton>
          </div>
        </ModeCard>

        {SHOW_EXTRA_FEATURES && <div className="flex flex-col gap-5 lg:row-span-2">
          <DailyBonus />
          <Missions />
        </div>}
      </section>

      {SHOW_EXTRA_FEATURES && <section className="mt-5 grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
        {SHOW_EXTRA_FEATURES && <>
          <SmallCard href="/practice" tone="green" icon={Target} title={t("單人練習")} desc={t("情境、速度、防守三種練習")} />
          <SmallCard href="/tutor" tone="pink" icon={GraduationCap} title={t("AI 教練")} desc={t("第一次玩？從 AI 教練開始")} />
          <SmallCard href="/inspect" tone="blue" icon={ScanSearch} title={t("手牌檢查")} desc={t("查向聽數、聽牌與台數")} />
        </>}
      </section>}

      <nav className="mt-8 flex flex-wrap justify-center gap-3 text-sm" aria-label={t("更多")}>
        {([
          ["/shop", Palette, t("外觀商店")],
          ["/profile", Award, t("成就與檔案")],
          ["/agents", Bot, t("社群 AI")],
          ["/lab", FlaskConical, t("實驗室")],
        ] as const).map(([href, Icon, label]) => (
          <Link key={href} href={href}
            className="flex items-center gap-1.5 rounded-full bg-black/25 px-4 py-2 font-bold text-ivory-dim transition hover:-translate-y-0.5 hover:bg-black/40 hover:text-ivory">
            <Icon size={16} strokeWidth={2.4} aria-hidden="true" />{label}
          </Link>
        ))}
      </nav>

      <footer className="mt-10 flex flex-wrap justify-center gap-x-3 gap-y-1 text-xs text-mist">
        <span>© 2026 ShiYu Huang (黃士育)</span>
        <span aria-hidden="true">·</span>
        <a href={`${REPO}/blob/main/LICENSE`} target="_blank" rel="noopener noreferrer" className="underline hover:text-ivory">
          Apache-2.0
        </a>
        <span aria-hidden="true">·</span>
        <a href={REPO} target="_blank" rel="noopener noreferrer" className="underline hover:text-ivory">GitHub</a>
        <span aria-hidden="true">·</span>
        <a href="https://commons.wikimedia.org/wiki/File:Mahjong_eg_Macau.jpg" target="_blank"
          rel="noopener noreferrer" className="underline hover:text-ivory">
          Tile photo: Cangjie6 (CC BY-SA 4.0)
        </a>
      </footer>
    </main>
  );
}

const REPO = "https://github.com/ShiYu0318/mAIjong";

/** Toggle that sits in the same grid as the input fields: caption above, 44px control
 *  below, so the whole row shares one baseline. */
function RuleSwitch({ label, checked, onChange }: {
  label: string; checked: boolean; onChange: (checked: boolean) => void;
}) {
  const t = useT();
  return (
    <label className="flex min-w-0 flex-col gap-1.5 text-sm text-ivory-dim">
      <span>{label}</span>
      <span className="flex h-11 items-center justify-between gap-3 rounded-xl border border-white/10 bg-felt-deep px-3 text-sm text-ivory transition-colors hover:border-white/20">
        <span className="text-xs text-mist">{t(checked ? "開啟" : "關閉")}</span>
        <input type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)}
          aria-label={label} className="peer sr-only" />
        <span aria-hidden="true" className={`relative h-6 w-11 rounded-full transition-colors peer-focus-visible:ring-2 peer-focus-visible:ring-gold ${checked ? "bg-jade" : "bg-white/25"}`}>
          <span className={`absolute top-0.5 left-0.5 size-5 rounded-full bg-ivory shadow transition-transform ${checked ? "translate-x-5" : ""}`} />
        </span>
      </span>
    </label>
  );
}

const TONES = {
  amber: "from-[#d14200] via-[#d8301f] to-[#e31f4a]",
  blue: "from-[#196aff] via-[#3b5be8] to-[#6a3fe0]",
  green: "from-[#17845d] to-[#0e817d]",
  pink: "from-[#e60057] to-[#9542ff]",
  violet: "from-[#7454ff] to-[#196cf4]",
} as const;

function ModeCard({ tone, icon: Icon, className = "", children }: {
  tone: keyof typeof TONES; icon: LucideIcon; className?: string; children: React.ReactNode;
}) {
  return (
    <section className={`relative flex animate-rise flex-col overflow-hidden rounded-3xl bg-gradient-to-br p-6 shadow-[0_14px_40px_rgb(5_6_25/0.5)] ring-1 ring-white/15 ${TONES[tone]} ${className}`}>
      <Icon className="pointer-events-none absolute -top-5 -right-5 rotate-12 opacity-20" size={150} strokeWidth={1.6}
        aria-hidden="true" />
      <div className="relative flex flex-1 flex-col">{children}</div>
    </section>
  );
}

function SmallCard({ href, tone, icon: Icon, title, desc, className = "" }: {
  href: string; tone: keyof typeof TONES; icon: LucideIcon; title: string; desc: string; className?: string;
}) {
  return (
    <Link href={href} onClick={() => sfx.tap()}
      className={`group relative flex animate-rise flex-col items-start gap-2 overflow-hidden rounded-3xl bg-gradient-to-br p-4 shadow-[0_10px_30px_rgb(5_6_25/0.45)] ring-1 ring-white/15 transition hover:-translate-y-1 active:translate-y-0.5 sm:flex-row sm:items-center sm:gap-4 sm:p-5 ${TONES[tone]} ${className}`}>
      <span className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-white/20 shadow-[inset_0_1px_0_rgb(255_255_255/0.45),0_4px_10px_rgb(0_0_0/0.2)] ring-1 ring-white/30 transition group-hover:scale-110 sm:size-14"
        aria-hidden="true">
        <Icon size={28} strokeWidth={2.4} />
      </span>
      <span>
        <span className="block font-display text-lg font-black sm:text-xl">{title}</span>
        <span className="block text-xs text-white/85 sm:text-sm">{desc}</span>
      </span>
    </Link>
  );
}

function DailyBonus() {
  const t = useT();
  const profile = useAccount((s) => s.profile);
  const refresh = useAccount((s) => s.refreshProfile);
  const [claiming, setClaiming] = useState(false);  // a double tap must not claim twice
  const [claimed, setClaimed] = useState<number | null>(null);
  if (!profile) return <Panel className="h-32 animate-pulse" aria-hidden="true">{null}</Panel>;
  const { bonus } = profile;
  return (
    <Panel className={`relative overflow-hidden ${bonus.available ? "ring-2 ring-gold/70" : ""}`}>
      <div className="flex items-center gap-4">
        <span className={bonus.available ? "animate-float" : ""}><GameIcon icon={Gift} tone={bonus.available ? "orange" : "slate"} size={56} /></span>
        <div className="flex-1">
          <h2 className="font-display text-xl font-black">{t("每日補助")}</h2>
          <p className="text-sm text-mist">
            {bonus.available
              ? t("連續 {n} 天・今天可領 {coins}", { n: bonus.streak, coins: bonus.amount })
              : t("今天已領取，明天再來！")}
          </p>
        </div>
      </div>
      {claimed !== null && (
        <p className="absolute top-3 right-4 animate-stamp text-2xl font-black text-gold" aria-live="polite">+{claimed}</p>
      )}
      <GameButton variant="primary" size="md" className={`mt-4 w-full ${bonus.available ? "animate-pulse-glow" : ""}`}
        disabled={!bonus.available || claiming}
        onClick={async () => {
          setClaiming(true);
          try {
            const r = await profileApi.claimBonus();
            setClaimed(r.amount);
            sfx.coin();
            await refresh();
          } catch {
            sfx.error();
          } finally {
            setClaiming(false);
          }
        }}>
        <CoinIcon size={20} /> {bonus.available ? t("領取 {n}", { n: bonus.amount }) : t("已領取")}
      </GameButton>
    </Panel>
  );
}

function Missions() {
  const t = useT();
  const profile = useAccount((s) => s.profile);
  const refresh = useAccount((s) => s.refreshProfile);
  if (!profile) return <Panel className="h-56 animate-pulse" aria-hidden="true">{null}</Panel>;
  return (
    <Panel title={t("今日任務")} className="flex-1">
      <ul className="space-y-3">
        {profile.missions.map((m, i) => {
          const done = m.progress >= m.target;
          return (
            <li key={m.id} className="animate-rise rounded-2xl bg-black/20 p-3" style={{ animationDelay: `${i * 60}ms` }}>
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold">{translate(m.name)}</span>
                <span className="flex items-center gap-1 text-sm font-black text-gold"><CoinIcon size={16} />{m.reward}</span>
              </div>
              <div className="mt-2 flex items-center gap-3">
                <ProgressBar value={m.progress} max={m.target} className="flex-1"
                  color={done ? "linear-gradient(90deg,#43e0a3,#16a874)" : undefined} label={translate(m.name)} />
                {m.claimed ? (
                  <span className="flex items-center gap-1 text-sm text-jade"><Check size={14} strokeWidth={3} aria-hidden="true" />{t("已領")}</span>
                ) : done ? (
                  <GameButton size="sm" variant="green" className="animate-pulse-glow" onClick={async () => {
                    try {
                      await profileApi.claimMission(m.id);
                      sfx.coin();
                      await refresh();
                    } catch {
                      sfx.error();
                    }
                  }}>{t("領取")}</GameButton>
                ) : (
                  <span className="tabular text-sm text-mist">{m.progress}/{m.target}</span>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}

function describeError(e: ApiError): string {
  if (e.status === 404) return translate("找不到這個房間，請確認房間碼。");
  if (e.status === 409) return e.message;
  return translate("發生錯誤：{msg}", { msg: e.message });
}
