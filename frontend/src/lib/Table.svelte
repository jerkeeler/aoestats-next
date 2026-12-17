<script lang="ts">
  import { tick } from 'svelte';
  import { clock, mapQuery } from './ranked';
  import TableDisclosure from './TableDisclosure.svelte';
  import Crest from './Crest.svelte';
  import { displayName as label, titles, dimensions, band } from './filters';
  import type { Row } from './server/stats';
  let {
    rows,
    kind,
    base,
    query,
    cuts,
    detail,
    compact = false,
    collapsible = false,
    disclosureTitle = '',
  }: {
    rows: Row[];
    kind: string;
    base: string;
    query: string;
    cuts: number[];
    detail: string;
    compact?: boolean;
    collapsible?: boolean;
    disclosureTitle?: string;
  } = $props();
  let sort = $state(''),
    asc = $state(false),
    search = $state('');
  let minPicks = $state(0);
  let metric = $derived(sort || (kind === 'maps' || kind === 'players' ? 'games' : 'rate'));
  let neutral = $derived((kind === 'maps' || kind === 'duration') && !detail);
  let civs = $derived(!base && kind === 'civs' && rows[0]?.rank !== undefined);
  const movement = $derived(civs ? rows[0]?.movement : undefined);
  let team = $derived(
    !base &&
      !neutral &&
      (new URLSearchParams(query).get('mode')?.includes('team_') || rows.some((r) => r.picks !== r.games)),
  );
  let pairs = $derived(kind === 'opponent');
  const targetQuery = $derived(kind === 'maps' && !base ? mapQuery(query) : query);
  let columns = $derived([
    ['name', titles[kind]],
    ['games', 'Games'],
    ...(team ? [['picks', pairs ? 'Pairs' : 'Picks']] : []),
    ['share', kind === 'maps' ? 'Play rate' : pairs ? 'Pair share' : 'Pick rate'],
    ...(civs ? [['mean', 'Avg. length']] : []),
    ...(movement ? [['change', 'Rank Δ']] : []),
    ...(neutral
      ? []
      : [
          ['wins', 'Wins'],
          ['losses', 'Losses'],
          ['rate', 'Win rate'],
        ]),
  ]);
  function compare(a: Row, b: Row) {
    if (a.bucket !== b.bucket) return a.bucket - b.bucket;
    if (metric === 'change') {
      const left = a.movement?.change,
        right = b.movement?.change;
      if (left == null || right == null) return Number(left == null) - Number(right == null);
      return (asc ? 1 : -1) * (left - right);
    }
    if (metric === 'rate' && a.rank && b.rank) return (asc ? -1 : 1) * (a.rank - b.rank);
    if (metric === 'losses') return (asc ? 1 : -1) * (a.picks - a.wins - (b.picks - b.wins));
    const key = metric as keyof Row;
    return (
      (asc ? 1 : -1) *
      (key === 'name'
        ? a.name.localeCompare(b.name, undefined, { numeric: true })
        : Number(a[key]) - Number(b[key]))
    );
  }
  let maxShare = $derived(Math.max(1, ...rows.map((r) => r.share)));
  let sorted = $derived(
    rows
      .filter((r) => r.picks >= minPicks && label(r.name).toLowerCase().includes(search.toLowerCase()))
      .sort(compare),
  );
  let expanded = $state(false);
  let panel: HTMLElement;
  // Keep every requested Elo band visible when previewing the rankings.
  let ranked = $derived.by(() => {
    let rank = 0;
    return sorted.map((row, i) => {
      if (sorted[i - 1]?.bucket !== row.bucket) rank = 0;
      return { row, rank: ++rank };
    });
  });
  let canExpand = $derived(collapsible && ranked.some((item) => item.rank > 10));
  let shown = $derived(canExpand && !expanded ? ranked.filter((item) => item.rank <= 10) : ranked);
  async function toggle() {
    expanded = !expanded;
    await tick();
    if (!expanded && panel.getBoundingClientRect().top < 0) panel.scrollIntoView({ block: 'start' });
  }
</script>

