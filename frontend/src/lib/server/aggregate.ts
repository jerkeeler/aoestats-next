import type { filters } from '../filters';
import { epochDay } from '../time';
import type { InsightRow } from '../insightSeries';
import { BIN_NAMES, BIN_SECONDS } from '../duration';
import { civProfile, rankRows, type DetailStats } from '../ranked';
import { TeamCounts } from './teams';
import type { MapPick } from '../matrix';
import type { Pair, Row } from './stats';

export type Block = { patch: string; day?: number; maps: string[]; civs: string[]; data: Buffer };
export type Selection = {
  page: string;
  detail: string;
  f: ReturnType<typeof filters>;
  recent: string[];
  eloBands: number[];
};

class Count {
  games = 0;
  picks = 0;
  wins = 0;
  seconds = 0;
  last = -1;

  // Count a game once even if multiple teammates picked the same civilization.
  add(game: number, won: number, seconds: number) {
    if (this.last !== game) {
      this.games++;
      this.last = game;
    }
    this.picks++;
    this.wins += won;
    this.seconds += seconds;
  }
}

const order = new Intl.Collator('en', { ignorePunctuation: true });
function table(kind: string, names: string[], counts: Count[][]) {
  const rows: Row[] = [];
  const weight = kind === 'maps' ? 'games' : 'picks';
  for (const [bucket, band] of counts.entries()) {
    if (!band) continue;
    const total = band.reduce((sum, c) => sum + c[weight], 0);
    band.forEach((c, i) => {
      const { games, picks, wins, seconds } = c;
      rows.push({
        kind,
        name: names[i],
        games,
        picks,
        wins,
        bucket,
        mean: seconds / picks,
        rate: (100 * wins) / picks,
        share: (100 * c[weight]) / total,
      });
    });
  }
  return rows.sort((a, b) => a.bucket - b.bucket || b.rate - a.rate || order.compare(a.name, b.name));
}

function bucket(elo: number, cuts: number[]) {
  let index = 0;
  while (index < cuts.length && elo > cuts[index]) index++;
  return index;
}

