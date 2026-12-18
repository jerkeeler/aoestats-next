import { label, type filters } from './filters';
import { defaultDays } from './time';
export const origin = 'https://aoestats.io';
type Selection = ReturnType<typeof filters>;
export const brackets = [
  ['All Elo', '', ''],
  ['≤ 800', '', '800'],
  ['800–1000', '800', '1000'],
  ['1000–1300', '1000', '1300'],
  ['1300–2000', '1300', '2000'],
  ['> 2000', '2000', ''],
];
export function modeTitle(mode: string) {
  return mode.startsWith('co_') ? label(mode.slice(3)) + ' (controller)' : label(mode);
}
export function rankedQuery(f: Selection, map = f.map) {
  const q = new URLSearchParams();
  if (f.mode !== 'random_map') q.set('mode', f.mode);
  if (f.rolling) {
    // Leave the default dates out so shared links keep following today.
  } else if (f.range) {
    for (const [key, value] of Object.entries(f.range)) q.set(key, value);
  } else if (f.patch) q.set('patch', f.patch);
  if (f.min !== null) q.set('min', String(f.min));
  if (f.max !== null) q.set('max', String(f.max));
  if (f.cuts.length) q.set('cuts', f.cuts.join(','));
  if (f.mirrors) q.set('mirrors', 'on');
  if (map) q.set('map', map);
  return q.size ? '?' + q : '';
}
export function patchLabel(number: string | number, description?: string | null) {
  return description?.trim() ? number + ' · ' + description.trim() : String(number);
}
export function selectionTitle(f: Selection, description?: string) {
  return [
    modeTitle(f.mode),
    f.rolling
      ? 'Last ' + defaultDays + ' days'
      : f.range
        ? f.range.from + ' – ' + f.range.to + ' UTC'
        : f.patch === 'all'
          ? 'All patches'
          : 'Patch ' + patchLabel(f.patch, description),
    f.map && label(f.map),
    (f.min !== null || f.max !== null) &&
      'Elo ' + [f.min !== null && '> ' + f.min, f.max !== null && '≤ ' + f.max].filter(Boolean).join(' and '),
    f.cuts.length > 0 && 'Split at ' + f.cuts.join(', '),
    f.mirrors && 'Mirrors included',
  ]
    .filter(Boolean)
    .join(' · ');
}
export function longDate(date: string) {
  return new Date(date).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  });
}
