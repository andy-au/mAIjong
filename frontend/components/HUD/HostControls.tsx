"use client";
import { useRef } from "react";
import { SlidersHorizontal } from "lucide-react";
import { useGame } from "@/store/gameStore";

const levels = ["留空", "初學", "入門", "普通", "進階", "高手"];

export function HostControls() {
  const dialog = useRef<HTMLDialogElement>(null);
  const room = useGame(s => s.room);
  const seat = useGame(s => s.seat);
  const send = useGame(s => s.sender);
  if (!room || room.type !== "PRIVATE" || seat === null || room.host_seat !== seat ||
      room.status === "GAME_END") return null;
  const playing = room.status === "IN_GAME";
  const waiting = room.status === "WAITING";
  const control = (op: string, target?: number, level?: number | null) =>
    send?.({type:"HOST_CONTROL", payload:{op, seat:target, level}});
  return <>
    <button type="button" onClick={() => dialog.current?.showModal()} className="table-top-button gap-2 px-3">
      <SlidersHorizontal size={18}/>房主管理
    </button>
    <dialog ref={dialog} aria-label="管理私人牌桌"
      className="m-auto max-h-[90dvh] w-96 max-w-[94vw] overflow-auto rounded-2xl border border-gold/50 bg-felt-deep p-5 text-left text-ivory backdrop:bg-black/70">
      <form method="dialog" className="flex items-center justify-between">
        <strong className="text-lg text-gold">房主管理 · {room.code}</strong>
        <button aria-label="關閉管理" className="p-2">✕</button>
      </form>
      <ul className="my-3 divide-y divide-white/10">
        {room.seats.map((player,i) => <li key={i} className="flex min-h-14 items-center gap-3 text-sm">
          <span className="min-w-0 flex-1 truncate">{player?.name || "空位"}</span>
          {i === seat ? <span className="text-gold">房主</span> :
           playing ? <span className="text-mist">{player?.is_bot ? "AI" : player?.taken_over ? "AI 代打" : player?.connected ? "在線" : "離線"}</span> :
           player && !player.is_bot ?
             <button className="rounded-lg border border-red-300/40 px-3 py-2 text-red-200" onClick={()=>{
               if (confirm("移除「"+player.name+"」？"+(waiting ? "座位將空出。" : "下一把由 AI 接手。"))) control("remove",i);
             }}>移除</button> :
             <select aria-label={`座位 ${i+1} 難度`} value={player?.bot_level ?? 0}
               onChange={e => control("bot",i,Number(e.target.value)||null)}
               className="rounded-lg border border-gold/40 bg-felt-deep p-2">
               {levels.map((name,n) => (waiting || n > 0) && <option key={n} value={n}>{n ? "AI · " : ""}{name}</option>)}
             </select>}
        </li>)}
      </ul>
      {playing && <>
        <p className="mb-3 text-xs text-mist">結算時可移除玩家或調整 AI 難度。</p>
        <button className="w-full rounded-lg bg-gold p-3 font-bold text-felt-deep" onClick={()=>{
          control(room.paused ? "resume" : "pause");
          dialog.current?.close();
        }}>{room.paused ? "繼續牌局" : "暫停牌局"}</button>
      </>}
      <button className="mt-3 w-full rounded-lg border border-red-300/40 p-3 text-red-200" onClick={()=>{
        if (confirm("確定解散房間？所有玩家會離桌，未完成的牌局不計分。")) control("close");
      }}>解散房間</button>
    </dialog>
  </>;
}
