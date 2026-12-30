"use client";
import { HostControls } from "@/components/HUD/HostControls";
import { Invite } from "@/components/HUD/Invite";

import { useTableScreen } from "@/components/Pwa/TableScreen";
import { volume, setVolume } from "@/lib/tableVoice";
import { announce, callsEnabled, packSelected, selectPack, setCalls, stopCalls, unlockCalls } from "@/lib/cantonese";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Menu, X } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ActionBar, ReadyWaits } from "@/components/HUD/ActionBar";
import { AwayNotice } from "@/components/HUD/AwayNotice";
import { CoachNote } from "@/components/HUD/CoachNote";
import { ScenarioBanner, ScenarioFeedback } from "@/components/HUD/ScenarioPanel";
import { HintPanel } from "@/components/HUD/HintPanel";
import { ResultOverlay } from "@/components/HUD/ResultOverlay";
import { PushToTalk } from "@/components/HUD/PushToTalk";
import { VoiceBubble } from "@/components/HUD/VoiceBubble";
import { ScoreHistory } from "@/components/HUD/ScoreHistory";
import { RoomRules } from "@/components/HUD/RoomRules";
import { SidePanel } from "@/components/HUD/SidePanel";
import { HandList, TableAnnouncer, useTableKeys } from "@/components/HUD/TableAccess";
import { TableFelt, TableHud, useTableLayout } from "@/components/Board/TableOverlay";
import { DealAnimation } from "@/components/Board/DealAnimation";
import { SoundToggle } from "@/components/Game/SoundToggle";
import { GameButton } from "@/components/Game/GameButton";
import { WaitingRoom } from "@/components/HUD/WaitingRoom";
import { ApiError, loadTicket, pendingTicket, rooms, saveTicket } from "@/lib/api";
import { MissingState } from "@/components/Game/MissingState";
import type { RoomInfo } from "@/lib/protocol";
import { LocaleToggle } from "@/components/I18n/LocaleToggle";
import { localName, translate, useT } from "@/lib/i18n";
import { footerLayout } from "@/lib/tableLayout";
import { windName } from "@/lib/tiles";
import { GameSocket } from "@/lib/ws";
import { useGame } from "@/store/gameStore";

const TableCanvas = dynamic(() => import("@/components/Board/TableCanvas").then((m) => m.TableCanvas), {
  ssr: false,
});

const STATUS_TEXT: Record<string, string> = {
  connecting: "連線中…",
  reconnecting: "連線中斷，重新連線中…",
  closed: "已離線",
};

