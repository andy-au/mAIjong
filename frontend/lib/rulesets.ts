import { games } from "./rulesets.generated";
export { games };
export type Game = typeof games[number];
export type RulesetId = Game["id"];

type Selection = { ruleset?: string; hand_size?: number; ruleset_version?: number };

export function gameFor(selection?: Selection | null): Game {
  // Only old room snapshots and replays identify the game by tile count.
  const id = selection?.ruleset ?? (selection?.hand_size === 13 ? "hong_kong" : "taiwan");
  const game = games.find(g => g.id === id);
  if (!game || (selection?.ruleset_version != null && selection.ruleset_version !== game.version)) {
    throw new Error("此玩法版本尚未支援，請更新雀龍。");
  }
  return game;
}
