/**
 * Procedural tile artwork drawn with Canvas 2D so the page's calligraphic web font
 * applies to the printed characters. The same canvases back PixiJS textures and
 * DOM <img> previews.
 *
 * Modified in this fork: the artwork follows the Taiwanese/Hokkien bamboo-slip tiles
 * (the kind made of split bamboo poles, as in the Wikipedia "Mahjong eg Hokkian"
 * photo): a narrow, tall tile with a bone-coloured face, the vertical seams of the
 * bamboo slats, a laminated edge and the classic pip layouts — rings for the dots,
 * bamboo stalks for the sticks, a bird on the one of bamboo.
 */
import { DRAGONS, FLOWERS, NUMERALS, WINDS } from "./tiles";

export const TILE_W = 56;
export const TILE_H = 96;
const DEPTH = 9; // coloured back layer visible below the face: the tile's thickness

/** Tile-back colours (cosmetic, SPEC design 8.6): [light, dark, edge]. */
export const TILE_BACKS = {
  jade: ["#2fbf8f", "#13805d", "#0c5a41"],
  sapphire: ["#4f8dff", "#2453c9", "#173a8f"],
  rouge: ["#ff6b81", "#c9284a", "#8e1832"],
  gilded: ["#ffd76a", "#d99a1b", "#9a6a0c"],
  midnight: ["#5a5f86", "#2a2e4c", "#171a30"],
} as const;
export type TileBack = keyof typeof TILE_BACKS;

let currentBack: TileBack = "jade";

/** Switch the back colour used for new tiles (cached canvases are keyed by it). */
export function setTileBack(back: TileBack) {
  currentBack = back in TILE_BACKS ? back : "jade";
}

export function tileBack(): TileBack {
  return currentBack;
}

// The bamboo-slip palette: aged bone, warm ink and the three traditional ink colours.
const C = {
  face: "#f7efdb",
  faceLow: "#e9dec0",
  faceEdge: "#c4b088",
  grain: "rgba(122, 98, 58, 0.18)",
  grainLight: "rgba(255, 255, 255, 0.45)",
  ink: "#241f18",
  red: "#a5312a",
  green: "#2f6a41",
  blue: "#2a5686",
  bamboo: "#d9c69f",
  bambooDark: "#b1976a",
};

type Pt = [number, number];

// Dots (筒): the classic ring-and-dot layout on a 0-1 grid inside the face.
const DOT_LAYOUT: Record<number, Pt[]> = {
  1: [[0.5, 0.5]],
  2: [[0.5, 0.28], [0.5, 0.72]],
  3: [[0.25, 0.24], [0.5, 0.5], [0.75, 0.76]],
  4: [[0.3, 0.29], [0.7, 0.29], [0.3, 0.71], [0.7, 0.71]],
  5: [[0.27, 0.25], [0.73, 0.25], [0.5, 0.5], [0.27, 0.75], [0.73, 0.75]],
  6: [[0.3, 0.21], [0.7, 0.21], [0.3, 0.5], [0.7, 0.5], [0.3, 0.79], [0.7, 0.79]],
  7: [[0.22, 0.15], [0.5, 0.15], [0.78, 0.15], [0.3, 0.4], [0.5, 0.52], [0.7, 0.64],
      [0.42, 0.78], [0.66, 0.9]],
  8: [[0.3, 0.16], [0.7, 0.16], [0.3, 0.39], [0.7, 0.39], [0.3, 0.62], [0.7, 0.62],
      [0.3, 0.85], [0.7, 0.85]],
  9: [[0.2, 0.18], [0.5, 0.18], [0.8, 0.18], [0.2, 0.5], [0.5, 0.5], [0.8, 0.5],
      [0.2, 0.82], [0.5, 0.82], [0.8, 0.82]],
};

