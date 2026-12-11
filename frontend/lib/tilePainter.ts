/**
 * Photo tile faces shared by PixiJS textures and DOM <img> previews. The Canvas
 * artwork below remains as an offline fallback and draws the selectable backs.
 *
 * Modified in this fork: the face art comes directly from Wikimedia Commons,
 * "Mahjong eg Macau" by Cangjie6, CC BY-SA 4.0. Attribution is in NOTICE.
 */
import { DRAGONS, FLOWERS, NUMERALS, WINDS } from "./tiles";

export const TILE_W = 60;
export const TILE_H = 80;
const DEPTH = 4;
const PHOTO_SRC = "/tiles/mahjong-eg-macau.jpg";
let photo: HTMLImageElement | null = null;
let photoPromise: Promise<void> | null = null;

function loadPhoto(): Promise<void> {
  photoPromise ??= new Promise((resolve) => {
    const image = new Image();
    image.onload = () => {
      photo = image;
      resolve();
    };
    // Keep the procedural faces available if the image cannot be loaded offline.
    image.onerror = () => resolve();
    image.src = PHOTO_SRC;
  });
  return photoPromise;
}

/** The photo is a nine-column, five-row contact sheet. */
function photoCell(id: number): [number, number] {
  if (id < 9) return [id, 2];       // 1–9 萬
  if (id < 18) return [id - 9, 1];  // 1–9 條
  if (id < 27) return [id - 18, 0]; // 1–9 筒
  if (id < 34) return [id - 27, 3]; // winds, 中 發 白
  return [id - 34, 4];              // flowers
}

function paintPhoto(ctx: CanvasRenderingContext2D, id: number): boolean {
  if (!photo) return false;
  const [col, row] = photoCell(id);
  const cellW = photo.naturalWidth / 9;
  const cellH = photo.naturalHeight / 5;
  const inset = 3;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(photo, col * cellW + inset, row * cellH + inset,
    cellW - 2 * inset, cellH - 2 * inset, 0, 0, TILE_W, TILE_H);
  return true;
}

