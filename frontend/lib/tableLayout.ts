/** Table geometry shared by the Pixi canvas and the DOM overlays (seat panels, compass). */
import { TILE_H, TILE_W } from "./tilePainter";

export interface TableLayout {
  W: number;
  H: number;
  /** height of the central playing area */
  L: number;
  /** width of the central playing area, wider when the screen allows it */
  playW: number;
  cx: number;
  cy: number;
  handW: number;
  handH: number;
  /** discard (river) tile size */
  sd: number;
  sdH: number;
  /** Narrow or short screen: compact player panels. */
  compact: boolean;
  /** 2 on portrait phones: one row of 17 tiles would leave each about 20 px, too small to tap */
  handRows: 1 | 2;
  /** height of the whole hand area at the bottom (rows, gaps and margin) */
  handBlock: number;
}

export function tableLayout(W: number, H: number, handSize: 13 | 16 = 16): TableLayout {
  const compact = W < 640 || H < 560;
  if (compact && H > W * 1.25) {
    // portrait phone: the hand in two rows of about nine (tiles near fingertip size), the
    // table pushed to the top so the space goes to the hand and the action buttons
    const handW = Math.min(52, (W - 16) / 9.6);
    const handH = (handW * TILE_H) / TILE_W;
    const handBlock = handH * 2 + 6 + 18;
    // ~100 px between table and hand for the action buttons; short phones shrink the table
    const L = Math.max(220, Math.min(W - 24, H - handBlock - 100));
    const sd = Math.max(8, L / 22);
    // Give the two side players their own lanes. With playW === L all four
    // rivers shared the same centre line in portrait mode and overlapped.
    return { W, H, L, playW: Math.max(L, W - 44), cx: W / 2, cy: Math.max(52 + L / 2, (H - handBlock) / 2), handW, handH, sd, sdH: (sd * TILE_H) / TILE_W,
      compact, handRows: 2, handBlock };
  }
  const handW = Math.min(handSize === 13 ? 72 : 66, Math.max(28, (W - 48) / (handSize + 5)));
  const handH = (handW * TILE_H) / TILE_W;
  const handBlock = handH + (compact ? 60 : 88);
  const top = compact ? 18 : 22;
  const bottom = handBlock + (compact ? 26 : 28);
  const L = Math.max(120, Math.min(W - (compact ? 28 : 64), H - top - bottom));
  const playW = Math.max(L, Math.min(L * 1.45, W - (compact ? 280 : 320)));
  const cx = W / 2;
  const cy = top + L / 2 + Math.min(34, H * 0.045);
  const sd = Math.max(12, L / 18);
  return { W, H, L, playW, cx, cy, handW, handH, sd, sdH: (sd * TILE_H) / TILE_W, compact,
    handRows: 1, handBlock };
}

/** Seat position relative to the viewer: 0 bottom (you), 1 right, 2 top, 3 left. */
export const relSeat = (seat: number, me: number) => (seat - me + 4) % 4;

/** Horizontal lane for the two side players' rivers/overlays. */
export function sideLaneOffset(g: TableLayout): number {
  // Landscape phones have plenty of width but a short height.  The default
  // extra play width is too small there, pulling East/West rivers into the
  // compass. Give the side seats their own outer lanes.
  if (g.compact && g.W > g.H) {
    const edgeLane = Math.min(g.W * 0.36, g.W / 2 - 80);
    return Math.max((g.playW - g.L) / 2, edgeLane);
  }
  return g.H > g.W * 1.25
    ? Math.max(48, Math.min(90, g.W * 0.18))
    : (g.playW - g.L) / 2;
}

/** Player panels overlay the table corners, leaving the four discard rivers clear. */
export const PANEL_W = 144;

export function compassSize(g: TableLayout): number {
  return g.compact && g.H <= g.W * 1.25 ? Math.max(96, Math.min(124, g.L * 0.44)) : 124;
}

export function seatCorner(rel: number, g: TableLayout): { x: number; y: number } {
  const edgeX = g.compact ? 62 : 82;
  const panelW = g.compact ? 112 : PANEL_W;
  const panelH = g.compact ? 34 : 44;
  const sideOffset = sideLaneOffset(g);
  const opponentH = g.sdH * 0.98;
  const sideY = g.L / 2 - opponentH - 8 + (g.compact ? 20 : 24);
  const sideHandX = sideOffset + sideY;
  const sideGap = g.compact ? 28 : 45;
  const leftX = Math.max(panelW / 2 + 6, g.cx - sideHandX - panelW / 2 - sideGap);
  const rightX = Math.min(g.W - panelW / 2 - 6, g.cx + sideHandX + panelW / 2 + sideGap);
  const topHandY = g.cy - g.L / 2 + 8 + (g.compact ? 16 : 8);
  const topY = Math.max(panelH / 2 + 6, topHandY - panelH / 2 - (g.compact ? 6 : 8));
  const portrait = g.H > g.W * 1.25;
  if (g.compact && g.W > g.H) {
    const margin = panelW / 2 + 12;
    return [
      { x: margin, y: g.H - panelH / 2 - 10 },
      { x: g.W - margin, y: g.H * 0.52 },
      { x: g.W / 2, y: panelH / 2 + 12 },
      { x: margin, y: g.H * 0.52 },
    ][rel];
  }
  if (portrait) {
    const portraitSideX = panelW / 2 + 21;
    return [
      { x: edgeX, y: g.H - g.handBlock - 48 },
      { x: g.W - portraitSideX, y: g.cy },
      { x: g.cx, y: topY },
      { x: portraitSideX, y: g.cy },
    ][rel];
  }
  return [
    { x: edgeX, y: g.H - (g.compact ? 26 : 34) },
    { x: rightX, y: g.cy },
    { x: g.cx, y: topY },
    { x: leftX, y: g.cy },
  ][rel];
}

/** Where a seat's call stamp appears (in front of that player's river). */
export function seatStamp(rel: number, g: TableLayout): { x: number; y: number } {
  const d = g.L * 0.22;
  const side = sideLaneOffset(g) + d;
  return [
    { x: g.cx, y: g.cy + d },
    { x: g.cx + side, y: g.cy },
    { x: g.cx, y: g.cy - d },
    { x: g.cx - side, y: g.cy },
  ][rel];
}
