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
    const points = priorGames.map((label, band) => {
      const row = group.find((r) => r.band === band);
      if (!row || row.games < minimumGames || row.players < minimumPlayers || row.margin === null)
        return null;
      const rate = (100 * row.wins) / row.games;
      return {
        label,
        rate,
        games: row.games,
        players: row.players,
        low: Math.max(0, rate - row.margin),
        high: Math.min(100, rate + row.margin),
      };
    });
    return { name, games, overall: (100 * wins) / games, points };
  });
}

export type Curve = ReturnType<typeof curves>[number];

export function comparisons(data: Curve[]) {
  return data.flatMap(({ name, points, games }) => {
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
        share: (100 * returning.games) / games,
        games: returning.games,
        players: returning.players,
      },
    ];
  });
}

export type Comparison = ReturnType<typeof comparisons>[number];
export type Metric = keyof Comparison;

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
