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
