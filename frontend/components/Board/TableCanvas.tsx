"use client";

import { gameFor } from "@/lib/rulesets";
import { chiOrder } from "@/lib/chi";

import { Application, Container, Graphics, Sprite, Texture } from "pixi.js";
import { useEffect, useRef } from "react";
import type { GameView, MeldView, PlayerView } from "@/lib/protocol";
import { sfx } from "@/lib/sfx";
import { footerLayout, riverGrid, type TableLayout, relSeat, tableLayout } from "@/lib/tableLayout";
import { TILE_H, TILE_W, ensureTileFont, tileBack, tileCanvas } from "@/lib/tilePainter";
import { useLocale } from "@/lib/i18n";
import { useAccount } from "@/store/accountStore";
import { useGame } from "@/store/gameStore";

const COLORS = {
  cyan: 0x38d0ff,
  gold: 0xffcc3d,
  shadow: 0x050619,
};

import { raisedTile, sideTile } from "@/lib/raisedTile";
import { useTableStyle } from "@/lib/tableStyle";

function buildTextures(font: string) {
  const { depth, back: selectedBack } = useTableStyle.getState();
  const back = selectedBack ?? (depth ? "rouge" : tileBack());
  const cache = new Map<number, Texture>();
  return {
    depth, back, rel: 0,
    get(id: number | null, standing: boolean) {
      const key = (id ?? 42) + (depth ? (this.rel + (standing ? 4 : 0)) * 43 : 0);
      let texture = cache.get(key);
      if (!texture) {
        const face = tileCanvas(id, font, 3, depth ? "jade" : back);
        texture = Texture.from(depth ? raisedTile(id === null ? null : face, back, this.rel, standing) : face);
        cache.set(key, texture);
      }
      return texture;
    },
    edge(run: number) {
      const key = -run;
      if (!cache.has(key)) cache.set(key, Texture.from(sideTile(back, run)));
      return cache.get(key)!;
    },
    dispose() {
      if (depth) cache.forEach(t => t.destroy(true));
      cache.clear();
    },
  };
}
type Textures = ReturnType<typeof buildTextures>;

/** Reuses tile sprites across redraws instead of re-creating ~150 per state update
 * (SPEC P11-7). Sprites are reset to defaults when taken from the pool. */
export class SpritePool {
  private free: Sprite[] = [];
  private used: Sprite[] = [];
  created = 0;

  get(texture: Texture): Sprite {
    let s = this.free.pop();
    if (!s) {
      s = new Sprite();
      this.created += 1;
    }
    s.texture = texture;
    s.alpha = 1;
    s.rotation = 0;
    s.visible = true;
    s.tint = 0xffffff;
    s.eventMode = "passive";
    s.cursor = "default";
    s.removeAllListeners();
    this.used.push(s);
    return s;
  }

  /** Detach every sprite handed out since the last call and make it available again. */
  releaseAll() {
    for (const s of this.used) {
      s.removeFromParent();
      s.removeAllListeners();
    }
    this.free.push(...this.used);
    this.used = [];
  }

  destroy() {
    this.releaseAll();
    for (const s of this.free) s.destroy();
    this.free = [];
  }

  get size() {
    return this.free.length + this.used.length;
  }
}

const pools = new WeakMap<Application, SpritePool>();
let pool = new SpritePool(); // the pool of the app being rendered (render() is synchronous)

function poolFor(app: Application): SpritePool {
  let p = pools.get(app);
  if (!p) {
    p = new SpritePool();
    pools.set(app, p);
  }
  return p;
}

function tileSprite(tex: Textures, id: number | null, w: number, standing = false): Sprite {
  const s = pool.get(tex.get(id, standing));
  s.width = w;
  s.height = (w * TILE_H) / TILE_W;
  return s;
}

/** Per-app memory of the last frame, to animate what changed (new discard, new draw). */
interface Memory {
  gameId: string | null;
  rivers: number[];
  previous: GameView;
  handLen: number;
  generation: number;
}
const memories = new WeakMap<Application, Memory>();

