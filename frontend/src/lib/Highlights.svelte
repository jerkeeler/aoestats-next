<script lang="ts">
  import type { Row } from './server/stats';
  import { displayName } from './filters';
  import { mapQuery } from './ranked';
  import Crest from './Crest.svelte';
  let { rows, query, detail }: { rows: Record<string, Row[]>; query: string; detail: string } = $props();
  function combine(entries: Row[]) {
    const out = new Map<string, { name: string; picks: number; wins: number; games: number }>();
    let total = 0;
    for (const r of entries) {
      const v = out.get(r.name) ?? { name: r.name, picks: 0, wins: 0, games: 0 };
      v.picks += r.picks;
      v.wins += r.wins;
      v.games += r.games;
      total += r.picks;
      out.set(r.name, v);
    }
    return [...out.values()].map((v) => ({
      ...v,
      rate: (100 * v.wins) / v.picks,
      share: (100 * v.picks) / total,
    }));
  }
  let list = $derived(combine((detail ? rows.opponent : rows.civs) ?? []));
  let top = $derived([...list].sort((a, b) => b.picks - a.picks)[0]);
  let minimum = $derived(detail ? 20 : 100);
  let best = $derived(list.filter((v) => v.picks >= minimum).sort((a, b) => b.rate - a.rate)[0]);
  let map = $derived(combine(rows.maps ?? []).sort((a, b) => b.games - a.games)[0]);
  let total = $derived(
    (rows.duration ?? []).reduce((v, r) => ({ wins: v.wins + r.wins, picks: v.picks + r.picks }), {
      wins: 0,
      picks: 0,
    }),
  );
</script>

<div class="highlights panel">
  {#if detail && total.picks}
    <div>
      <div><small>Win rate</small><b>{((100 * total.wins) / total.picks).toFixed(1)}%</b></div>
      <div class="score">
        {total.wins.toLocaleString('en-US')}W · {(total.picks - total.wins).toLocaleString('en-US')}L
        <i style:--pct={(100 * total.wins) / total.picks + '%'}></i>
      </div>
    </div>
  {/if}
  {#each [best, detail && top === best ? undefined : top, ...(detail && top !== best ? [] : [map])] as item, i}
    {#if item}
      {@const kind = i === 2 ? 'maps' : 'civs'}
      <a href="/{kind}/{encodeURIComponent(item.name)}{kind === 'maps' ? mapQuery(query) : query}">
        <Crest name={item.name} {kind} size={48} />
        <div>
          <small>
            {i === 0
              ? detail
                ? 'Best matchup'
                : 'Highest win rate'
              : i === 1
                ? detail
                  ? 'Most faced'
                  : 'Most picked'
                : 'Most played map'}
          </small>
          <b>{displayName(item.name)}</b>
        </div>
        <div class="score">
          <strong class:win={i === 0 && item.rate >= 50} class:loss={i === 0 && item.rate < 50}>
            {i === 2
              ? item.games.toLocaleString('en-US')
              : (i === 0 ? item.rate : item.share).toFixed(1) + '%'}
          </strong>
          <small>
            {i === 2
              ? item.games === 1
                ? 'game'
                : 'games'
              : i === 0
                ? '≥ ' + minimum + (detail ? ' pairs' : ' picks')
                : detail
                  ? 'of pairs'
                  : 'of picks'}
          </small>
        </div>
      </a>
    {/if}
  {/each}
</div>

<style>
  .highlights {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    background: linear-gradient(110deg, var(--surface-2), var(--surface));
  }
  .highlights > a,
  .highlights > div {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 18px 22px;
    color: var(--ink);
    border-right: 1px solid var(--line);
  }
  .highlights > a:last-child {
    border: 0;
  }
  a:hover {
    background: var(--hover);
    text-decoration: none;
  }
  small {
    font: 13px 'IBM Plex Sans';
    display: block;
    color: var(--ink-2);
  }
  b,
  strong {
    font-size: 21px;
    line-height: 1.4;
    letter-spacing: -0.5px;
    font-weight: 600;
  }
  strong,
  .score {
    font-family: 'IBM Plex Mono';
    color: var(--accent);
  }
  .score {
    margin-left: auto;
    text-align: right;
    font-size: 13px;
    white-space: nowrap;
  }
  .win {
    color: var(--win);
  }
  .loss {
    color: var(--loss);
  }
  i {
    display: block;
    margin-top: 7px;
    height: 6px;
    border-radius: 4px;
    background: linear-gradient(to right, var(--win) var(--pct), var(--loss) var(--pct));
  }
  @media (max-width: 940px) {
    .highlights {
      grid-template-columns: 1fr;
    }
    .highlights > a,
    .highlights > div {
      padding: 8px 14px;
      border-right: none;
      border-bottom: 1px solid var(--line);
    }
    b,
    strong {
      font-size: 17px;
    }
    small {
      font-size: 12px;
    }
    .highlights :global(img) {
      width: 36px;
      height: 36px;
    }
  }
</style>