// Sticks (條): bamboo stalks, laid out as on the classic set.
const STICK_LAYOUT: Record<number, Pt[]> = {
  2: [[0.33, 0.34], [0.67, 0.34]],
  3: [[0.5, 0.24], [0.33, 0.62], [0.67, 0.62]],
  4: [[0.33, 0.32], [0.67, 0.32], [0.33, 0.68], [0.67, 0.68]],
  5: [[0.27, 0.27], [0.73, 0.27], [0.5, 0.5], [0.27, 0.73], [0.73, 0.73]],
  6: [[0.27, 0.31], [0.5, 0.31], [0.73, 0.31], [0.27, 0.69], [0.5, 0.69], [0.73, 0.69]],
  7: [[0.5, 0.15], [0.27, 0.43], [0.5, 0.43], [0.73, 0.43], [0.27, 0.72], [0.5, 0.72],
      [0.73, 0.72]],
  8: [[0.32, 0.18], [0.68, 0.18], [0.32, 0.39], [0.68, 0.39], [0.32, 0.61], [0.68, 0.61],
      [0.32, 0.82], [0.68, 0.82]],
  9: [[0.24, 0.24], [0.5, 0.24], [0.76, 0.24], [0.24, 0.5], [0.5, 0.5], [0.76, 0.5],
      [0.24, 0.76], [0.5, 0.76], [0.76, 0.76]],
};

const FACE = { x: 3, y: 3, w: TILE_W - 6, h: TILE_H - DEPTH - 6 };

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number,
  r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

/** The seams of the split bamboo poles the tile is made of. */
function grain(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number) {
  const slats = 7;
  const sw = w / slats;
  for (let i = 1; i < slats; i++) {
    const px = x + i * sw;
    ctx.beginPath();
    ctx.moveTo(px, y);
    ctx.lineTo(px, y + h);
    ctx.strokeStyle = C.grain;
    ctx.lineWidth = 0.7;
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(px + 0.9, y);
    ctx.lineTo(px + 0.9, y + h);
    ctx.strokeStyle = C.grainLight;
    ctx.lineWidth = 0.7;
    ctx.stroke();
  }
}

/** The laminated edge: the tile is a stack of slats, so the side shows layers. */
function lamination(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number) {
  const layers = 3;
  for (let i = 1; i < layers; i++) {
    const py = y + (h * i) / layers;
    ctx.beginPath();
    ctx.moveTo(x + 1, py);
    ctx.lineTo(x + w - 1, py);
    ctx.strokeStyle = "rgba(60, 42, 20, 0.35)";
    ctx.lineWidth = 0.8;
    ctx.stroke();
  }
}

function body(ctx: CanvasRenderingContext2D, faceUp: boolean) {
  const [light, dark, edge] = TILE_BACKS[currentBack];
  const w = TILE_W - 2;
  const faceH = TILE_H - DEPTH - 2;
  // soft contact shadow
  ctx.save();
  ctx.shadowColor = "rgba(5, 6, 25, 0.35)";
  ctx.shadowBlur = 3;
  ctx.shadowOffsetY = 1.5;
  roundRect(ctx, 1, DEPTH, w, TILE_H - DEPTH - 1.5, 5);
  ctx.fillStyle = dark;
  ctx.fill();
  ctx.restore();
  // the reverse of the tile (its skin), visible on the edge and on face-down tiles
  const backGrad = ctx.createLinearGradient(0, DEPTH, 0, TILE_H);
  backGrad.addColorStop(0, light);
  backGrad.addColorStop(1, dark);
  roundRect(ctx, 1, DEPTH, w, TILE_H - DEPTH - 1.5, 5);
  ctx.fillStyle = backGrad;
  ctx.fill();
  ctx.strokeStyle = edge;
  ctx.lineWidth = 1;
  ctx.stroke();
  // the bamboo edge shows through as pale laminated layers
  ctx.save();
  roundRect(ctx, 1, DEPTH, w, TILE_H - DEPTH - 1.5, 5);
  ctx.clip();
  ctx.fillStyle = C.bamboo;
  ctx.fillRect(1, TILE_H - DEPTH - 1.5, w, DEPTH - 0.5);
  lamination(ctx, 1, TILE_H - DEPTH - 1.5, w, DEPTH - 0.5);
  ctx.restore();
  // face
  roundRect(ctx, 1, 1, w, faceH, 5);
  if (faceUp) {
    const g = ctx.createLinearGradient(0, 1, 0, faceH);
    g.addColorStop(0, C.face);
    g.addColorStop(1, C.faceLow);
    ctx.fillStyle = g;
  } else {
    const g = ctx.createLinearGradient(0, 1, 0, faceH);
    g.addColorStop(0, light);
    g.addColorStop(1, dark);
    ctx.fillStyle = g;
  }
  ctx.fill();
  ctx.strokeStyle = faceUp ? C.faceEdge : edge;
  ctx.lineWidth = 1;
  ctx.stroke();
  if (faceUp) {
    ctx.save();
    roundRect(ctx, 1, 1, w, faceH, 5);
    ctx.clip();
    grain(ctx, 1, 1, w, faceH);
    ctx.restore();
  }
  // top highlight
  ctx.beginPath();
  ctx.moveTo(8, 2.4);
  ctx.lineTo(TILE_W - 8, 2.4);
  ctx.strokeStyle = "rgba(255,255,255,0.8)";
  ctx.lineWidth = 1.1;
  ctx.stroke();
}

