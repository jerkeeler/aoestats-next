import type { Row } from './server/stats';

export type Release = { number: string; released: string | null; label?: string; tick?: string };

export function patchHistory(
  calendar: Release[],
  rows: (Pick<Row, 'name' | 'picks' | 'wins' | 'bucket' | 'rank' | 'population'> & { share?: number })[],
  bucket: number,
) {
  const totals = new Map<string, { wins: number; picks: number; rank?: number; share?: number }>();
  const combined = rows.some((r) => r.bucket === -1);
  for (const row of rows) {
    if ((combined || bucket !== -1) && row.bucket !== bucket) continue;
    const total = totals.get(row.name) ?? { wins: 0, picks: 0 };
    total.wins += row.wins;
    total.picks += row.picks;
    totals.set(row.name, { ...total, rank: row.rank, share: row.population ? row.share : undefined });
  }
  const points = calendar.map((release) => {
    const { wins, picks, rank, share } = totals.get(release.number) ?? { wins: 0, picks: 0 };
    return {
      ...release,
      label: release.label ?? release.number,
      wins,
      picks,
      rank: rank ?? null,
      share: share ?? null,
      rate: picks ? (100 * wins) / picks : null,
    };
  });
  return { points, unassigned: totals.get('Unassigned')?.picks ?? 0 };
}

// All three patch charts share one selection but have different widths. Keep
// the selected patch visible on keyboard navigation and on phone rotation.
export function followPatch(node: HTMLElement, active: number) {
  function reveal() {
    const button = node.querySelectorAll('button')[active];
    if (!button) return;
    const view = node.getBoundingClientRect();
    const point = button.getBoundingClientRect();
    if (point.left < view.left || point.right > view.right) {
      node.scrollLeft += (point.left + point.right - view.left - view.right) / 2;
    }
  }
  const observer = new ResizeObserver(reveal);
  observer.observe(node);
  if (node.firstElementChild) observer.observe(node.firstElementChild);
  return {
    update(index: number) {
      active = index;
      reveal();
    },
    destroy() {
      observer.disconnect();
    },
  };
}
