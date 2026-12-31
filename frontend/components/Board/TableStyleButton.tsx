"use client";

import { useRef } from "react";
import { Palette, X } from "lucide-react";
import { WIN_EFFECTS } from "@/lib/cosmetics";
import { TILE_BACKS, tileBack, type TileBack } from "@/lib/tilePainter";
import { changeStyle, finishes, tableCloths, useTableStyle } from "@/lib/tableStyle";
import { useAccount } from "@/store/accountStore";

export function TableStyleButton({onClose}: {onClose?: () => void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const style = useTableStyle();
  const equipped = useAccount(s => s.profile?.equipped);
  const backs = style.depth ? finishes : TILE_BACKS;
  return <>
    <button className="table-top-button gap-2 px-3" onClick={() => dialog.current?.showModal()}>
      <Palette size={16}/>牌桌外觀
    </button>
    <dialog aria-label="牌桌外觀" ref={dialog} onClose={onClose}
      className="m-auto max-h-[90dvh] w-[min(92vw,370px)] overflow-auto rounded-2xl border border-[#b59959] bg-[#0a2926] p-5 text-[#fff7dc] shadow-2xl backdrop:bg-black/35">
      <div className="flex items-center justify-between text-lg font-bold">牌桌外觀
        <button aria-label="完成" className="p-2" onClick={()=>dialog.current?.close()}><X size={20}/></button>
      </div>
      <div className="style-options">
        {["平面","2.5D"].map((text,i)=><button key={text} aria-pressed={style.depth === !!i}
          onClick={()=>changeStyle({depth:!!i})}>{text}</button>)}
      </div>
      <h3>桌布</h3>
      <div className="style-options">
        {Object.entries(tableCloths).map(([id,colors],i)=><button key={id}
          aria-pressed={(style.cloth ?? (style.depth ? "sandalwood" : equipped?.table ?? "emerald")) === id} onClick={()=>changeStyle({cloth:id})}>
          <i style={{background:`linear-gradient(145deg,${colors})`}}/>{["檀金","翠玉","深海","酒紅","紫晶"][i]}</button>)}
      </div>
      <h3>牌背</h3>
      <div className="style-options">
        {Object.entries(backs).map(([id,colors],i)=><button key={id}
          aria-pressed={(style.back ?? (style.depth ? "rouge" : tileBack())) === id} onClick={()=>changeStyle({back:id as TileBack})}>
          <i style={{background:`linear-gradient(145deg,${colors})`}}/>{[style.depth?"翡翠":"橙","寶藍","朱紅","鎏金","墨色"][i]}</button>)}
      </div>
      <h3>胡牌特效</h3>
      <div className="style-options">
        {Object.entries(WIN_EFFECTS).map(([id,fx],i)=><button key={id}
          aria-pressed={(style.effect ?? equipped?.win_effect ?? "gold") === id} onClick={()=>changeStyle({effect:id})}>
          <fx.icon className="mx-auto mb-1" size={18} color={fx.colors[0]}/>{["金光","煙花","櫻花","雷電"][i]}</button>)}
      </div>
      <label className="mt-4 block text-sm">我的稱號 · 同桌可見
        <input className="mt-2 block w-full rounded-lg border border-white/25 bg-black/25 p-2 text-base"
          maxLength={6} placeholder="最多 6 字" value={style.title} onChange={e=>changeStyle({title:e.target.value})}/>
      </label>
      <button className="mt-4 w-full rounded-lg bg-[#efce87] py-2 font-bold text-[#142522]"
        onClick={()=>dialog.current?.close()}>返回牌桌</button>
    </dialog>
  </>;
}