/** Tween a sprite from an offset to its resting place; stops if the scene is redrawn. */
function tweenIn(app: Application, mem: Memory, s: Sprite, from: { dx: number; dy: number; scale?: number },
  ms: number) {
  if (reducedMotion()) return;
  const gen = mem.generation;
  const toX = s.x;
  const toY = s.y;
  const w = s.width;
  const h = s.height;
  const k0 = from.scale ?? 1;
  let t = 0;
  const step = (ticker: { deltaMS: number }) => {
    if (mem.generation !== gen || s.destroyed) {
      app.ticker.remove(step);
      return;
    }
    t = Math.min(1, t + ticker.deltaMS / ms);
    const e = 1 - (1 - t) ** 3;
    const lift = Math.sin(Math.PI * t);
    const k = k0 + (1 - k0) * e + lift * .09;
    s.width = w * k;
    s.height = h * k;
    s.x = toX + from.dx * (1 - e) - (w * k - w) / 2;
    s.y = toY + from.dy * (1 - e) - (h * k - h) / 2 - Math.min(18, h * .3) * lift;
    s.alpha = Math.min(1, 0.3 + e);
    if (t >= 1) app.ticker.remove(step);
  };
  step({ deltaMS: 0 });
  app.ticker.add(step);
}

const reducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Breathe a frame's opacity until the scene is redrawn (the latest discard). */
function pulse(app: Application, mem: Memory, gfx: Graphics) {
  if (reducedMotion()) return;
  const gen = mem.generation;
  let t = 0;
  const step = (ticker: { deltaMS: number }) => {
    if (mem.generation !== gen || gfx.destroyed) {
      app.ticker.remove(step);
      return;
    }
    t += ticker.deltaMS / 1000;
    gfx.alpha = 0.55 + 0.45 * Math.cos(t * Math.PI * 1.25);
  };
  app.ticker.add(step);
}

function outline(c: Container, s: Sprite, color: number, width = 2.5) {
  c.addChild(new Graphics().roundRect(s.x - 1.5, s.y - 1.5, s.width + 3, s.height + 3, 6)
    .stroke({ width, color, alpha: 0.95 }));
}

/** Draws melds left→right starting at x; returns the x after the last meld.
 * Concealed kongs show their two outer tiles face down (all four for opponents). */
// Compare with the previous frame, so a resize never replays a claim.
function enterTiles(app: Application, mem: Memory, p: PlayerView) {
  const before = mem.previous.players[p.seat];
  return (sprite: Sprite, index: number, group?: number) => {
    const oldCount = group === undefined ? before.flowers.length : before.melds[group]?.tiles.length ?? 0;
    if (index >= oldCount) tweenIn(app, mem, sprite, {dx: 0, dy: -5, scale: .72}, 190);
  };
}

function drawMelds(c: Container, tex: Textures, melds: MeldView[], x: number, y: number, w: number,
  highlight: number | null, centerClaim: boolean, enter: ReturnType<typeof enterTiles>): number {
  for (const [group, m] of melds.entries()) {
    const tiles = m.type === "CHI" ? chiOrder(m.tiles, m.called, centerClaim) : m.tiles;
    tiles.forEach((t, i) => {
      const faceDown = t === null || (m.type === "AN_KONG" && (i === 0 || i === 3));
      const s = tileSprite(tex, faceDown ? null : t, w);
      s.x = x;
      s.y = y;
      c.addChild(s);
      enter(s, i, group);
      if (!faceDown && t === highlight) outline(c, s, COLORS.cyan);
      x += w;
    });
    x += w * 0.35;
  }
  return x;
}

interface Scene {
  view: GameView;
  selected: number | null;
  discardable: Set<number>;
  onTile: (tile: number) => void;
  dealVisible: number | null;
}

