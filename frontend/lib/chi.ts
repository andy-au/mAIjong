/** Taiwanese tables put the claimed tile between the two held tiles. */
export function chiOrder<T>(tiles: T[], called: T | null, centerClaim: boolean): T[] {
  if (!centerClaim || called === null || tiles.length !== 3 || !tiles.includes(called)) return tiles;
  const held = tiles.filter(tile => tile !== called);
  return held.length === 2 ? [held[0], called, held[1]] : tiles;
}
