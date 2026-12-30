import { finishes } from "./tableStyle";
import type { TileBack } from "./tilePainter";

// Paint the edge in screen coordinates so the light stays above every seat.
export function raisedTile(face: HTMLCanvasElement | null, back: TileBack, rel: number) {
  const canvas = document.createElement("canvas");
  canvas.width = 120;
  canvas.height = 160;
  const c = canvas.getContext("2d")!;
  const w = rel % 2 ? 80 : 60;
  const h = rel % 2 ? 60 : 80;
  const top = h - (face ? 9 : 13);
  c.scale(2, 2);
  c.translate(30, 40);
  c.rotate(rel * Math.PI / 2);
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
  paint(3, h - 3, ["#241a12", "#241a12"]);
  paint(2, h - 4, face ? [colors[2],colors[1],colors[2]] : ["#837e68","#ebe4ce","#c1bba2","#736f61"], true);
  if (face) paint(2, h - 6, ["#918976","#e3dbc6","#c8c0ad","#817967"], true);
  paint(0, top, face ? ["#fffef7","#fcf7e9"] : colors);
  c.clip();
  c.translate(w / 2, top / 2);
  c.rotate(-rel * Math.PI / 2);
  const a = rel % 2 ? top : w;
  const b = rel % 2 ? w : top;
  if (face) {
    c.drawImage(face, -a/2, -b/2, a, b);
  } else {
    c.strokeStyle = "#fff3c18c";
    c.lineWidth = 1.1;
    c.beginPath();
    c.roundRect(-a/2+4,-b/2+4,a-8,b-8,4);
    c.stroke();
    for (let i=0; i<8; i++) {
      c.rotate(Math.PI/4);
      c.beginPath();
      c.ellipse(0,9,4,8,0,0,Math.PI*2);
      c.stroke();
    }
  }
  c.rotate(rel * Math.PI / 2);
  c.translate(-w/2, -top/2);
  paint(0,top,["#ffffff50","#ffffff03","#00000002","#44230015"]);
  c.strokeStyle = "#ffffff70";
  c.lineWidth = 2.5;
  c.stroke();
  return canvas;
}
