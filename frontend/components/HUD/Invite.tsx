"use client";
import { gameFor } from "@/lib/rulesets";
import { useRef } from "react";
import { QRCodeSVG } from "qrcode.react";
import { QrCode } from "lucide-react";
import type { RoomInfo } from "@/lib/protocol";

export function Invite({room}: {room: RoomInfo}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const link = typeof location === "undefined" ? "" : new URL("/room/" + room.room_id, location.origin).href;
  const text = `來雀龍打${gameFor(room.config).label}！房間碼 ${room.code}\n${link}`;
  return <>
    <button type="button" className="table-top-button gap-2 px-3" onClick={()=>dialog.current?.showModal()}>
      <QrCode size={18}/>邀請朋友
    </button>
    <dialog ref={dialog} aria-label="邀請朋友" className="m-auto max-h-[92dvh] w-80 max-w-[92vw] overflow-y-auto rounded-2xl border border-gold/60 bg-felt-deep p-5 text-center text-ivory backdrop:bg-black/70">
      <form method="dialog" className="flex items-center justify-between"><strong>掃碼入桌</strong><button aria-label="關閉邀請" className="p-2">✕</button></form>
      <QRCodeSVG value={link} size={196} marginSize={4} className="mx-auto rounded-lg" />
      <p className="my-3 text-2xl font-black tracking-widest text-gold">{room.code}</p>
      <a className="block rounded-xl bg-jade p-3 font-bold text-felt-deep" href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">用 WhatsApp 邀請</a>
      <p className="mt-3 text-xs text-mist">已開局可先觀戰，結算時接替 AI。</p>
    </dialog>
  </>;
}