function backEmblem(ctx: CanvasRenderingContext2D, font: string) {
  const faceH = TILE_H - DEPTH - 2;
  const cx = TILE_W / 2;
  const cy = faceH / 2 + 1;
  ctx.beginPath();
  ctx.arc(cx, cy, 13, 0, Math.PI * 2);
  ctx.strokeStyle = "rgba(255,255,255,0.35)";
  ctx.lineWidth = 1.5;
  ctx.stroke();
  text(ctx, "麥", cx, cy + 1, 16, "rgba(255,255,255,0.55)", font);
}

function pos([u, v]: Pt): Pt {
  return [FACE.x + u * FACE.w, FACE.y + v * FACE.h];
}

/** One dot (筒): a ring with a smaller ring inside, as on the classic tiles. */
function pip(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = C.face;
  ctx.fill();
  ctx.lineWidth = Math.max(1.6, r * 0.34);
  ctx.strokeStyle = color;
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(x, y, r * 0.5, 0, Math.PI * 2);
  ctx.lineWidth = Math.max(1, r * 0.16);
  ctx.strokeStyle = color;
  ctx.stroke();
}

/** The colour of each dot on the classic set. */
function dotColor(n: number, i: number): string {
  switch (n) {
    case 1:
      return C.blue;
    case 2:
      return i === 0 ? C.green : C.blue;
    case 3:
      return [C.blue, C.green, C.red][i];
    case 4:
      return C.blue;
    case 5:
      return i === 2 ? C.red : C.blue;
    case 6:
      return i < 2 ? C.green : i < 4 ? C.blue : C.green;
    case 7:
      return i < 3 ? C.green : C.blue;
    case 8:
      return C.blue;
    default:
      return i < 3 ? C.red : i < 6 ? C.blue : C.green;
  }
}

function dots(ctx: CanvasRenderingContext2D, n: number) {
  const pts = DOT_LAYOUT[n];
  const r = n === 1 ? 19 : n <= 4 ? 10.5 : n <= 6 ? 8.8 : 7.2;
  pts.forEach((p, i) => {
    const [x, y] = pos(p);
    pip(ctx, x, y, r, dotColor(n, i));
  });
  if (n === 1) {
    // the one of dots is a large ring with a red heart
    const [x, y] = pos([0.5, 0.5]);
    ctx.beginPath();
    ctx.arc(x, y, 5.5, 0, Math.PI * 2);
    ctx.fillStyle = C.red;
    ctx.fill();
  }
}

