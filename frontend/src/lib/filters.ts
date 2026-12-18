import { dateRange } from './time';

export const chartBands = [1000, 1100, 1200, 1400, 2000];
export const dimensions = ['civs', 'maps', 'players'];
export const titles: Record<string, string> = {
  civs: 'Civilizations',
  maps: 'Maps',
  players: 'Players',
  insights: 'Insights',
  tournaments: 'Tournaments',
  backups: 'Weekly backups',
  faq: 'FAQ',
  'api-info': 'Data & API',
  changelog: 'Changelog',
  overview: 'Overview',
  duration: 'Game length',
  opponent: 'Opposing civilizations',
  patches: 'Patches',
};
export function label(value: string) {
  if (value.startsWith('unknown-')) return 'Unknown · ' + value.slice(8);
  return value.replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}
export function filters(q: URLSearchParams) {
  function number(s: string) {
    if (!/^\d{1,6}$/.test(s)) throw Error('Use whole numbers from 0 to 999999.');
    return Number(s);
  }
  const min = q.get('min') ? number(q.get('min')!) : null;
  const max = q.get('max') ? number(q.get('max')!) : null;
  if (min !== null && max !== null && min >= max)
    throw Error('The upper Elo rating must be higher than the lower rating.');
  const cuts = q.get('cuts')?.trim()
    ? q
        .get('cuts')!
        .split(',')
        .map((v) => number(v.trim()))
    : [];
  const bounds = [min ?? -1, ...cuts, max ?? Infinity];
  if (cuts.length > 12 || bounds.some((v, i) => i > 0 && v <= bounds[i - 1]))
    throw Error('Enter up to 12 increasing cutoffs inside your Elo range.');
  return {
    min,
    max,
    cuts,
    mode: q.get('mode') || 'random_map',
    map: q.get('map') || '',
    stage: q.get('stage') || '',
    range: dateRange(q),
    // True when the report follows today because the URL names no patch or dates.
    rolling: false,
    patch: q.get('patch') || '',
    mirrors: q.has('mirrors'),
  };
}
export function band(i: number, cuts: number[]) {
  return i === 0
    ? '≤ ' + cuts[0]
    : i === cuts.length
      ? '> ' + cuts[i - 1]
      : '> ' + cuts[i - 1] + ' to ' + cuts[i];
}

export function displayName(value: string) {
  return label(value).replace(/^Unknown · .*:/, 'Unknown · ');
}
