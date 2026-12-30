"use client";

import dynamic from "next/dynamic";
import { TableFelt, TableHud, useTableLayout } from "@/components/Board/TableOverlay";
import { TableStyleButton } from "@/components/Board/TableStyleButton";
import type { GameView } from "@/lib/protocol";

const Canvas = dynamic(() => import("@/components/Board/TableCanvas").then(m=>m.TableCanvas), {ssr:false});
const hand = [1,2,3,5,5,6,7,8,10,11,12,19,20,21,31,31,22];
const view: GameView = {
  game_id:"studio", hand_size:16, phase:"DISCARD", turn:0, dealer:2, dealer_streak:0,
  round_wind:0, drawable:28, wall_remaining:38, dice:[4,2,6], break_seat:3, last_discard:[3,26],
  last_draw:22, acting:[0], you:0, result:null,
  players:[[27,12,32,25,9,17,4,23],[30,29,18,31,13,14,8,33],
    [9,16,1,18,28,11,25,30],[28,3,0,21,11,32,20,26]].map((discards,seat)=>({
      seat, seat_wind:(seat+2)%4, hand:seat?null:hand, hand_count:seat===0?17:seat===2?13:16,
      melds:seat===2?[{type:"PON",tiles:[24,24,24],called:24,from_player:1}]:[],
      flowers:[[34,39],[35],[41],[36,38]][seat], discards, score:[240,-80,160,-320][seat], declared_ting:false,
    })),
};
const fixed = {view, names:["小龍","阿晴","老陳","阿樂"]};

export default function Preview(){
  const [ref,g] = useTableLayout();
  return <main ref={ref} className="relative h-dvh overflow-hidden bg-[#20150f]">
    {g && <TableFelt g={g}/>}
    <Canvas fixed={fixed}/>
    {g && <TableHud g={g} {...fixed} roundNumber={3}/>}
    <div className="absolute right-3 top-3"><TableStyleButton/></div>
  </main>;
}