function render(app: Application, tex: Textures, sc: Scene) {
  const stage = app.stage;
  pool = poolFor(app);
  pool.releaseAll(); // pooled tile sprites survive; containers and graphics are rebuilt
  stage.removeChildren().forEach((ch) => ch.destroy({ children: true }));
  let mem = memories.get(app);
  if (!mem || mem.gameId !== sc.view.game_id) {
    mem = { gameId: sc.view.game_id, rivers: sc.view.players.map((p) => p.discards.length),
      previous: sc.view, handLen: 0, generation: 0 };
    memories.set(app, mem);
  }
  mem.generation += 1;
  const g = tableLayout(app.screen.width, app.screen.height, sc.view.hand_size ?? 16, tex.depth);
  const me = sc.view.you ?? 0;
  const last = sc.view.last_discard;

  for (const p of sc.view.players) {
    const rel = relSeat(p.seat, me);
    const enter = enterTiles(app, mem, p);
    tex.rel = rel;
    const area = new Container();
    area.x = g.cx;
    area.y = g.cy;
    area.rotation = (-rel * Math.PI) / 2;
    stage.addChild(area);
    drawRiver(app, mem, area, tex, p, g, rel % 2 === 1, !!last && last[0] === p.seat, sc.selected);
    if (rel % 2 && !g.portrait && p.flowers.length) {
      const center = (rel === 3 ? 0 : g.W) + (rel === 3 ? 1 : -1) * (g.compact ? 62 : 76);
      const size = Math.min(g.compact ? 20 : 26, g.L / p.flowers.length - 1);
      p.flowers.forEach((id, i) => {
        const flower = tileSprite(tex, id, size);
        flower.rotation = rel === 3 ? Math.PI / 2 : -Math.PI / 2;
        const dir = rel === 3 ? 1 : -1;
        flower.x = center + dir * flower.height / 2;
        flower.y = g.cy + dir * (i - p.flowers.length / 2) * (size + 1);
        stage.addChild(flower);
        enter(flower, i);
      });
    }
    if (!rel) continue;
    const rack = area.addChild(new Container());
    if (g.taper && rel === 2) rack.scale.x = .93;
    if (g.taper && rel !== 2) {
      const angle = Math.atan(g.taper / g.L);
      rack.skew.y = rel === 1 ? -angle : angle;
      rack.scale.x = 1 / Math.cos(angle);
      rack.y = -g.taper / 2;
    }
    drawOpponent(rack, tex, p, g, rel, enter, sc.selected, sc.dealVisible, gameFor(sc.view).center_claim);
  }
  mem.rivers = sc.view.players.map((p) => p.discards.length);
  tex.rel = 0;
  drawMyHand(app, mem, stage, tex, sc.view.players[me], sc, g);
  mem.previous = sc.view;
}

function drawRiver(app: Application, mem: Memory, area: Container, tex: Textures, p: PlayerView,
  g: TableLayout, side: boolean, lastIsMine: boolean, highlight: number | null) {
  const { w, h, columns: perRow, start: startY } = riverGrid(g, side, p.discards.length);
  const startX = -perRow * w / 2;
  const isNew = p.discards.length === (mem.rivers[p.seat] ?? 0) + 1;
  p.discards.forEach((t, i) => {
    const s = tileSprite(tex, t, w);
    s.x = startX + (i % perRow) * w;
    // Side-player rivers are rotated, so this row step becomes their
    // horizontal spacing. Leave a clear gap instead of overlapping tiles.
    s.y = startY + Math.floor(i / perRow) * (h + 1);
    if (p.tsumogiri?.[i]) s.tint = 0xb4b8cf; // tsumogiri: drawn and discarded straight away
    area.addChild(s);
    const newest = i === p.discards.length - 1;
    if (newest && lastIsMine) {
      const glow = new Graphics().roundRect(s.x - 2, s.y - 2, w + 4, h + 4, 6)
        .stroke({width: 6, color: COLORS.gold, alpha: .24});
      area.addChild(glow);
      const frame = new Graphics().roundRect(s.x - 2, s.y - 2, w + 4, h + 4, 6)
        .stroke({ width: 3, color: COLORS.gold, alpha: 0.95 });
      area.addChild(frame);
      pulse(app, mem, frame);
    } else if (t === highlight) {
      outline(area, s, COLORS.cyan);
    }
    // fly in from the player's hand
    if (newest && isNew) tweenIn(app, mem, s, { dx: -s.x, dy: (side ? g.playW : g.L) * .46 - s.y, scale: 1.22 }, 310);
  });
}

