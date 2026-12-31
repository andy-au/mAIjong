import { finishes } from "./tableStyle";
import type { TileBack } from "./tilePainter";

// Paint the edge in screen coordinates so the light stays above every seat.
export function raisedTile(face: HTMLCanvasElement | null, back: TileBack, rel: number, standing: boolean) {
  const canvas = document.createElement("canvas");
  canvas.width = 120;
  canvas.height = 160;
  const c = canvas.getContext("2d")!;
  const side = rel % 2 === 1;
  const w = !standing && side ? 80 : 60;
  const h = !standing && side ? 60 : 80;
  // For upright hands the visible cap follows the rack, not the river.
  const rotation = standing ? (rel ? Math.PI : 0) : rel * Math.PI / 2;
  c.scale(2, 2);
  c.translate(30, 40);
  c.rotate(rotation);
  c.translate(-w / 2, -h / 2);
  const paint = (y: number, height: number, colors: readonly string[], horizontal = false) => {
    const gradient = horizontal ? c.createLinearGradient(0, 0, w, 0) : c.createLinearGradient(0, y, 0, y + height);
    colors.forEach((color, i) => gradient.addColorStop(i / (colors.length - 1), color));
    c.fillStyle = gradient;
    c.beginPath();
    c.roundRect(.6, y, w - 1.2, height, 6);
    c.fill();
  };
  const colors = finishes[back];
  const y = standing ? (side ? 21 : rel ? 14 : 10) : 0;
  const base = standing ? (side ? 65 : 79) : h - 9;
  if (standing) {
    paint(0, base, [colors[2],colors[0],colors[1],colors[2]], true);
    const lip = face ? 3 : 0;
    paint(lip, base - lip - 3, ["#bbb194","#fffcec","#fff8df","#d7ceb3"], true);
    paint(y-3, base-y+3, face ? ["#e7ddc8","#a29983"] : [colors[0],colors[2]]);
  } else {
    paint(3, h-3, ["#241a12", "#241a12"]);
    paint(2, h-4, [colors[2],colors[1],colors[2]], true);
    paint(2, h-6, ["#918976","#e3dbc6","#c8c0ad","#817967"], true);
  }
  const height = base - y;
  paint(y, height, face ? ["#fffef7","#fcf7e9"] : colors);
  c.clip();
  c.translate(w / 2, y + height / 2);
  if (!standing) c.rotate(-rotation);
  const a = !standing && side ? height : w;
  const b = !standing && side ? w : height;
  c.save();
  if (face) {
    c.drawImage(face, -a/2, -b/2, a, b);
  } else {
    c.strokeStyle = "#fff3c18c";
    c.lineWidth = 1.1;
    c.beginPath();
    c.roundRect(-a/2+4,-b/2+4,a-8,b-8,4);
    c.stroke();
    c.scale(1,b/65);
    for (let i=0; i<8; i++) {
      c.rotate(Math.PI/4);
      c.beginPath();
      c.ellipse(0,9,4,8,0,0,Math.PI*2);
      c.stroke();
    }
  }
  c.restore();
  if (!standing) c.rotate(rotation);
  c.translate(-w/2, -height/2);
  paint(0,height,["#ffffff50","#ffffff03","#00000002","#44230015"]);
  c.strokeStyle = "#ffffff70";
  c.lineWidth = 2.5;
  c.stroke();
  return canvas;
}

// Left-hand projection in screen space. The right rack reuses it mirrored.
// One pitch of the row is (−run, 50). The vertical edges stay plumb.
export function sideTile(back: TileBack, run: number) {
  const canvas = document.createElement("canvas");
  const cap = 34, rise = 94;
  canvas.width = (cap + run) * 2;
  canvas.height = (50 + rise) * 2;
  const c = canvas.getContext("2d")!;
  const [light, mid, dark] = finishes[back];
  c.scale(2, 2);
  function plane(x: number, y: number, skew: number, dy: number, width: number, height: number,
    colors: string[], ornament = false) {
    c.save();
    c.transform(1, dy, skew, 1, x, y);
    const fill = c.createLinearGradient(0, 0, 0, height);
    colors.forEach((color,i)=>fill.addColorStop(i/(colors.length-1), color));
    c.fillStyle = fill;
    c.beginPath();
    c.roundRect(0, 0, width, height, Math.min(4,width*.2));
    c.fill();
    c.strokeStyle = "#271e1370";
    c.lineWidth = 1.6;
    c.stroke();
    if (ornament) {
      c.scale(width / 60, height / 80);
      c.strokeStyle = "#fff6c067";
      c.lineWidth = 2;
      c.strokeRect(5, 5, 50, 70);
      c.translate(30,40);
      for (let i=0; i<6; i++) {
        c.rotate(Math.PI/3);
        c.beginPath();
        c.ellipse(0,10,6,10,0,0,Math.PI*2);
        c.stroke();
      }
    }
    c.restore();
  }
  plane(run,0,-run/50,0,cap,50,["#ede6cd","#fffef4","#faf5de"]);
  plane(cap,50,0,-50/run,run,rise,[light,mid,mid,dark],true);
  plane(0,50,0,0,cap,rise,["#fffce8","#e0dbc8","#c9bfa3"]);
  plane(cap-8,50,0,0,8,rise,[light,mid,dark]);
  return canvas;
}