/** Tile-back colours (cosmetic, SPEC design 8.6): [light, dark, edge]. */
export const TILE_BACKS = {
  jade: ["#e8782d", "#a64018", "#6f2b10"],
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

// White tile bodies and the bright three-colour carved marks of the reference set.
const C = {
  face: "#fffefd",
  faceLow: "#f1f0ed",
  faceEdge: "#c7c9c7",
  red: "#921c29",
  green: "#08743d",
  blue: "#093fcb",
  yellow: "#f5d532",
};

type Pt = [number, number];

// Dots (筒): the classic ring-and-dot layout on a 0-1 grid inside the face.
const DOT_LAYOUT: Record<number, Pt[]> = {
  1: [[0.5, 0.5]],
  2: [[0.5, 0.28], [0.5, 0.72]],
  3: [[0.25, 0.24], [0.5, 0.5], [0.75, 0.76]],
  4: [[0.29, 0.28], [0.71, 0.28], [0.29, 0.72], [0.71, 0.72]],
  5: [[0.28, 0.23], [0.72, 0.23], [0.5, 0.5], [0.28, 0.77], [0.72, 0.77]],
  6: [[0.32, 0.2], [0.68, 0.2], [0.32, 0.48], [0.68, 0.48], [0.32, 0.76], [0.68, 0.76]],
  7: [[0.25, 0.16], [0.5, 0.27], [0.75, 0.38], [0.31, 0.62], [0.69, 0.62],
      [0.31, 0.84], [0.69, 0.84]],
  8: [[0.31, 0.16], [0.69, 0.16], [0.31, 0.38], [0.69, 0.38], [0.31, 0.62], [0.69, 0.62],
      [0.31, 0.84], [0.69, 0.84]],
  9: [[0.22, 0.18], [0.5, 0.18], [0.78, 0.18], [0.22, 0.5], [0.5, 0.5], [0.78, 0.5],
      [0.22, 0.82], [0.5, 0.82], [0.78, 0.82]],
};

// Sticks (條): bamboo stalks, laid out as on the classic set.
const STICK_LAYOUT: Record<number, Pt[]> = {
  2: [[0.5, 0.28], [0.5, 0.72]],
  3: [[0.5, 0.26], [0.32, 0.71], [0.68, 0.71]],
  4: [[0.32, 0.27], [0.68, 0.27], [0.32, 0.72], [0.68, 0.72]],
  5: [[0.28, 0.26], [0.72, 0.26], [0.5, 0.5], [0.28, 0.74], [0.72, 0.74]],
  6: [[0.25, 0.28], [0.5, 0.28], [0.75, 0.28], [0.25, 0.72], [0.5, 0.72], [0.75, 0.72]],
  7: [[0.5, 0.15], [0.25, 0.48], [0.5, 0.48], [0.75, 0.48], [0.25, 0.79], [0.5, 0.79],
      [0.75, 0.79]],
  9: [[0.23, 0.18], [0.5, 0.18], [0.77, 0.18], [0.23, 0.5], [0.5, 0.5], [0.77, 0.5],
      [0.23, 0.82], [0.5, 0.82], [0.77, 0.82]],
};

const FACE = { x: 4, y: 4, w: TILE_W - 8, h: TILE_H - DEPTH - 8 };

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

function body(ctx: CanvasRenderingContext2D, faceUp: boolean) {
  const [light, dark, edge] = TILE_BACKS[currentBack];
  const w = TILE_W - 2;
  const faceH = TILE_H - DEPTH - 1;
  ctx.save();
  ctx.shadowColor = "rgba(12, 15, 22, 0.27)";
  ctx.shadowBlur = 2;
  ctx.shadowOffsetY = 1;
  roundRect(ctx, 1, 1, w, TILE_H - 2, 4);
  ctx.fillStyle = dark;
  ctx.fill();
  ctx.restore();
  const backGrad = ctx.createLinearGradient(0, 0, 0, TILE_H);
  backGrad.addColorStop(0, light);
  backGrad.addColorStop(1, dark);
  roundRect(ctx, 1, 1, w, TILE_H - 2, 4);
  ctx.fillStyle = backGrad;
  ctx.fill();
  ctx.strokeStyle = edge;
  ctx.lineWidth = 0.9;
  ctx.stroke();
  if (!faceUp) {
    ctx.beginPath();
    ctx.arc(TILE_W / 2, 34, 17, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(214,255,229,0.21)";
    ctx.lineWidth = 1.3;
    ctx.stroke();
    ctx.beginPath();
    for (let i = 0; i < 6; i++) {
      const a = i * Math.PI / 3;
      const x = TILE_W / 2 + Math.cos(a) * 8;
      const y = 34 + Math.sin(a) * 8;
      ctx.moveTo(x + 2, y);
      ctx.arc(x, y, 2, 0, Math.PI * 2);
    }
    ctx.strokeStyle = "rgba(214,255,229,0.3)";
    ctx.lineWidth = 1;
    ctx.stroke();
    const lip = ctx.createLinearGradient(0, TILE_H - 9, 0, TILE_H - 1);
    lip.addColorStop(0, "#f8f8ed");
    lip.addColorStop(0.55, "#e8ebe2");
    lip.addColorStop(1, "#bdc7bd");
    roundRect(ctx, 2, TILE_H - 9, TILE_W - 4, 7, 2);
    ctx.fillStyle = lip;
    ctx.fill();
    ctx.strokeStyle = "#9cac9f";
    ctx.lineWidth = 0.6;
    ctx.stroke();
    return;
  }
  roundRect(ctx, 1, 1, w, faceH, 4);
  const g = ctx.createLinearGradient(0, 1, 0, TILE_H);
  g.addColorStop(0, C.face);
  g.addColorStop(1, C.faceLow);
  ctx.fillStyle = g;
  ctx.fill();
  ctx.strokeStyle = C.faceEdge;
  ctx.lineWidth = 0.8;
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(7, 2.3);
  ctx.lineTo(TILE_W - 7, 2.3);
  ctx.strokeStyle = "rgba(255,255,255,0.9)";
  ctx.lineWidth = 1;
  ctx.stroke();
}

function pos([u, v]: Pt): Pt {
  return [FACE.x + u * FACE.w, FACE.y + v * FACE.h];
}

/** Concentric, inked circles as on the reference set. */
function pip(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string) {
  ctx.strokeStyle = color;
  for (const [radius, width] of [[r, 2.2], [r * 0.58, 1.5], [r * 0.19, 1.1]]) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.lineWidth = width;
    ctx.stroke();
  }
}

function dotColor(n: number, i: number): string {
  switch (n) {
    case 2:
      return i === 0 ? C.green : C.blue;
    case 3:
      return [C.green, C.red, C.blue][i];
    case 4:
      return [C.blue, C.green, C.green, C.blue][i];
    case 5:
      return [C.blue, C.green, C.red, C.green, C.blue][i];
    case 6:
      return i < 2 ? C.green : C.red;
    case 7:
      return i < 3 ? C.green : C.red;
    case 8:
      return C.blue;
    default:
      return i < 3 ? C.green : i < 6 ? C.red : C.blue;
  }
}

function dots(ctx: CanvasRenderingContext2D, n: number) {
  if (n === 1) {
    const [x, y] = pos([0.5, 0.5]);
    for (let i = 0; i < 12; i++) {
      const a = (i * Math.PI) / 6;
      ctx.beginPath();
      ctx.ellipse(x + Math.cos(a) * 15, y + Math.sin(a) * 15, 4, 7, a + Math.PI / 2,
        0, Math.PI * 2);
      ctx.strokeStyle = C.green;
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    pip(ctx, x, y, 12, C.blue);
    ctx.beginPath();
    ctx.arc(x, y, 7.5, 0, Math.PI * 2);
    ctx.strokeStyle = C.red;
    ctx.lineWidth = 2;
    ctx.stroke();
    return;
  }
  const r = n <= 3 ? 8.8 : n <= 5 ? 8 : n <= 8 ? 6.4 : 5.4;
  DOT_LAYOUT[n].forEach((p, i) => {
    const [x, y] = pos(p);
    pip(ctx, x, y, r, dotColor(n, i));
  });
}

/** Three joined, rounded bamboo sections with an un-inked carved centre. */
function bamboo(ctx: CanvasRenderingContext2D, x: number, y: number, h: number, color: string) {
  const w = h > 18 ? 7.2 : 5.4;
  roundRect(ctx, x - w / 2, y - h / 2, w, h, w / 2);
  ctx.fillStyle = color;
  ctx.fill();
  for (const dy of [-h * 0.31, 0, h * 0.31]) {
    ctx.beginPath();
    ctx.ellipse(x, y + dy, w * 0.54, h * 0.2, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.beginPath();
  ctx.moveTo(x, y - h / 2 + 3);
  ctx.lineTo(x, y + h / 2 - 3);
  ctx.strokeStyle = "rgba(255,255,255,0.78)";
  ctx.lineWidth = 1.1;
  ctx.stroke();
}

function sticks(ctx: CanvasRenderingContext2D, n: number) {
  if (n === 1) {
    bird(ctx);
    return;
  }
  if (n === 8) {
    // Eight bamboo is a W over an M: four strokes in each row.
    for (const points of [
      [[0.12, 0.17], [0.3, 0.37], [0.5, 0.18], [0.7, 0.37], [0.88, 0.17]],
      [[0.12, 0.83], [0.12, 0.61], [0.5, 0.82], [0.88, 0.61], [0.88, 0.83]],
    ]) {
      ctx.beginPath();
      points.forEach(([u, v], i) => {
        const [x, y] = pos([u, v]);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = C.green;
      ctx.lineWidth = 5;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.stroke();
    }
    return;
  }
  const h = n <= 4 ? 25 : n <= 6 ? 20 : 16;
  STICK_LAYOUT[n].forEach((p, i) => {
    const [x, y] = pos(p);
    const color = n === 5 && i === 2 ? C.red
      : n === 7 && i === 0 ? C.red
      : n === 7 && (i === 2 || i === 5) ? C.blue
      : n === 9 && i % 3 === 1 ? C.red : C.green;
    bamboo(ctx, x, y, h, color);
  });
}

/** A compact multicolour bird for one bamboo. */
function bird(ctx: CanvasRenderingContext2D) {
  ctx.save();
  ctx.lineCap = "round";
  // Perch and leaves sit below the bird so the silhouette remains legible.
  ctx.strokeStyle = C.green;
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(9, 63);
  ctx.quadraticCurveTo(22, 55, 40, 62);
  ctx.stroke();
  for (const [x, y, angle] of [[13, 58, -0.6], [37, 58, 0.7]]) {
    ctx.beginPath();
    ctx.ellipse(x, y, 5, 2.5, angle, 0, Math.PI * 2);
    ctx.fillStyle = C.green;
    ctx.fill();
  }
  // Long red and blue tail feathers sweep down to the right.
  for (const [endX, endY, color] of [[43, 70, C.red], [49, 68, C.blue], [46, 74, C.red]] as const) {
    ctx.beginPath();
    ctx.moveTo(32, 47);
    ctx.quadraticCurveTo(41, 53, endX, endY);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.4;
    ctx.stroke();
  }
  // Blue body, a yellow chest, and a pointed blue wing.
  ctx.beginPath();
  ctx.ellipse(27, 43, 11, 15, -0.3, 0, Math.PI * 2);
  ctx.fillStyle = C.blue;
  ctx.fill();
  ctx.beginPath();
  ctx.ellipse(22, 46, 5, 8, -0.3, 0, Math.PI * 2);
  ctx.fillStyle = C.yellow;
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(28, 35);
  ctx.quadraticCurveTo(42, 39, 44, 48);
  ctx.quadraticCurveTo(32, 48, 28, 35);
  ctx.fillStyle = C.blue;
  ctx.fill();
  // White cheek, blue eye, red crest and beak.
  ctx.beginPath();
  ctx.arc(20, 29, 7, 0, Math.PI * 2);
  ctx.fillStyle = C.blue;
  ctx.fill();
  ctx.beginPath();
  ctx.arc(18, 30, 3.8, 0, Math.PI * 2);
  ctx.fillStyle = C.face;
  ctx.fill();
  ctx.beginPath();
  ctx.arc(18, 30, 1.7, 0, Math.PI * 2);
  ctx.fillStyle = C.blue;
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(14, 31);
  ctx.lineTo(8, 33);
  ctx.lineTo(14, 35);
  ctx.closePath();
  ctx.fillStyle = C.red;
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(18, 22);
  ctx.lineTo(16, 15);
  ctx.moveTo(22, 22);
  ctx.lineTo(24, 16);
  ctx.strokeStyle = C.red;
  ctx.lineWidth = 2;
  ctx.stroke();
  ctx.restore();
}

function flower(ctx: CanvasRenderingContext2D, k: number, font: string) {
  const cx = TILE_W / 2;
  const cy = 51;
  const name = FLOWERS[k];
  const season = k < 4;
  text(ctx, name, cx, 19, 20, season ? C.red : C.blue, font, 700);
  text(ctx, String((k % 4) + 1), 49, 16, 12, season ? C.red : C.blue, font, 700);
  ctx.strokeStyle = C.green;
  ctx.lineWidth = 1.8;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(cx, 69);
  ctx.quadraticCurveTo(cx + 4, 57, cx, 44);
  ctx.stroke();
  for (const side of [-1, 1]) {
    ctx.beginPath();
    ctx.ellipse(cx + side * 8, 61, 7, 3.2, side * 0.65, 0, Math.PI * 2);
    ctx.fillStyle = C.green;
    ctx.fill();
  }
  const petals = k === 7 ? 4 : 5;
  for (let i = 0; i < petals; i++) {
    const a = (i * Math.PI * 2) / petals - Math.PI / 2;
    ctx.beginPath();
    ctx.ellipse(cx + Math.cos(a) * 6, cy + Math.sin(a) * 6, 4, 6, a,
      0, Math.PI * 2);
    ctx.fillStyle = season ? C.red : k === 7 ? C.green : C.blue;
    ctx.fill();
  }
  ctx.beginPath();
  ctx.arc(cx, cy, 3.5, 0, Math.PI * 2);
  ctx.fillStyle = C.yellow;
  ctx.fill();
}

function text(ctx: CanvasRenderingContext2D, s: string, x: number, y: number, size: number,
  color: string, font: string, weight = 600, carved = false) {
  ctx.save();
  ctx.font = `${weight} ${size}px ${font}`;
  ctx.fillStyle = color;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  if (carved) {
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.4;
    ctx.lineJoin = "round";
    ctx.strokeText(s, x, y);
  }
  ctx.fillText(s, x, y);
  ctx.restore();
}

/** Paint tile `id` (or a face-down tile when id is null) at the canvas origin. */
export function paintTile(ctx: CanvasRenderingContext2D, id: number | null, font: string) {
  if (id !== null && paintPhoto(ctx, id)) return;
  body(ctx, id !== null);
  if (id === null) return;
  const cx = FACE.x + FACE.w / 2;
  if (id < 9) {
    text(ctx, NUMERALS[id], cx, FACE.y + FACE.h * 0.3, 34, C.blue, font, 700, true);
    text(ctx, "萬", cx, FACE.y + FACE.h * 0.73, 36, C.red, font, 700, true);
  } else if (id < 18) {
    sticks(ctx, id - 8);
  } else if (id < 27) {
    dots(ctx, id - 17);
  } else if (id < 31) {
    text(ctx, WINDS[id - 27], cx, FACE.y + FACE.h / 2, 41, C.blue, font, 700, true);
  } else if (id === 31) {
    text(ctx, DRAGONS[0], cx, FACE.y + FACE.h / 2, 41, C.red, font, 700, true);
  } else if (id === 32) {
    text(ctx, DRAGONS[1], cx, FACE.y + FACE.h / 2, 41, C.green, font, 700, true);
  } else if (id === 33) {
    roundRect(ctx, FACE.x + 11, FACE.y + 9, FACE.w - 22, FACE.h - 18, 2);
    ctx.strokeStyle = C.blue;
    ctx.lineWidth = 2.8;
    ctx.stroke();
  } else {
    flower(ctx, id - 34, font);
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

/** Load the source photo and the font used by the offline fallback. */
export function ensureTileFont(): Promise<string> {
  if (!fontPromise) {
    const family = tileFontFamily();
    const first = family.split(",")[0].trim();
    fontPromise = Promise.all([
      loadPhoto(),
      document.fonts.load(`700 30px ${first}`, TILE_CHARS),
      document.fonts.load(`600 30px ${first}`, TILE_CHARS),
      document.fonts.load(`400 30px ${first}`, TILE_CHARS),
    ]).then(() => family, () => family);
  }
  return fontPromise;
}