function drawOpponent(area: Container, tex: Textures, p: PlayerView, g: TableLayout, rel: number,
  enter: ReturnType<typeof enterTiles>, highlight: number | null, dealVisible: number | null, centerClaim: boolean) {
  const side = rel !== 2;
  const flowers = side && !g.portrait ? [] : p.flowers;
  const span = side ? g.L : g.topSpan;
  const meldCount = p.melds.reduce((n, m) => n + m.tiles.length, 0);
  const total = p.hand_count + meldCount + p.melds.length * .35 + (p.melds.length ? .5 : 0)
    + (flowers.length ? flowers.length + .65 : 0);
  const w = Math.min(side ? g.sideW : g.topW, span / Math.max(1, total));
  const y = (side ? g.playW / 2 : g.cy - g.topY) - w * TILE_H / TILE_W;
  let x = -total * w / 2;
  x = drawMelds(area, tex, p.melds, x, y, w, highlight, centerClaim, enter) + (p.melds.length ? w * 0.5 : 0);
  const handTiles = (p.hand ?? Array(p.hand_count).fill(null))
    .slice(0, dealVisible === null ? undefined : dealVisible);
  if (side && tex.depth && !p.hand && handTiles.length) {
    // Use the original hand slot, leaving exposed melds and flowers on the felt.
    // Undo the rack skew so vertical sides stay upright. Draw far to near.
    const row = area.parent!.addChild(new Container());
    row.rotation = rel === 3 ? -Math.PI/2 : Math.PI/2;
    row.scale.x = rel === 3 ? 1 : -1;
    const count = p.hand_count;
    const pitch = count*w / (count + 94/50);
    const top = rel === 3 ? x : -x - count*w;
    // Both the row pitch and each prism use the tabletop's exact edge slope.
    const run = 50 * g.edgeSlope;
    const texture = tex.edge(run);
    const nearY = g.cy + top + count*w;
    const frameX = g.frameRail + g.frameInset - (nearY-g.frameRail-2)*g.edgeSlope;
    const nearX = Math.max((g.W-g.playW)/2, frameX+10);
    for (let i = 0; i < handTiles.length; i++) {
      const index = rel === 3 ? i : count - handTiles.length + i;
      const tile = pool.get(texture);
      tile.width = pitch * (34+run)/50;
      tile.height = pitch * (50+94)/50;
      tile.x = nearX - g.cx + (count-index-1)*pitch*run/50;
      tile.y = top + index*pitch;
      row.addChild(tile);
    }
    x += count*w;
  } else {
    for (const t of handTiles) {
      const s = tileSprite(tex, t, w, true);
      s.x = x;
      s.y = y;
      area.addChild(s);
      x += w;
    }
  }
  for (const [index, flower] of flowers.entries()) {
    const sprite = tileSprite(tex, flower, w);
    sprite.x = x + .65 * w;
    sprite.y = y;
    area.addChild(sprite);
    enter(sprite, index);
    x += w;
  }
}

