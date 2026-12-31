import { useEffect, useState } from "react";
import { games, type RulesetId } from "./rulesets";

const defaults = {
  base_points: 100, tai_points: 50, ligu: false, migi_rounds: 0 as 0 | 1 | 2,
  hk_min_faan: 3, hk_max_faan: 10, hk_min_points: 8,
  hk_scoring: "half" as "half" | "full" | "custom",
  hk_custom_points: [2, 4, 8, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384],
  hk_flowers: true, hk_closed_faan: true, hk_discard_mode: "full" as "full" | "half",
  hk_bao: true, hk_bao_covers_discard: false,
};
type Options = typeof defaults;
type Drafts = Partial<Record<RulesetId, Options>>;
const legacy: Partial<Record<RulesetId, string>> = { hong_kong: "13", taiwan: "16" };

// Each registered game has its own draft even if two games share the same form.
export function useRuleOptions(id: RulesetId) {
  const [drafts, setDrafts] = useState<Drafts>({});
  useEffect(() => {
    const saved: Drafts = {};
    for (const game of games) {
      try {
        const old = legacy[game.id];
        const raw = localStorage.getItem("quelong.rules." + game.id)
          ?? (old && localStorage.getItem("quelong.rules." + old));
        if (!raw) continue;
        const options = { ...defaults, ...JSON.parse(raw) };
        if (!Array.isArray(options.hk_custom_points) || options.hk_custom_points.length !== 13) {
          options.hk_custom_points = defaults.hk_custom_points;
        }
        saved[game.id] = options;
      } catch { /* A bad preference must not affect other games. */ }
    }
    setDrafts(saved);
  }, []);
  function field<K extends keyof Options>(key: K) {
    const set = (value: Options[K]) => setDrafts(all => ({
      ...all, [id]: { ...(all[id] ?? defaults), [key]: value },
    }));
    return [(drafts[id] ?? defaults)[key], set] as const;
  }
  return field;
}
