export type Sample = { name: string; games: number; picks: number; wins: number; bucket: number };
export type InsightRow = Sample & { patch: string };

// The selected release is the last frame. Don't show future results for an
// older patch. The server sends published patches in reverse release order.
export function comparisonWindow(patches: string[], current: string) {
  const start = current === 'all' ? 0 : patches.indexOf(current);
  return start < 0 ? [] : patches.slice(start, start + 5);
}

export function frame(id: string, rows: Sample[], bucket: number, minGames = 0) {
  const counts = new Map<string, Omit<Sample, 'bucket'>>();
  let total = 0;
  for (const { name, games, picks, wins, bucket: band } of rows) {
    if (!picks || (bucket !== -1 && band !== bucket)) continue;
    const count = counts.get(name) ?? { name, games: 0, picks: 0, wins: 0 };
    count.games += games;
    count.picks += picks;
    count.wins += wins;
    counts.set(name, count);
    total += picks;
  }
  // Hide small samples only after combining bands. Keep every pick in the denominator.
  const points = [...counts.values()]
    .filter((row) => row.games >= minGames)
    .map((row) => ({
      ...row,
      share: (row.picks / total) * 100,
      rate: (row.wins / row.picks) * 100,
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
  const meanShare = points.reduce((sum, row) => sum + row.share, 0) / (points.length || 1);
  const meanWin = Math.max(50, points.reduce((sum, row) => sum + row.rate, 0) / (points.length || 1));
  return { id, points, meanShare, meanWin, hidden: counts.size - points.length };
}

export type Frame = ReturnType<typeof frame>;
export type Point = Frame['points'][number];

export function quadrant(row: Point, current: Frame) {
  if (row.rate >= current.meanWin) return row.share >= current.meanShare ? 'Meta' : 'Hidden gems';
  return row.share >= current.meanShare ? 'Fan favorites' : 'Meh';
}

export function chartScale(frames: Frame[]) {
  const points = frames.flatMap((f) => f.points);
  // One scale throughout playback. Leave room for the crest edges and labels.
  const xLow = Math.min(100, ...points.map((p) => p.share));
  const xHigh = Math.max(0, ...points.map((p) => p.share));
  const dx = Math.max(1, xHigh - xLow);
  const left = Math.min(99, Math.max(0, xLow - dx * 0.08));
  const right = Math.min(100, Math.max(left + 1, xHigh + dx * 0.08));
  const halfHeight = Math.max(5, ...points.map((p) => Math.abs(p.rate - 50)));
  const dy = Math.min(50, Math.ceil(halfHeight * 1.3));
  const x = (share: number) => 5 + (90 * (share - left)) / (right - left);
  const y = (rate: number) => 50 - (38 * (rate - 50)) / dy;
  const shares = Array.from({ length: 5 }, (_, i) => left + ((right - left) * i) / 4);
  const rates = Array.from({ length: 5 }, (_, i) => 50 + (dy * (i - 2)) / 2);
  return { x, y, shares, rates };
}

// No connecting lines across a patch where the civilization had no picks.
export function trails(frames: Frame[], end: number) {
  return frames.slice(1, end + 1).flatMap((after, i) => {
    const before = new Map(frames[i].points.map((row) => [row.name, row]));
    return after.points.flatMap((to) => {
      const from = before.get(to.name);
      return from ? [{ from, to, age: end - i - 1 }] : [];
    });
  });
}

// Put overlapping icons on the nearest open spot in their own quadrant,
// retaining the actual observations as dots. Each patch gets the same
// deterministic search order. Zero sizes are used during SSR.
export function placeCrests(
  current: Frame,
  scale: ReturnType<typeof chartScale>,
  width: number,
  height: number,
) {
  return spreadCrests(
    current.points.map((row) => ({ row, x: scale.x(row.share), y: scale.y(row.rate) })),
    scale.x(current.meanShare),
    scale.y(current.meanWin),
    width,
    height,
  );
}

export function spreadCrests<T>(
  points: { row: T; x: number; y: number }[],
  splitX: number,
  splitY: number,
  width: number,
  height: number,
) {
  const gap = width <= 440 ? 23 : points.length > 30 ? 27 : 34;
  const placed: { x: number; y: number }[] = [];
  return points.map(({ row, x, y }) => {
    const accepts = (px: number, py: number) => {
      if (px < (gap * 50) / width || px > 100 - (gap * 50) / width || py < 11 || py > 89) return false;
      if (px >= splitX !== x >= splitX || py <= splitY !== y <= splitY) return false;
      return placed.every((p) => ((p.x - px) * width) ** 2 + ((p.y - py) * height) ** 2 >= (100 * gap) ** 2);
    };
    let cx = x,
      cy = y;
    if (width && height && !accepts(x, y)) {
      find: for (let ring = 1; ring <= 20; ring++) {
        const radius = (ring * gap) / 3;
        for (let i = 0; i < ring * 8; i++) {
          const angle = (i * Math.PI) / (4 * ring);
          const px = x + (100 * radius * Math.cos(angle)) / width;
          const py = y + (100 * radius * Math.sin(angle)) / height;
          if (accepts(px, py)) {
            cx = px;
            cy = py;
            break find;
          }
        }
      }
    }
    placed.push({ x: cx, y: cy });
    return { row, x, y, cx, cy };
  });
}