function drawMyHand(app: Application, mem: Memory, stage: Container, tex: Textures, p: PlayerView,
  sc: Scene, g: TableLayout) {
  const enter = enterTiles(app, mem, p);
  const hidden = p.hand === null;
  const hand = (p.hand ?? Array<number>(p.hand_count).fill(-1)).slice(0, sc.dealVisible === null ? undefined : sc.dealVisible);
  const meldCount = p.melds.reduce((n, m) => n + m.tiles.length, 0);
  const lastDraw = sc.view.last_draw;
  let tiles = hand;
  let drawn: number | null = null;
  if (lastDraw !== null && sc.view.turn === p.seat && sc.view.phase === "DISCARD") {
    const idx = hand.lastIndexOf(lastDraw);
    if (idx >= 0) {
      tiles = [...hand.slice(0, idx), ...hand.slice(idx + 1)];
      drawn = lastDraw;
    }
  }
  const justDrew = drawn !== null && hand.length === mem.handLen + 1;
  mem.handLen = hand.length;
  const meldWidth = meldCount * .72 + p.melds.length * .35 * .72 + (meldCount ? .5 : 0);
  const tail = meldWidth + (drawn === null ? 0 : 1.4);
  const split = Math.min(tiles.length, Math.ceil((tiles.length + tail) / 2));
  const rows = g.handRows === 2 ? [tiles.slice(0, split), tiles.slice(split)] : [tiles];
  const widest = Math.max(...rows.map((r, k) => r.length + (k === rows.length - 1 ? tail : 0)));
  const w = Math.min(g.handW, (g.W - 24) / widest);
  const h = (w * TILE_H) / TILE_W;
  let x = 0;
  let y = 0;
  const selectedIdx = sc.selected === null ? -1 : tiles.indexOf(sc.selected);

  const place = (t: number, i: number | "drawn") => {
    const s = tileSprite(tex, hidden ? null : t, w, true);
    const isSel = i === "drawn" ? sc.selected === t && selectedIdx === -1 : i === selectedIdx;
    s.x = x;
    const lowerRow = rows.length === 2 && (i === "drawn" || i >= split);
    s.y = isSel ? y - (lowerRow ? 2 : h * 0.28) : y;
    const playable = sc.discardable.has(t);
    if (sc.discardable.size > 0 && !playable) s.tint = 0x9aa0bf;
    stage.addChild(s);
    if (isSel) {
      stage.addChild(new Graphics().roundRect(s.x - 2, s.y - 2, w + 4, h + 4, 8)
        .stroke({ width: 3, color: COLORS.cyan }));
    }
    if (playable) {
      s.eventMode = "static";
      s.cursor = "pointer";
      const restY = s.y;
      s.on("pointerover", () => {
        if (!isSel) s.y = restY - (lowerRow ? 2 : 6);
      });
      s.on("pointerout", () => {
        s.y = restY;
      });
      s.on("pointertap", () => {
        if (!isSel) sfx.select();
        sc.onTile(t);
      });
    }
    if (i === "drawn" && justDrew) tweenIn(app, mem, s, { dx: w * 1.2, dy: lowerRow ? 0 : -h * 0.3, scale: .84 }, 245);
    x += w;
  };
  let offset = 0;
  rows.forEach((row, k) => {
    const last = k === rows.length - 1;
    const rowW = (row.length + (last ? tail : 0)) * w;
    x = (g.W - rowW) / 2;
    y = g.H - h - g.handBottom - (rows.length - 1 - k) * (h + 6);
    // soft shadow under the row
    if (!tex.depth) stage.addChild(new Graphics().roundRect(x - 10, y + h - 6, rowW + 20, 16, 8)
      .fill({ color: COLORS.shadow, alpha: 0.35 }));
    if (last && p.melds.length) {
      x = drawMelds(stage, tex, p.melds, x, y + h * 0.28, w * 0.72, sc.selected, gameFor(sc.view).center_claim, enter) + w * 0.5;
    }
    row.forEach((t, j) => place(t, offset + j));
    offset += row.length;
    if (!last) return;
    if (drawn !== null) {
      x += w * 0.4;
      place(drawn, "drawn");
    }
  });
  if (p.flowers.length) {
    const { start, step } = footerLayout(g, p.flowers.length);
    p.flowers.forEach((flower, i) => {
      const sprite = tileSprite(tex, flower, step - 2);
      sprite.x = start + i * step;
      sprite.y = g.H - g.footer / 2 - sprite.height / 2;
      stage.addChild(sprite);
      enter(sprite, i);
    });
  }
}

/** A fixed view to render instead of the live game store (replays). */
export interface StaticTable {
  view: GameView;
  names: string[];
}

