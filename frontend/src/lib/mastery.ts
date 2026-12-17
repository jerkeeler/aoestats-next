export const priorGames = ['0', '1–20', '21–50', '50+'];
export const minimumGames = 200;
export const minimumPlayers = 50;

export type MasteryRow = {
  name: string;
  band: number;
  games: number;
  wins: number;
  players: number;
  margin: number | null;
  gap_margin: number | null;
  classified: number;
  classified_players: number;
  specialists: number;
};

export function curves(rows: MasteryRow[]) {
  const groups = new Map<string, MasteryRow[]>();
  for (const row of rows) {
    if (!groups.has(row.name)) groups.set(row.name, []);
    groups.get(row.name)!.push(row);
  }
  return [...groups].map(([name, group]) => {
    const games = group.reduce((sum, row) => sum + row.games, 0);
    const wins = group.reduce((sum, row) => sum + row.wins, 0);
    const { classified, classified_players, specialists } = group[0];
    const bands = priorGames.map((_, band) => group.find((r) => r.band === band));
    const samples = bands.map((r) => ({ games: r?.games ?? 0, players: r?.players ?? 0 }));
    const points = bands.map((row, band) => {
      if (!row || row.games < minimumGames || row.players < minimumPlayers || row.margin === null)
        return null;
      const rate = (100 * row.wins) / row.games;
      return {
        label: priorGames[band],
        gapMargin: row.gap_margin,
        rate,
        games: row.games,
        players: row.players,
        low: Math.max(0, rate - row.margin),
        high: Math.min(100, rate + row.margin),
      };
    });
    const specialistShare =
      classified >= minimumGames && classified_players >= minimumPlayers
        ? (100 * specialists) / classified
        : null;
    return { name, games, overall: (100 * wins) / games, points, samples, classified, specialistShare };
  });
}

export type Curve = ReturnType<typeof curves>[number];

export function comparisons(data: Curve[]) {
  return data.flatMap(({ name, points, games, classified, specialistShare }) => {
    const [first, returning, regular, veteran] = points;
    if (!first || !returning) return [];
    return [
      {
        name,
        first: first.rate,
        returning: returning.rate,
        regular: regular?.rate ?? null,
        veteran: veteran?.rate ?? null,
        returningGap: returning.rate - first.rate,
        regularGap: regular ? regular.rate - first.rate : null,
        returningMargin: returning.gapMargin,
        regularMargin: regular?.gapMargin ?? null,
        specialistShare,
        coverage: (100 * classified) / games,
        share: (100 * returning.games) / games,
        games: returning.games,
        players: returning.players,
      },
    ];
  });
}

export type Comparison = ReturnType<typeof comparisons>[number];
export type Metric = Exclude<keyof Comparison, 'regularMargin' | 'returningMargin'>;

export function gapInterval(gap: number, margin: number | null) {
  if (margin === null) return null;
  const low = Math.max(-100, gap - margin);
  const high = Math.min(100, gap + margin);
  return { low, high, positive: low > 0, negative: high < 0 };
}

export function sortedComparisons(rows: Comparison[], metric: Metric, ascending: boolean) {
  return rows.slice().sort((a, b) => {
    const byName = a.name.localeCompare(b.name);
    if (metric === 'name') return ascending ? byName : -byName;
    const left = a[metric],
      right = b[metric];
    if (left === null || right === null) return Number(left === null) - Number(right === null) || byName;
    return (ascending ? left - right : right - left) || byName;
  });
}

export function masteryScale(rows: Comparison[]) {
  return winScale(
    rows.flatMap(({ first, returning, regular }) =>
      regular === null ? [first, returning] : [first, returning, regular],
    ),
  );
}

export function winScale(values: number[]) {
  const radius = Math.max(4, ...values.map((v) => Math.abs(v - 50)));
  const half = Math.min(50, Math.ceil(radius / 2) * 2);
  return {
    ticks: Array.from({ length: 5 }, (_, i) => 50 + ((i - 2) * half) / 2),
    position: (rate: number) => 50 + (40 * (rate - 50)) / half,
  };
}
