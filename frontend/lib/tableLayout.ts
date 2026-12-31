import { TILE_H, TILE_W } from "./tilePainter";

const ratio = TILE_H / TILE_W;
export const relSeat = (seat: number, me: number) => (seat - me + 4) % 4;
export type TableLayout = ReturnType<typeof tableLayout>;

// Reserve the header, racks and controls before subdividing the remaining felt.
export function tableLayout(W: number, H: number, handSize: 13 | 16 = 16, depth = false) {
  const compact = W < 740 || H < 560;
  const stacked = W < 700 && H > W;
  const portrait = H > W;
  const frameInset = W * (portrait ? .07 : .12);
  const frameRail = Math.max(7, Math.min(19, W * .016));
  const edgeSlope = frameInset / Math.max(1, H - 2*frameRail - 14);
  const handRows = stacked ? 2 : 1;
  const handW = Math.min(64, (W - 32) / (stacked ? 9.5 : handSize + 1.6), H * (stacked ? .064 : .119));
  const handH = handW * ratio;
  const footer = compact ? 58 : 74;
  const handBottom = footer + 4;
  const actionHeight = stacked ? 56 : 0;
  const bottom = H - handBottom - handRows * (handH + 6) - handH * .32 - actionHeight;
  const panel = compact ? 92 : 114;
  const topSpan = portrait ? W - 28 : W - 2 * (panel + 28);
  const topW = Math.min(32, topSpan / 18, H * .052);
  const topY = portrait ? 64 : 14;
  // The microphone/menu extend down to 56px. Keep both flower strips below them.
  const top = portrait ? topY + topW * ratio + (compact ? 48 : 56) : Math.max(62, topY + topW * ratio + 9);
  // Short displays put the side racks alongside the top controls.
  const rail = portrait ? 10 : compact ? 84 : 100;
  const L = Math.max(40, bottom - top - 4);
  const sideW = Math.min(32, L / 17, W * .049);
  const playW = W - 2 * rail;
  const taper = depth ? Math.min(W * (portrait ? .024 : .055), L * .15) : 0;
  const field = playW - 2 * (sideW * ratio + 9 + taper);
  const middle = field * (portrait ? .46 : H < 360 ? .58 : .51);
  const compass = Math.min(132, middle - 6, L * (stacked ? .32 : .39));
  return { W, H, frameInset, frameRail, edgeSlope, compact, stacked, portrait, panel, handRows, handW, handH, handBottom, footer,
    L, taper, playW, topW, topSpan, topY, sideW, field, middle, compass,
    cx: W / 2, cy: top + L / 2 };
}

export function seatCorner(rel: number, g: TableLayout) {
  const margin = g.panel / 2 + 12;
  const sideY = g.portrait ? g.cy - g.L / 2 - (g.compact ? 24 : 28) : Math.max(g.cy, 65 + g.panel / 2);
  const sideX = g.portrait ? margin : g.compact ? 27 : 33;
  return [
    { x: margin, y: g.H - g.footer / 2 },
    { x: g.W - sideX, y: sideY },
    { x: g.portrait && g.W >= 360 ? g.cx : margin, y: g.compact ? 30 : 34 },
    { x: sideX, y: sideY },
  ][rel];
}

export function seatStamp(rel: number, g: TableLayout) {
  const side = (g.field + g.middle) / 4;
  return [
    { x: g.cx, y: g.cy + g.L * .3 },
    { x: g.cx + side, y: g.cy },
    { x: g.cx, y: g.cy - g.L * .3 },
    { x: g.cx - side, y: g.cy },
  ][rel];
}

// Coordinates are local to each rotated seat. Extra rows grow away from the compass.
export function riverGrid(g: TableLayout, side: boolean, count: number) {
  const span = side ? g.L - 8 : g.middle - 8;
  const start = (side ? g.middle : g.compass) / 2 + 5;
  const depth = (side ? g.field : g.L) / 2 - start - 4;
  let w = 0;
  let columns = 1;
  for (let n = 1; n <= Math.max(20, count); n++) {
    const rows = Math.ceil(Math.max(count, 16) / n);
    const fit = Math.min(span / n, (depth - (rows - 1)) / rows / ratio);
    if (fit >= w) { w = fit; columns = n; }
  }
  if (count > columns) columns = Math.ceil(count / Math.ceil(count / columns));
  w = Math.max(1, Math.min(w, 38, g.W * .055));
  return { w, h: w * ratio, columns, start };
}

export function footerLayout(g: TableLayout, flowers: number) {
  const start = g.panel + 24;
  const available = g.W - start - (g.stacked ? 16 : Math.min(430, g.W * .52));
  const step = Math.max(12, Math.min(g.compact ? 26 : 32, available / Math.max(1, flowers)));
  const left = g.stacked ? 12 : start + step * flowers + 4;
  const bottom = g.stacked ? g.handBottom + g.handH * 2.32 + 12 : (g.footer - 56) / 2;
  return { start, step, left, bottom };
}