export function TableCanvas({ fixed }: { fixed?: StaticTable } = {}) {
  const host = useRef<HTMLDivElement>(null);
  const fixedRef = useRef<StaticTable | undefined>(fixed);
  fixedRef.current = fixed;
  const appRef = useRef<Application | null>(null);
  const texRef = useRef<Textures | null>(null);
  const fontRef = useRef<string>("serif");
  const view = useGame((s) => s.view);
  const selected = useGame((s) => s.selected);
  const legal = useGame((s) => s.legal);
  const locale = useLocale((s) => s.locale);
  const {depth, back: customBack} = useTableStyle();
  const back = useAccount((s) => s.profile?.equipped.tile_back);
  const dealAnimation = useGame((s) => s.dealAnimation);
  const dealStep = useGame((s) => s.dealStep);

  useEffect(() => {
    try { useGame.setState({singleTap: localStorage.getItem("quelong.singleTap") === "true"}); } catch {}
    let disposed = false;
    let disconnect: (() => void) | undefined;
    const app = new Application();
    (async () => {
      const font = await ensureTileFont();
      if (disposed || !host.current) return;
      fontRef.current = font;
      await app.init({
        resizeTo: host.current!,
        backgroundAlpha: 0,
        antialias: true,
        resolution: Math.min(2, window.devicePixelRatio || 1),
        autoDensity: true,
      });
      if (disposed) {
        app.destroy(true);
        return;
      }
      host.current!.appendChild(app.canvas);
      texRef.current = buildTextures(font);
      appRef.current = app;
      app.renderer.on("resize", () => redraw());
      const observer = new ResizeObserver(() => {
        const el = host.current;
        if (!disposed && el?.clientWidth && el.clientHeight)
          app.renderer.resize(el.clientWidth, el.clientHeight);
      });
      observer.observe(host.current!);
      disconnect = () => observer.disconnect();
      redraw();
    })();
    return () => {
      disposed = true;
      if (appRef.current) {
        disconnect?.();
        poolFor(appRef.current).destroy();
        appRef.current.destroy(true, { children: true });
        texRef.current?.dispose();
        appRef.current = null;
      }
    };
  }, []);

  const redraw = () => {
    const app = appRef.current;
    let tex = texRef.current;
    const style = useTableStyle.getState();
    if (app && tex && (tex.back !== (style.back ?? (style.depth ? "rouge" : tileBack())) || tex.depth !== style.depth)) {
      tex.dispose();
      tex = texRef.current = buildTextures(fontRef.current); // a new tile back was equipped
    }
    const st = useGame.getState();
    const f = fixedRef.current;
    if (app && tex && f) {
      render(app, tex, { view: f.view, selected: null, discardable: new Set(),
        onTile: () => undefined, dealVisible: null });
      return;
    }
    if (!app || !tex || !st.view) return;
    const discardable = new Set<number>(
      st.legal.filter((a) => a.action_type === "DISCARD" || a.action_type === "TING")
        .map((a) => a.tile as number),
    );
    render(app, tex, {
      view: st.view,
      selected: st.selected,
      discardable,
      dealVisible: st.dealAnimation
        ? st.dealStep < 4 ? st.dealStep * 4
          : st.dealStep === 4 ? (st.view.hand_size ?? 16) : (st.view.hand_size ?? 16) + 1
        : null,
      onTile: (tile) => {
        const cur = useGame.getState();
        if (cur.selected === tile || (cur.singleTap && !cur.legal.some(a => a.action_type === "TING" && a.tile === tile))) {
          const ting = cur.legal.find((a) => a.action_type === "TING" && a.tile === tile);
          const plain = cur.legal.find((a) => a.action_type === "DISCARD" && a.tile === tile);
          // a second tap discards; declaring ready is an explicit button
          if (plain) cur.act(plain);
          else if (ting && cur.selected === tile) cur.act(ting);
          else cur.select(tile);
        } else {
          cur.select(tile);
        }
      },
    });
  };

  useEffect(() => {
    redraw();
  }, [view, selected, legal, fixed, locale, depth, customBack, back, dealAnimation, dealStep]);

  return <div ref={host} className="absolute inset-0" style={{filter: depth ? "drop-shadow(0 3px 2px #00171180)" : undefined}} aria-label="牌桌" role="img" />;
}