export function aggregate(blocks: Block[], catalog: Map<string, string>, selection: Selection) {
  const { page, detail, f, recent, eloBands } = selection;
  const profile = page === 'civs' && !!detail;
  const matrix = page === 'civs' && !detail;
  const mapDetail = page === 'maps' && !!detail;
  const selectedMap = mapDetail ? detail : f.map;
  const showCivs = !profile && (page !== 'maps' || mapDetail);
  const showMaps = !mapDetail && page !== 'insights';
  const summaryMaps = showMaps && !detail && !f.map && !f.range;
  const releases = recent.slice(0, 2);
  const compare = profile || page === 'insights' ? recent : releases;
  const days = f.range ? recent.map(epochDay) : null;
  const civIds = new Map<string, number>();
  const mapIds = new Map<string, number>();
  function intern(ids: Map<string, number>, key: string) {
    const id = ids.get(key) ?? ids.size;
    if (id === ids.size) ids.set(key, id);
    return id;
  }
  const indexes = blocks.map((block) => ({
    civIndex: block.civs.map((id) => intern(civIds, catalog.get(id) ?? 'unknown-' + id)),
    mapIndex: block.maps.map((name) => intern(mapIds, name)),
  }));
  const names = [...civIds.keys()];
  const maps = [...mapIds.keys()];
  const selectedMapIndex = maps.indexOf(selectedMap);
  const target = names.indexOf(detail);
  const width = names.length;
  const bands = f.cuts.length + 1;
  const civs: Count[][] = [],
    mapRows: Count[][] = [],
    duration: Count[][] = [],
    opponents: Count[][] = [];
  const history = new Map<string, Count[][]>();
  const teams =
    page === 'civs' && f.mode.includes('team_')
      ? new TeamCounts(names, bands, profile ? target : null)
      : null;
  const picks = new Uint32Array(page === 'maps' && !detail ? bands * width * maps.length : 0);
  const wins = new Uint32Array(picks.length);
  const pairCounts = new Uint32Array(matrix ? bands * width * width : 0);
  const pairWins = new Uint32Array(pairCounts.length);
  let sampleGame = 0,
    matches = 0,
    mapTotal = 0,
    secondsSum = 0,
    selections = 0;
  for (const [index, { patch, day, data }] of blocks.entries()) {
    const { mapIndex, civIndex } = indexes[index];
    // The reader already restricted blocks to the inclusive date range.
    const frame = days ? recent[days.findIndex((start) => start <= day!)] : patch;
    const current = !!f.range || f.patch === 'all' || f.patch === patch;
    const trends = (profile && current) || ((showCivs || profile) && compare.includes(frame));
    if (!current && !trends) continue;
    const points = history.get(frame) ?? [];
    if (trends) history.set(frame, points);
    // See ranked.py. Skip an entire game before touching seats when possible.
    const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
    for (let offset = 0; offset < data.length;) {
      const elo = view.getInt32(offset);
      const seconds = view.getFloat64(offset + 4);
      const map = mapIndex[view.getUint16(offset + 12)];
      const mirror = data[offset + 14];
      const size = data[offset + 15];
      const start = offset + 16;
      offset = start + size * 4;
      if (
        (!f.mirrors && mirror) ||
        (f.min != null && elo <= f.min) ||
        (f.max != null && (elo === -2147483648 || elo > f.max))
      )
        continue;
      if (current) mapTotal++;
      if (selectedMap && map !== selectedMapIndex) continue;
      const band = bucket(elo, f.cuts);
      const samples = trends ? (points[profile ? bucket(elo, eloBands) : band] ??= []) : undefined;
      // Comparison patches also include games outside the selected match count.
      if (samples) sampleGame++;
      if (summaryMaps && current) {
        // Summary maps store one duration per game and one pick per seat.
        const counts = ((mapRows[band] ??= [])[map] ??= new Count());
        counts.games++;
        counts.picks += size;
        counts.wins += Math.floor(size / 2);
        counts.seconds += seconds;
      }
      if (current) teams?.addGame(view, start, size, civIndex, band);
      let selected = false;
      for (let i = start; i < offset; i += 4) {
        const civ = civIndex[view.getUint16(i)];
        const won = data[i + 3];
        if (samples) (samples[civ] ??= new Count()).add(sampleGame, won, seconds);
        if (!current || (profile && civ !== target)) continue;
        if (!selected) matches++;
        selected = true;
        if (picks.length) {
          const key = (band * width + civ) * maps.length + map;
          picks[key]++;
          wins[key] += won;
        }
        if (showCivs) ((civs[band] ??= [])[civ] ??= new Count()).add(matches, won, seconds);
        if (detail) {
          const bin = Math.floor(seconds / BIN_SECONDS);
          ((duration[band] ??= [])[bin] ??= new Count()).add(matches, won, seconds);
          secondsSum += seconds;
          selections++;
        }
        if (showMaps && !summaryMaps)
          ((mapRows[band] ??= [])[map] ??= new Count()).add(matches, won, seconds);
        if (matrix || profile) {
          const team = data[i + 2];
          for (let j = start; j < offset; j += 4) {
            if (!team || !data[j + 2] || data[j + 2] === team) continue;
            const other = civIndex[view.getUint16(j)];
            if (matrix) {
              const k = (band * width + civ) * width + other;
              pairCounts[k]++;
              pairWins[k] += won;
            } else ((opponents[band] ??= [])[other] ??= new Count()).add(matches, won, seconds);
          }
        }
      }
    }
  }

  const mapPicks: MapPick[] = [];
  picks.forEach((count, key) => {
    if (count)
      mapPicks.push({
        name: names[Math.floor(key / maps.length) % width],
        map: maps[key % maps.length],
        bucket: Math.floor(key / (width * maps.length)),
        picks: count,
        wins: wins[key],
      });
  });
  const pairs: Pair[] = [];
  pairCounts.forEach((count, k) => {
    if (count)
      pairs.push({
        name: names[Math.floor(k / width) % width],
        opponent: names[k % width],
        pairs: count,
        wins: pairWins[k],
        bucket: Math.floor(k / (width * width)),
      });
  });
  const samples: InsightRow[] = [];
  for (const [patch, points] of history) {
    points.forEach((band, bucket) =>
      band.forEach(({ games, picks, wins }, i) => {
        samples.push({ patch, bucket, name: names[i], games, picks, wins });
      }),
    );
  }
  const rows: Record<string, Row[]> = {};
  if (civs.length) rows.civs = table('civs', names, civs);
  if (mapRows.length) rows.maps = table('maps', maps, mapRows);
  if (opponents.length) rows.opponent = table('opponent', names, opponents);
  if (duration.length) rows.duration = table('duration', BIN_NAMES, duration);
  if (rows.civs && page !== 'insights') rankRows(rows.civs, samples, releases);
  let detailStats: DetailStats | null = null;
  if (mapDetail && matches)
    detailStats = { kind: 'maps', games: matches, total: mapTotal, share: (100 * matches) / mapTotal };
  if (profile && matches) {
    const result = civProfile(
      samples,
      detail,
      f.patch || 'all',
      recent,
      secondsSum / selections,
      !!f.cuts.length,
    );
    if (result) {
      detailStats = result.detailStats;
      rows.patches = result.patches;
      rows.rating = result.rating;
    }
  }
  return {
    rows,
    matches,
    pairs,
    mapPicks,
    teams: teams?.rows() ?? [],
    detailStats,
    trends: page === 'insights' ? samples : [],
  };
}
