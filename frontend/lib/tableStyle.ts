import { create } from "zustand";
import { TABLE_CLOTHS, WIN_EFFECTS } from "./cosmetics";
import { TILE_BACKS, type TileBack } from "./tilePainter";

export const tableCloths: Record<string, [string, string]> = { sandalwood: ["#dfbc83", "#b3814c"], ...TABLE_CLOTHS };
export const finishes = { ...TILE_BACKS, jade: ["#339775", "#146449", "#073529"], rouge: ["#c94c38", "#98291f", "#571812"] } as const;
type Style = { depth: boolean; cloth?: string; back?: TileBack; effect?: string; title: string };
const key = "quelong.appearance.v1";
export const useTableStyle = create<Style>(() => ({ depth: true, title: "" }));

export function restoreStyle() {
  try {
    const v = JSON.parse(localStorage.getItem(key) || "{}") ?? {};
    useTableStyle.setState({
      depth: v.depth !== false,
      cloth: Object.hasOwn(tableCloths, v.cloth) ? v.cloth : undefined,
      back: Object.hasOwn(finishes, v.back) ? v.back : undefined,
      effect: Object.hasOwn(WIN_EFFECTS, v.effect) ? v.effect : undefined,
      title: typeof v.title === "string" ? v.title.slice(0, 6) : "",
    });
  } catch { /* Storage may be disabled. */ }
}

export function changeStyle(change: Partial<Style>) {
  useTableStyle.setState(change);
  try { localStorage.setItem(key, JSON.stringify(useTableStyle.getState())); } catch {}
}