<section class="panel ranking" class:collapsible bind:this={panel}>
  {#if disclosureTitle}
    <TableDisclosure title={disclosureTitle}>{@render content()}</TableDisclosure>
  {:else}
    {@render content()}
  {/if}
</section>

{#snippet content()}
  {#if !disclosureTitle || rows.length > 8}
    <div class="bar">
      {#if !disclosureTitle}<h2>
          {kind === 'civs' && !base && !detail ? 'Civilization rankings' : titles[kind]}
        </h2>{/if}
      {#if compact}<a href="{base}/{kind}{query}">View all →</a>
      {:else if rows.length > 8}
        {#if !neutral && !base}<select aria-label={'Minimum picks for ' + titles[kind]} bind:value={minPicks}>
            <option value={0}>All samples</option>{#each [10, 20, 50, 100, 500] as n}<option value={n}>
                {n}+ picks
              </option>{/each}
          </select>{/if}
        <input
          type="search"
          aria-label={'Search ' + titles[kind]}
          placeholder="Search…"
          bind:value={search}
        />{/if}
    </div>
  {/if}
  {#if team || movement}
    <div class="explain">
      {#if team}<span>
          {pairs
            ? 'Each opposing player pairing counts once.'
            : 'Wins and losses count player picks. A game can include several picks.'}
        </span>{/if}
      {#if movement}<span>Rank Δ · {movement.previous} → {movement.patch}</span>{/if}
    </div>
  {/if}
  <table id={collapsible ? 'civilization-rows' : undefined}>
    <thead>
      <tr>
        {#each columns as [key, title]}<th
            class:share={key === 'share'}
            class:optional={['wins', 'losses', 'picks', 'change', 'mean'].includes(key) ||
              (key === 'share' && !neutral)}
            class:record={key === 'wins' || key === 'losses'}
            aria-sort={metric === key ? (asc ? 'ascending' : 'descending') : 'none'}
          >
            <button
              onclick={() => {
                asc = key === metric ? !asc : key === 'name';
                sort = key;
              }}
            >
              {key === 'name' ? 'Name' : title}{metric === key ? (asc ? ' ↑' : ' ↓') : ''}
            </button>
          </th>{/each}
      </tr>
    </thead>
    <tbody>
      {#each shown as { row: r }, i}
        {#if cuts.length && shown[i - 1]?.row.bucket !== r.bucket}<tr>
            <th class="band" colspan={columns.length}>Elo {band(r.bucket, cuts)}</th>
          </tr>{/if}
        {#if !compact || i < 6}
          <tr>
            <td>
              <div class="entity">
                {#if r.rank}<span class="position" title="Win rate rank">{r.rank}</span>{/if}
                <Crest {kind} name={r.name} />
                {#if dimensions.includes(kind) || kind === 'opponent'}<a
                    href="{base}/{kind === 'opponent' ? 'civs' : kind}/{encodeURIComponent(
                      r.name,
                    )}{targetQuery}"
                  >
                    {label(r.name)}
                  </a>
                {:else}{label(r.name)}{/if}
              </div>
            </td>
            <td>{r.games.toLocaleString('en-US')}</td>
            {#if team}<td class="optional">{r.picks.toLocaleString('en-US')}</td>{/if}
            <td class="share" class:optional={!neutral}>
              <span class="distribution">
                <i style:width={(100 * r.share) / maxShare + '%'}></i>
              </span>{r.share.toFixed(2)}%
            </td>
            {#if civs}
              <td class="optional" title="Mean in-game duration per pick">
                {r.mean === undefined ? '—' : clock(r.mean)}
              </td>
            {/if}
            {#if movement}
              {@const delta = r.movement?.change}
              <td
                class="optional"
                class:up={delta != null && delta > 0}
                class:down={delta != null && delta < 0}
              >
                {delta == null ? '—' : delta === 0 ? '0' : (delta > 0 ? '↑ ' : '↓ ') + Math.abs(delta)}
              </td>
            {/if}
            {#if !neutral}<td class="optional record">{r.wins.toLocaleString('en-US')}</td><td
                class="optional record"
              >
                {(r.picks - r.wins).toLocaleString('en-US')}
              </td><td class="rate" class:loss={r.rate < 50}>
                <span class="track"><i style:width={Math.abs(50 - r.rate) + '%'}></i></span>{r.rate.toFixed(
                  1,
                )}%
              </td>{/if}
          </tr>
        {/if}
      {:else}<tr><td colspan={columns.length}>No results</td></tr>{/each}
    </tbody>
  </table>
  {#if canExpand}
    <button class="expand" aria-controls="civilization-rows" aria-expanded={expanded} onclick={toggle}>
      {#if expanded}Show top 10{cuts.length ? ' per band' : ''}
      {:else if cuts.length}Show all {sorted.length} results
      {:else}Show all {sorted.length} civilizations{/if}
      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none">
        <path d="m3 6 5 5 5-5" stroke="currentColor" stroke-width="1.6" />
      </svg>
    </button>
  {/if}
{/snippet}

<style>
  .explain {
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 6px 20px;
    color: var(--muted);
    padding: 0 18px 13px;
    font-size: 13px;
  }
  .explain span:last-child {
    margin-left: auto;
  }
  .explain span:only-child {
    margin-left: 0;
  }
  .up {
    color: var(--win);
  }
  .down {
    color: var(--loss);
  }
  @container (max-width:950px) {
    th,
    td {
      padding-inline: 7px;
    }
    .record {
      display: none;
    }
  }
  .collapsible {
    scroll-margin-top: 12px;
  }
  .collapsible td {
    padding-block: 5px;
    height: 42px;
  }
  .position {
    width: 2ch;
    flex: none;
    text-align: right;
    font: 12px 'IBM Plex Mono';
    color: var(--muted);
  }
  .expand {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 12px;
    background: var(--surface-2);
    border: 0;
    border-top: 1px solid var(--line);
    color: var(--accent);
    font-size: 14px;
    font-weight: 600;
  }
  .expand:hover {
    color: var(--accent-hover);
  }
  .expand[aria-expanded='true'] svg {
    transform: rotate(180deg);
  }
  @container (min-width:337px) and (max-width:655px) {
    .collapsible .share {
      display: table-cell;
    }
    .collapsible td,
    .collapsible th {
      padding-inline: 5px;
      font-size: 12px;
    }
    .collapsible .entity {
      gap: 4px;
    }
    .collapsible .entity :global(:is(img, svg)) {
      width: 24px;
      height: 24px;
    }
  }
</style>
