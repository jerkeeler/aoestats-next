export const intervals = {
  week: 'week',
  fortnight: 'two weeks',
  month: 'month',
  quarter: 'quarter',
  year: 'year',
};
export type Interval = keyof typeof intervals;
export type DateRange = { from: string; to: string; interval: Interval };

const dayMs = 86_400_000;
export function epochDay(date: string) {
  return Date.parse(date) / dayMs;
}

function iso(date: Date) {
  return date.toISOString().slice(0, 10);
}

function valid(date: string) {
  return (
    /^[1-9]\d{3}-\d{2}-\d{2}$/.test(date) && Number.isFinite(Date.parse(date)) && iso(new Date(date)) === date
  );
}

export function dateRange(q: URLSearchParams): DateRange | null {
  if (!['from', 'to', 'interval'].some((key) => q.has(key))) return null;
  if (q.has('patch')) throw Error('Choose either a patch or a date range.');
  const from = q.get('from') ?? '';
  const to = q.get('to') ?? '';
  if (!valid(from) || !valid(to) || from > to) throw Error('Enter a valid start and end date in order.');
  const interval = q.get('interval') ?? 'week';
  if (!Object.hasOwn(intervals, interval)) throw Error('Choose a valid time interval.');
  const range = { from, to, interval: interval as Interval };
  timeFrames(range);
  return range;
}

// Week-sized periods start on the selected date. Longer periods follow the
// UTC calendar, with the first and last periods clipped to the selection.
export function timeFrames({ from, to, interval }: DateRange) {
  const starts: string[] = [];
  const date = new Date(from);
  const end = Date.parse(to);
  while (date.getTime() <= end) {
    if (starts.length === 520)
      throw Error('Choose a longer interval or a shorter date range (520 periods maximum).');
    starts.push(iso(date));
    if (interval === 'week' || interval === 'fortnight') {
      date.setUTCDate(date.getUTCDate() + (interval === 'week' ? 7 : 14));
    } else {
      const months = { month: 1, quarter: 3, year: 12 }[interval];
      date.setUTCMonth((Math.floor(date.getUTCMonth() / months) + 1) * months, 1);
    }
  }
  return starts;
}

export function periodLabel(starts: string[], index: number, to: string) {
  const next = starts[index + 1];
  const end = next ? iso(new Date(Date.parse(next) - dayMs)) : to;
  const from = starts[index];
  return from === end ? from : from + ' – ' + end;
}

export function recentDates(days: number, now = new Date()) {
  return { from: iso(new Date(now.getTime() - (days - 1) * dayMs)), to: iso(now) };
}

export function periodTick(start: string, interval: Interval) {
  const year = start.slice(0, 4);
  const month = Number(start.slice(5, 7));
  if (interval === 'year') return year;
  if (interval === 'quarter') return 'Q' + Math.ceil(month / 3) + ' ’' + year.slice(2);
  if (interval === 'month') return start.slice(0, 7);
  return start.slice(5);
}

export function previousPeriod(interval: Exclude<Interval, 'fortnight'>, now = new Date()) {
  const start = new Date(iso(now));
  if (interval === 'week') {
    start.setUTCDate(start.getUTCDate() - ((start.getUTCDay() + 6) % 7));
    return recentDates(7, new Date(start.getTime() - dayMs));
  }
  const months = { month: 1, quarter: 3, year: 12 }[interval];
  start.setUTCMonth(Math.floor(start.getUTCMonth() / months) * months, 1);
  const to = iso(new Date(start.getTime() - dayMs));
  start.setUTCMonth(start.getUTCMonth() - months);
  return { from: iso(start), to };
}
