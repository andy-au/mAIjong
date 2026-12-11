export interface HkScoringConfig {
  hk_min_faan: number;
  hk_scoring: "half" | "full" | "custom";
  hk_min_points: number;
  hk_custom_points: number[];
}

const HALF_MULTIPLIERS = [0, 1, 2, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192];

/** One payer's point unit; the server uses the same integer rounding. */
export function hkPointsForFaan(faan: number, config: HkScoringConfig): number {
  if (config.hk_scoring === "custom") return config.hk_custom_points[faan - 1];
  if (config.hk_scoring === "full") {
    return config.hk_min_points * 2 ** (faan - config.hk_min_faan);
  }
  const denominator = HALF_MULTIPLIERS[config.hk_min_faan];
  return Math.floor((config.hk_min_points * HALF_MULTIPLIERS[faan]
    + Math.floor(denominator / 2)) / denominator);
}