export default function RoomPage() {
  const { id } = useParams<{ id: string }>();
  const [ticket, setTicket] = useState<{ seat: number; token: string } | null | undefined>(undefined);
  const [name, setName] = useState("");
  const [pendingJoin, setPendingJoin] = useState<string | null>(null);
  const [joinError, setJoinError] = useState<string | null>(null);
  const [showRules, setShowRules] = useState(false);
  const [showChat, setShowChat] = useState(false);
  const [showMenu, setShowMenu] = useState(false);
  const [callsOn, setCallsOn] = useState(callsEnabled);
  const [showScores, setShowScores] = useState(false);
  /** the table an invite link points at, looked up before offering a seat */
  const [invite, setInvite] = useState<RoomInfo | "missing" | null>(null);
  const status = useGame((s) => s.status);
  const room = useGame((s) => s.room);
  const view = useGame((s) => s.view);
  // the server counts a hand as played the moment it ends; keep its number while its result shows
  const handOver = useGame((s) => s.win !== null || s.drawn);
  const played = room?.match?.hands_played ?? 0;
  const [handNo, setHandNo] = useState<number | null>(null);
  useEffect(() => {
    if (!handOver) setHandNo(played + 1);
  }, [handOver, played]);
  const seat = useGame((s) => s.seat);
  const error = useGame((s) => s.error);
  const latency = useGame(s => s.latency);
  const auto = seat !== null && room?.seats[seat]?.taken_over;
  const toggleAuto = () => {
    useGame.getState().sender?.({type:"AUTOPLAY",payload:{enabled:!auto}});
    setShowMenu(false);
  };
  const declareBao = useGame((s) => s.declareBao);
  const t = useT();
  const [tableRef, layout] = useTableLayout(room?.config.hand_size ?? 16);
  useTableKeys();
  const screenControls = useTableScreen(Boolean(view && ticket));

  useEffect(() => {
    const saved = loadTicket(id);
    setPendingJoin(saved ? null : pendingTicket(id));
    setTicket(saved);
  }, [id]);

  useEffect(() => {
    if (ticket !== null) return;
    rooms.get(id).then(setInvite).catch(() => setInvite("missing"));
  }, [id, ticket]);

  useEffect(() => {
    if (!ticket && !pendingJoin) return;
    useGame.getState().reset();
    const sock = new GameSocket(id, ticket?.token ?? null);
    sock.connect();
    if (ticket) {
      window.addEventListener("pointerdown",unlockCalls);
      window.addEventListener("keydown",unlockCalls);
      window.addEventListener("pageshow",unlockCalls);
    }
    return () => {
      window.removeEventListener("pointerdown",unlockCalls);
      window.removeEventListener("keydown",unlockCalls);
      window.removeEventListener("pageshow",unlockCalls);
      sock.close();
      stopCalls();
    };
  }, [id, ticket, pendingJoin]);

  useEffect(() => {
    if (!pendingJoin) return;
    let stopped = false;
    const check = async () => {
      try {
        const j = await rooms.joinStatus(id, pendingJoin);
        if (!stopped && !j.pending && j.seat !== null && j.ws_token) {
          saveTicket(id, j);
          setPendingJoin(null);
          setTicket({ seat: j.seat, token: j.ws_token });
        }
      } catch (err) {
        if (!stopped && err instanceof ApiError && [403, 404, 409].includes(err.status)) {
          pendingTicket(id, true);
          setPendingJoin(null);
          setJoinError("候位已失效，請重新入座。");
        }
      }
    };
    void check();
    const timer = window.setInterval(() => void check(), 2000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [id, pendingJoin]);

  if (ticket === undefined) return null;
  if (room?.room_id === id && room.disbanded)
    return <MissingState title="房間已解散" message="房主已結束這桌牌局。" linkLabel="回大廳" />;
  if (status === "closed" && room?.room_id === id)
    return <MissingState title="已離桌" message="座位已失效，請返回大廳。" linkLabel="回大廳" />;

  if (ticket === null) {
    if (pendingJoin && room?.room_id === id && view?.you === null) {
      const labels = room.seats.map(s => s ? localName(s.name) : "");
      const masked = { ...view, players: view.players.map(p => ({ ...p, hand: null })) };
      return <main className="flex h-dvh flex-col bg-felt-deep">
        <header className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
          <span role="status" className="font-bold text-gold">{status === "open" ? "觀戰中 · 本局結算後自動入座" : "觀戰重新連線中…"}</span>
          <Link href="/" className="shrink-0 text-mist">回大廳</Link>
        </header>
        <section ref={tableRef} className="relative min-h-0 flex-1 overflow-hidden">
          {layout && <TableFelt g={layout} />}
          <TableCanvas fixed={{view:masked, names:labels}} />
          {layout && <TableHud g={layout} view={masked} names={labels}
            roundNumber={((view.dealer - (room.match?.first_dealer ?? view.dealer) + 4) % 4) + 1} />}
        </section>
      </main>;
    }
    if (invite === null) return null;
    if (invite === "missing") {
      return <MissingState title={t("找不到這個房間。")} message={t("這一桌可能已經結束，或連結打錯了。")} linkLabel={t("回大廳")} />;
    }
    if (pendingJoin) {
      return <MissingState title={t("等待接管座位")} message={t("本局結束後會自動分配 AI 座位，下一局即可開始操作。")} linkLabel={t("回大廳")} />;
    }
    if (invite.status === "GAME_END") {
      return <MissingState title={t("牌局已經結束")} message={t("這一桌已經結束，請重新開桌。")} linkLabel={t("回大廳")} />;
    }
    if (invite.status === "WAITING" && !invite.seats.some((x) => x === null)) {
      return <MissingState title={t("這桌已經坐滿了。")} message={t("請朋友另開一桌並留空位給你。")} linkLabel={t("回大廳")} />;
    }
    return (
      <main className="mx-auto max-w-md px-5 py-16">
        <section className="panel animate-pop-in p-6 sm:p-8">
          <h1 className="font-display text-4xl font-black">{t("加入這一桌")}</h1>
          <p className="mt-2 text-mist">
            {t("房間碼")}{" "}
            <span className="tabular font-display text-xl font-black tracking-[0.18em] text-gold">{invite.code}</span>
          </p>
          {invite.status !== "WAITING" && <p className="mt-2 text-sm text-gold">{t("牌局進行中，加入後會在本局結束時接管 AI 座位")}</p>}
          <form className="mt-6 flex gap-2" onSubmit={async (e) => {
            e.preventDefault();
            try {
              const j = await rooms.join(id, name || undefined);
              if (j.pending && j.request_id) {
                saveTicket(id, j);
                setPendingJoin(j.request_id);
              } else if (j.seat !== null && j.ws_token) {
                saveTicket(id, j);
                setTicket({ seat: j.seat, token: j.ws_token });
              }
            } catch (err) {
              setJoinError(err instanceof ApiError ? err.message : t("無法加入"));
            }
          }}>
            <input value={name} onChange={(e) => setName(e.target.value.slice(0, 20))} placeholder={t("暱稱")}
              aria-label={t("暱稱")} className="min-w-0 flex-1 rounded-xl border border-white/10 bg-felt-deep px-3 py-2" />
            <GameButton type="submit" className="shrink-0">{t("入座")}</GameButton>
          </form>
          {joinError && <p role="alert" className="mt-3 font-bold text-zhong">{joinError}</p>}
        </section>
        <Link href="/" className="mt-6 inline-block text-mist underline">{t("回大廳")}</Link>
      </main>
    );
  }

  const dock = layout && footerLayout(layout, view?.players[view.you ?? 0]?.flowers.length ?? 0);
  const names = (room?.seats ?? []).map((s, i) => (s ? localName(s.name) : t("座位 {n}", { n: i + 1 })));
  // 包牌責任: only a 13-tile table that allows 包 may cover another player, and
  // only a player who is still uncovered can be offered.
  const canBao = (target: number) => Boolean(
    room && view && room.config.hand_size === 13 && room.config.hk_bao
    && view.phase !== "ENDED" && target !== seat
    && view.bao?.[String(target)] === undefined);

  if (room?.status === "WAITING" || (!view && room)) {
    return room.status === "WAITING" ? <WaitingRoom room={room} seat={seat} /> : <Loading />;
  }
  if (status === "closed") return <MissingState title="連線已結束" message="房間或入座憑證已失效，請返回大廳。" linkLabel="回大廳" />;
  if (!room) return <Loading text={t(STATUS_TEXT[status] ?? "載入中…")} />;

  return (
    <main className="flex h-dvh flex-col">
      <div className="flex min-h-0 flex-1">
        <section ref={tableRef} className="relative min-w-0 flex-1 overflow-hidden">
          {layout && <TableFelt g={layout} />}
          <TableCanvas />
          <DealAnimation g={layout} names={names} />
          {layout && view && (
            <TableHud g={layout} view={view} names={names}
              roundNumber={((view.dealer - (room.match?.first_dealer ?? view.dealer) + 4) % 4) + 1}
              timeLimit={room.config.time_limit}
              canBao={canBao}
              onBao={declareBao} />
          )}
          <h1 className="sr-only">雀龍 Powered by 麥醬</h1>
          <div className="mahjong-top-controls absolute top-3 right-4 z-10 flex items-start gap-2">
            <PushToTalk compact />
            <button type="button" aria-label="牌桌選單" aria-expanded={showMenu} aria-controls="table-controls-menu"
              onClick={() => setShowMenu((open) => !open)} className="table-top-button" style={{ width: 44, height: 44 }}>
              {showMenu ? <X size={22} aria-hidden="true" /> : <Menu size={22} aria-hidden="true" />}
            </button>
            {showMenu && <div id="table-controls-menu" aria-label="牌桌選單"
              className="absolute top-12 right-0 flex w-36 max-h-[calc(100dvh-5rem)] flex-col gap-1.5 overflow-y-auto rounded-xl border border-[#d4af37]/60 bg-[#10251e]/95 p-2 shadow-2xl">
              <div className="flex items-center justify-between px-1 text-sm text-ivory"><span>音效</span><SoundToggle className="table-top-button" /></div>
              <button onClick={() => { setShowRules(true); setShowMenu(false); }} className="table-top-button w-full justify-start px-3">規則</button>
              <button onClick={() => { setShowChat((open) => !open); setShowMenu(false); }} className="table-top-button w-full justify-start px-3">紀錄／聊天</button>
              <button onClick={() => { setShowScores(true); setShowMenu(false); }} className="table-top-button w-full justify-start px-3">{t("分數明細")}</button>
              <div className="rounded-lg border border-gold/30 bg-black/20 px-3 py-2 text-left">
                <div className="text-[10px] text-mist">{t("房間號碼")}</div>
                <div className="tabular mt-0.5 font-display text-lg font-black tracking-[0.18em] text-gold">{room.code}</div>
              </div>
              {room.seats.map((s,i) => s && !s.is_bot && i !== seat && <label key={i} className="px-1 text-xs text-mist">
                {names[i]} 音量
                <input type="range" min={0} max={1} step={0.05} defaultValue={volume(i)}
                  className="w-full accent-amber-400" onChange={e=>setVolume(i,e.target.valueAsNumber)} />
              </label>)}
              <HostControls />
              {room.type === "PRIVATE" && room.status === "IN_GAME" &&
                <button className="table-top-button px-2" onClick={toggleAuto}>{auto ? "接回手牌" : "本把 AI 代打"}</button>}
              <div className="rounded-lg bg-black/20 p-2 text-xs text-mist">
                {latency !== null && <div className="mb-1 text-gold">連線延遲 {latency} ms</div>}
                {room.seats.map((s,i) => s && i !== seat && !s.is_bot &&
                  <div className="flex gap-1" key={i}><span className="flex-1 truncate">{names[i]}</span>
                    <span>{s.taken_over ? "代打" : s.connected ? "在線" : "離線"}</span></div>)}
              </div>
              {room.type === "PRIVATE" && <Invite room={room} />}
              <label className="flex items-center justify-between px-1 py-2 text-sm">廣東話報牌
                <input type="checkbox" checked={callsOn} className="size-5 accent-amber-400"
                  onChange={e => {setCallsOn(e.target.checked); setCalls(e.target.checked);}}/>
              </label>
              {callsOn && <>
                <label className="flex items-center justify-between px-1 text-xs text-mist">用內置語音
                  <input type="checkbox" className="size-5 accent-amber-400" defaultChecked={packSelected()}
                    onChange={e=>selectPack(e.target.checked)} />
                </label>
                <button className="table-top-button px-2" onClick={()=>announce("DISCARD",8)}>試聽九萬</button>
              </>}
              <label className="flex items-center justify-between px-1 py-2 text-sm">單擊出牌
                <input type="checkbox" className="size-5 accent-amber-400"
                  defaultChecked={useGame.getState().singleTap}
                  onChange={e => {
                    const singleTap = e.target.checked;
                    useGame.setState({singleTap, selected:null});
                    try { localStorage.setItem("quelong.singleTap",String(singleTap)); } catch {}
                  }} />
              </label>
              {screenControls}
              <Link href="/" aria-label={t("回大廳")} className="table-top-button w-full justify-start px-3">回大廳</Link>
              <div className="flex items-center justify-between px-1 text-sm text-ivory"><span>語言</span><LocaleToggle /></div>
            </div>}
            <span className="sr-only">{t("房間")} {room.code} · {room.config.hand_size === 13 ? t("香港十三張") : t("台灣十六張")} · {view ? t("{wind}風圈・第 {n} 手", { wind: windName(view.round_wind), n: handNo ?? played }) : ""}</span>
          </div>
          {STATUS_TEXT[status] && <span className="absolute top-20 right-8 z-30 rounded bg-zhong/90 px-2 py-1 text-sm">{t(STATUS_TEXT[status])}</span>}
          {room.paused && <div role="status" className="absolute inset-0 z-40 grid place-content-center bg-black/70 text-center">
            <strong className="text-2xl text-gold">牌局暫停</strong>
            {seat === room.host_seat ?
              <button className="mt-4 rounded-xl bg-gold px-6 py-3 font-bold text-felt-deep"
                onClick={() => useGame.getState().sender?.({type:"HOST_CONTROL",payload:{op:"resume"}})}>繼續牌局</button> :
              <span className="mt-2 text-sm text-ivory">等候房主繼續</span>}
          </div>}
          <HandList />
          <TableAnnouncer />
          <div className="table-dock absolute right-3 z-10 flex h-14 items-center gap-2 overflow-x-auto"
            style={{ bottom: dock?.bottom, left: dock?.left }}>
            {auto && room.status === "IN_GAME" && <button className="ml-auto rounded-xl bg-gold px-3 py-2 font-bold text-felt-deep" onClick={toggleAuto}>接回手牌</button>}
            <ReadyWaits />
            <div className="table-actions ml-auto shrink-0"><ActionBar /></div>
          </div>
          {error && (
            <p role="alert" className="absolute top-3 left-1/2 z-10 -translate-x-1/2 rounded-md bg-zhong/90 px-3 py-1.5 text-sm">
              {error}
            </p>
          )}
          <HintPanel />
          <CoachNote />
          <AwayNotice names={names} />
          {room.scenario && <ScenarioBanner info={room.scenario} />}
          {room.scenario && <ScenarioFeedback info={room.scenario} />}
          <ResultOverlay names={names} />
          <VoiceBubble names={names} />
          <SeatDrawNotice />
        </section>
      </div>
      {showChat && <div className="fixed right-2 bottom-2 z-30 flex h-[min(70vh,560px)] w-[min(340px,calc(100vw-16px))] flex-col rounded-xl border border-gold/40 bg-felt-deep shadow-2xl sm:right-4 sm:bottom-4">
        <div className="flex justify-end border-b border-felt-line px-2 py-1"><button onClick={() => setShowChat(false)} aria-label="關閉聊天及紀錄" className="rounded px-2 py-0.5 text-mist hover:text-ivory">✕</button></div>
        <div className="min-h-0 flex-1"><SidePanel names={names} /></div>
      </div>}
      {showRules && <RoomRules room={room} onClose={() => setShowRules(false)} />}
      {showScores && <div role="dialog" aria-modal="true" aria-label={t("分數明細")}
        className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" onClick={() => setShowScores(false)}>
        <div className="panel max-h-[90dvh] w-full max-w-3xl overflow-auto p-5" onClick={(e) => e.stopPropagation()}>
          <div className="mb-3 flex justify-end"><button onClick={() => setShowScores(false)} aria-label={t("關閉分數明細")}>✕</button></div>
          <ScoreHistory room={room} names={names} />
        </div>
      </div>}
    </main>
  );
}

function Loading({ text = translate("載入中…") }: { text?: string }) {
  return <main className="flex h-dvh items-center justify-center text-mist">{text}</main>;
}

function SeatDrawNotice() {
  const t = useT();
  const draw = useGame((s) => s.seatDraw);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!draw) return;
    const timer = setTimeout(() => setNow(Date.now()), 4200);
    return () => clearTimeout(timer);
  }, [draw]);
  if (!draw || now - draw.at >= 4200) return null;
  return <div className="pointer-events-none absolute left-1/2 top-32 z-30 -translate-x-1/2 rounded-xl border border-gold/70 bg-felt-deep/95 px-4 py-2 text-center text-sm text-gold shadow-xl">
    <strong>{t("抓位完成")}</strong>
    <span className="ml-2">{["東", "南", "西", "北"].map((wind, offset) =>
      t("{wind}：{who}", { wind: t(wind), who: draw.names[(draw.dealer + offset) % 4] })).join(" · ")}</span>
  </div>;
}
