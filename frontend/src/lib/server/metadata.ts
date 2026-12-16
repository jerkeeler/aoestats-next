import { displayName, label, titles } from '../filters';
import { selectionTitle } from '../navigation';
import type { report } from './stats';

const descriptions: Record<string, string> = {
  faq: 'Learn how aoestats collects Age of Empires II matches, groups Elo ratings and calculates win rates, pick rates and confidence intervals.',
  backups:
    'Download weekly Age of Empires II ranked matches and player results as Parquet files with SHA-256 checksums.',
  changelog:
    'Read about new features, data updates and fixes to the Age of Empires II statistics on aoestats.',
  'api-info':
    'Query ranked Age of Empires II statistics by game mode, patch or date range, map and Elo. See an example request and the fields returned by the API.',
  tournaments:
    'Browse Age of Empires II tournaments by date, location and prize pool. Open an event to see match results and player statistics.',
};

export function metadata(result: Awaited<ReturnType<typeof report>>) {
  const { page, detail, event, f, matches, detailStats: stats } = result;
  const name = displayName(detail);
  if (event) {
    const subject = detail ? name + ' · ' + titles[page] : titles[page];
    const stage = f.stage ? ' · ' + label(f.stage) : '';
    return {
      title: `${subject} · ${event.name}${stage} · aoestats`,
      description:
        page === 'overview'
          ? `Explore ${event.name} match results, player standings, maps and civilization picks in Age of Empires II.`
          : detail
            ? `See match results for ${name} at ${event.name}. Explore statistics by tournament stage.`
            : `Compare ${titles[page].toLowerCase()} at ${event.name}. View match results and game counts by tournament stage.`,
    };
  }
  if (!result.ranked) return { title: titles[page] + ' · aoestats', description: descriptions[page] };

  const sample = matches.toLocaleString('en-US') + (matches === 1 ? ' match' : ' matches');
  const ranked = (title: string, summary: string) => ({
    title: title + ' · Age of Empires II · aoestats',
    description:
      result.warning || `${matches ? summary : 'No matches for this selection.'} ${selectionTitle(f)}.`,
  });
  if (page === 'insights')
    return ranked(
      'Civilization Trends',
      f.range
        ? 'Track how civilization win rates and pick rates change over time.'
        : 'Track how civilization win rates and pick rates change across Age of Empires II patches.',
    );
  if (page === 'maps') {
    if (!detail)
      return ranked(
        'Ranked Maps',
        `Compare map popularity and play rates across ${sample} in ranked Age of Empires II.`,
      );
    const summary =
      stats?.kind === 'maps'
        ? `${name} has a ${stats.share.toFixed(2)}% play rate (${sample}). Compare civilization win rates and game length.`
        : `Explore civilization win rates, picks and game length on ${name} in ranked Age of Empires II.`;
    return ranked(`${name} Map Stats`, summary);
  }
  if (!detail)
    return ranked(
      'Civilization Rankings',
      `Compare win rates, pick rates and head-to-head matchups across ${sample} in ranked Age of Empires II.`,
    );
  const summary =
    stats?.kind === 'civs' && stats.picks
      ? `${name} rank #${stats.rank} with a ${((100 * stats.wins) / stats.picks).toFixed(1)}% win rate and a ${stats.share.toFixed(2)}% pick rate across ${sample}.`
      : `Explore ${name} win rates by opponent, map and Elo in Age of Empires II. Compare pick rates and rankings over time.`;
  return ranked(`${name} Win Rates and Matchups`, summary);
}