/** One bamboo stalk (條): a green bar with its nodes. */
function bamboo(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number,
  color: string) {
  roundRect(ctx, x - w / 2, y - h / 2, w, h, w / 2);
  ctx.fillStyle = color;
  ctx.fill();
  // a pale stripe down the middle, the way the split bamboo catches the light
  ctx.beginPath();
  ctx.moveTo(x - w * 0.16, y - h / 2 + 1);
  ctx.lineTo(x - w * 0.16, y + h / 2 - 1);
  ctx.strokeStyle = "rgba(255,255,255,0.4)";
  ctx.lineWidth = Math.max(0.7, w * 0.16);
  ctx.stroke();
  // the node
  ctx.beginPath();
  ctx.moveTo(x - w / 2, y);
  ctx.lineTo(x + w / 2, y);
  ctx.strokeStyle = "rgba(255,255,255,0.65)";
  ctx.lineWidth = 1;
  ctx.stroke();
}

function sticks(ctx: CanvasRenderingContext2D, n: number) {
  if (n === 1) {
    bird(ctx);
    return;
  }
  const h = n <= 3 ? 30 : n <= 6 ? 20 : 15;
  STICK_LAYOUT[n].forEach((p, i) => {
    const [x, y] = pos(p);
    // the middle stalk of five, seven and nine is red
    const red = (n === 5 && i === 2) || (n === 7 && i === 1) || (n === 9 && i >= 3 && i <= 5);
    bamboo(ctx, x, y, 6.2, h, red ? C.red : C.green);
  });
}

/** The one of bamboo is a bird, the way the old Taiwanese tiles are carved. */
function bird(ctx: CanvasRenderingContext2D) {
  const [cx, cy] = pos([0.5, 0.5]);
  ctx.lineCap = "round";
  // tail: three long feathers sweeping up and to the right
  const feathers = [
    { dx: 19, dy: -17, color: C.green, w: 3 },
    { dx: 20, dy: -23, color: C.red, w: 2.4 },
    { dx: 15, dy: -27, color: C.green, w: 2.4 },
  ];
  feathers.forEach((f) => {
    ctx.beginPath();
    ctx.moveTo(cx + 1, cy + 3);
    ctx.quadraticCurveTo(cx + f.dx * 0.6, cy + f.dy * 0.3, cx + f.dx, cy + f.dy);
    ctx.strokeStyle = f.color;
    ctx.lineWidth = f.w;
    ctx.stroke();
  });
  // body
  ctx.beginPath();
  ctx.ellipse(cx - 3, cy + 7, 10, 8, -0.22, 0, Math.PI * 2);
  ctx.fillStyle = C.green;
  ctx.fill();
  // wing
  ctx.beginPath();
  ctx.ellipse(cx - 3, cy + 6, 6.5, 4.4, -0.3, 0, Math.PI * 2);
  ctx.fillStyle = "rgba(255,255,255,0.24)";
  ctx.fill();
  // head
  ctx.beginPath();
  ctx.arc(cx - 13, cy - 2, 5.4, 0, Math.PI * 2);
  ctx.fillStyle = C.green;
  ctx.fill();
  // crest
  ctx.beginPath();
  ctx.moveTo(cx - 15, cy - 6.5);
  ctx.lineTo(cx - 18, cy - 12);
  ctx.strokeStyle = C.red;
  ctx.lineWidth = 1.8;
  ctx.stroke();
  // beak and eye
  ctx.beginPath();
  ctx.moveTo(cx - 17, cy - 2.6);
  ctx.lineTo(cx - 21.5, cy - 0.4);
  ctx.lineTo(cx - 17, cy + 1);
  ctx.closePath();
  ctx.fillStyle = C.red;
  ctx.fill();
  ctx.beginPath();
  ctx.arc(cx - 14.6, cy - 4, 1.1, 0, Math.PI * 2);
  ctx.fillStyle = "#241f18";
  ctx.fill();
  // feet
  ctx.beginPath();
  ctx.moveTo(cx - 5, cy + 14);
  ctx.lineTo(cx - 6, cy + 19);
  ctx.moveTo(cx + 1, cy + 14);
  ctx.lineTo(cx, cy + 19);
  ctx.strokeStyle = C.red;
  ctx.lineWidth = 1.3;
  ctx.stroke();
}

function text(ctx: CanvasRenderingContext2D, s: string, x: number, y: number, size: number,
  color: string, font: string, weight = 600) {
  ctx.font = `${weight} ${size}px ${font}`;
  ctx.fillStyle = color;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(s, x, y);
}

