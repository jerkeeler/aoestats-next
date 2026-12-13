// Wilson score interval for a binomial proportion, expressed as percentages.
export function interval(wins: number, n: number) {
  const z = 1.96,
    p = wins / n,
    adjusted = 1 + (z * z) / n;
  const center = (p + (z * z) / (2 * n)) / adjusted;
  const spread = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / adjusted;
  return [Math.max(0, 100 * (center - spread)), Math.min(100, 100 * (center + spread))];
}
