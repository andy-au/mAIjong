"use client";
import { type Game } from "@/lib/rulesets";
import { useState } from "react";
import type { ScoreHand } from "@/lib/protocol";

const colors = ["#ffce71","#69e7b6","#88cfff","#f698ab","#c3a5ff","#fff6dc","#9ee0de"];
const signed = (v:number) => v > 0 ? "+" + v : String(v);

function summarize(history:ScoreHand[]) {
  const rows = new Map<string, {name:string; wins:number; self:number; loss:number; net:number; points:number[]}>();
  history.forEach((h,index) => h.payments.forEach((delta,i) => {
    const name = h.names[i];
    const key = h.players?.[i] || name;
    const row = rows.get(key) ?? {name,wins:0,self:0,loss:0,net:0,points:Array(index+1).fill(0)};
    if (h.winner === i || h.winners?.includes(i)) {
      row.wins++;
      if (h.self_draw) row.self++;
    }
    if (h.loser === i) row.loss++;
    row.net += delta;
    row.points[index+1] = row.net;
    rows.set(key,row);
  }));
  return [...rows.values()].sort((a,b)=>b.net-a.net);
}

export function SessionStats({history,game}:{history:ScoreHand[];game:Game}) {
  const [notice,setNotice] = useState("");
  if (!history.length) return null;
  const rows = summarize(history);
  const graph = (i:number, j:number) => 300*i/history.length + "," + (38-34*j/max);
  const max = Math.max(1,...rows.flatMap(r=>r.points.map(Math.abs)));
  const leaders = (field: "net" | "self" | "loss") => {
    const best = Math.max(0,...rows.map(r => r[field]));
    return best ? rows.filter(r => r[field] === best).map(r => r.name).join("、") + " · " + best : "—";
  };
  const values = history.flatMap(h => (h.winning_values ?? []).map(v => ({
    value:v.value, name:h.names[v.seat], hand:h.hand,
  })));
  const peak = values.sort((a,b) => b.value-a.value)[0];
  const share = async () => {
    const canvas = document.createElement("canvas");
    canvas.width=960; canvas.height=510+rows.length*80;
    const c=canvas.getContext("2d")!;
    c.fillStyle="#0a2e28"; c.fillRect(0,0,960,canvas.height);
    c.strokeStyle="#dcb36b"; c.lineWidth=3; c.strokeRect(22,22,916,canvas.height-44);
    const label=(s:string,x:number,y:number,color:string,font=32,width=300) => {
      c.fillStyle=color;c.font="bold "+font+"px sans-serif";c.fillText(s,x,y,width);
    };
    label("雀龍",60,104,"#ffce71",54);
    label(game.label+"   ·   "+history.length+" 把",585,100,"#eee9d9",30,325);
    const xs=[60,390,515,640,775];
    ["玩家","糊牌","自摸","放槍","淨分"].forEach((s,i)=>label(s,xs[i],185,"#afccc0",27));
    rows.forEach((r,i)=>{
      [r.name,r.wins,r.self,r.loss,signed(r.net)].forEach((v,k)=>label(String(v),xs[k],245+80*i,colors[i%colors.length],31,k===4?135:300));
    });
    c.save();c.translate(60,canvas.height-300);c.scale(2.8,2.8);
    c.lineWidth=1;c.strokeStyle="#639287";c.stroke(new Path2D("M0 38 H300"));
    rows.forEach((r,i)=>{c.strokeStyle=colors[i%colors.length];c.stroke(new Path2D("M"+r.points.map((p,k)=>graph(k,p)).join(" L")));});
    c.restore();
    label("每位玩家由入座起計，接手前的得分歸原玩家。",60,canvas.height-52,"#afccc0",22,800);
    const blob=await new Promise<Blob|null>(resolve=>canvas.toBlob(resolve));
    if(!blob){setNotice("圖片製作失敗，請再試一次");return;}
    const file=new File([blob],"雀龍戰績.png",{type:"image/png"});
    try {
      if(navigator.canShare?.({files:[file]})){await navigator.share({files:[file]});return;}
    }catch(e){if(e instanceof Error && e.name==="AbortError")return;}
    const a=document.createElement("a");a.download=file.name;a.href=URL.createObjectURL(file);a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  };
  return <details className="mb-3 rounded-lg bg-black/20 p-3">
    <summary className="cursor-pointer font-bold text-gold">全場戰績 · {history.length} 把</summary>
    <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
      {[["大贏家",leaders("net")],["自摸王",leaders("self")],["放槍王",leaders("loss")],
        [game.unit === "faan" ? "最高番數" : "最高台數",peak ? peak.name+" · "+peak.value+"（第 "+peak.hand+" 把）" : "—"]]
        .map(([label,value]) => <div key={label} className="rounded-lg bg-white/5 p-2">
          <dt className="mb-1 text-mist">{label}</dt><dd className="break-words font-bold text-ivory">{value}</dd>
        </div>)}
    </dl>
    <table className="my-3 w-full text-right text-xs tabular"><thead><tr><th className="text-left">玩家</th><th>糊牌</th><th>自摸</th><th>放槍</th><th>淨分</th></tr></thead>
      <tbody>{rows.map((r,i)=><tr key={i} style={{color:colors[i%colors.length]}}>
        <td className="max-w-24 truncate py-1 text-left">{r.name}</td><td>{r.wins}</td><td>{r.self}</td><td>{r.loss}</td><td>{signed(r.net)}</td>
      </tr>)}</tbody></table>
    <svg viewBox="-2 -2 304 80" role="img" aria-label="各玩家累計淨分走勢" className="mx-auto max-h-32 w-full">
      <path d="M0 38 H300" stroke="#639287" strokeDasharray="3 3"/>
      {rows.map((r,i)=><polyline key={i} fill="none" stroke={colors[i%colors.length]} strokeWidth="1.5" points={r.points.map((p,k)=>graph(k,p)).join(" ")}/>)}
    </svg>
    <p className="my-2 text-xs text-mist">淨分由各人入座起計，接手前的分數歸原玩家。</p>
    <button onClick={share} className="rounded-lg bg-gold px-3 py-2 font-bold text-felt-deep">分享或下載戰績圖片</button> {notice}
  </details>;
}