/** Paint tile `id` (or a face-down tile when id is null) at the canvas origin. */
export function paintTile(ctx: CanvasRenderingContext2D, id: number | null, font: string) {
  body(ctx, id !== null);
  if (id === null) {
    backEmblem(ctx, font);
    return;
  }
  const cx = FACE.x + FACE.w / 2;
  if (id < 9) {
    text(ctx, NUMERALS[id], cx, FACE.y + FACE.h * 0.3, 33, C.ink, font, 700);
    text(ctx, "萬", cx, FACE.y + FACE.h * 0.68, 33, C.ink, font, 700);
  } else if (id < 18) {
    sticks(ctx, id - 8);
  } else if (id < 27) {
    dots(ctx, id - 17);
  } else if (id < 31) {
    text(ctx, WINDS[id - 27], cx, FACE.y + FACE.h / 2, 38, C.ink, font, 700);
  } else if (id === 31) {
    text(ctx, DRAGONS[0], cx, FACE.y + FACE.h / 2, 38, C.red, font, 700);
  } else if (id === 32) {
    text(ctx, DRAGONS[1], cx, FACE.y + FACE.h / 2, 36, C.green, font, 700);
  } else if (id === 33) {
    roundRect(ctx, FACE.x + 8, FACE.y + 10, FACE.w - 16, FACE.h - 20, 2);
    ctx.strokeStyle = C.blue;
    ctx.lineWidth = 2.4;
    ctx.stroke();
  } else {
    const k = id - 34;
    const color = k < 4 ? C.green : C.red;
    text(ctx, FLOWERS[k], cx, FACE.y + FACE.h * 0.55, 30, color, font, 700);
    text(ctx, String((k % 4) + 1), FACE.x + 7, FACE.y + 8, 10, C.blue, font, 700);
  }
}

const cache = new Map<string, HTMLCanvasElement>();

/** Cached, high-DPI canvas for a tile. */
export function tileCanvas(id: number | null, font: string, scale = 2,
  back: TileBack = currentBack): HTMLCanvasElement {
  const key = `${id}:${scale}:${font}:${back}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const c = document.createElement("canvas");
  c.width = TILE_W * scale;
  c.height = TILE_H * scale;
  const ctx = c.getContext("2d")!;
  ctx.scale(scale, scale);
  const saved = currentBack;
  currentBack = back;
  paintTile(ctx, id, font);
  currentBack = saved;
  cache.set(key, c);
  return c;
}

const urlCache = new Map<string, string>();

export function tileDataUrl(id: number | null, font: string, back: TileBack = currentBack): string {
  const key = `${id}:${font}:${back}`;
  let url = urlCache.get(key);
  if (!url) {
    url = tileCanvas(id, font, 2, back).toDataURL("image/png");
    urlCache.set(key, url);
  }
  return url;
}

/** Resolve the loaded calligraphic font family (falls back to system Kai faces). */
export function tileFontFamily(): string {
  if (typeof window === "undefined") return "serif";
  const v = getComputedStyle(document.documentElement).getPropertyValue("--font-wenkai").trim();
  return `${v ? v + ", " : ""}"Kaiti TC", "BiauKai", serif`;
}

const TILE_CHARS = "一二三四五六七八九萬條筒東南西北中發白春夏秋冬梅蘭菊竹1234麥";
let fontPromise: Promise<string> | null = null;

/** Load the calligraphic glyphs used on tiles before painting (CJK subsets load lazily). */
export function ensureTileFont(): Promise<string> {
  if (!fontPromise) {
    const family = tileFontFamily();
    const first = family.split(",")[0].trim();
    fontPromise = Promise.all([
      document.fonts.load(`700 30px ${first}`, TILE_CHARS),
      document.fonts.load(`600 30px ${first}`, TILE_CHARS),
      document.fonts.load(`400 30px ${first}`, TILE_CHARS),
    ]).then(() => family, () => family);
  }
  return fontPromise;
}
