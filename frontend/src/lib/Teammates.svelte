<script lang="ts">
  import { band, displayName } from './filters';
  import { difference, synergyDirection, teamMatrix, type TeamRow } from './matrix';
  import TableExpansion, { previewSize } from './TableExpansion.svelte';
  import Crest from './Crest.svelte';

  let { teams, detail, query, cuts }: { teams: TeamRow[]; detail: string; query: string; cuts: number[] } =
    $props();
  let pairs = $derived(teams.filter((row) => row.name !== row.partner));
  let sizes = $derived([...new Set(pairs.map((row) => row.size))].sort());
  let size = $state(0),
    bucket = $state(-1),
    minimum = $state(0);
  let selected = $derived(size || sizes[0]);
  let bands = $derived(
    [...new Set(pairs.filter((row) => row.size === selected).map((row) => row.bucket))].sort((a, b) => a - b),
  );
  const columns = [
    ['name', 'Teammate'],
    ['teams', 'Teams'],
    ['rate', 'Together'],
    ['baseline', 'Expected'],
    ['synergy', 'Synergy'],
  ] as const;
  type Metric = (typeof columns)[number][0];
  let metric = $state<Metric>('teams');
  let ascending = $state(false);
  function sort(key: Metric) {
    ascending = metric === key ? !ascending : key === 'name';
    metric = key;
  }
  let sorted = $derived.by(() => {
    const { cells, names } = teamMatrix(teams, selected, bucket);
    const rows = names.flatMap((name) => {
      const cell = cells.get(detail + '/' + name);
      if (!cell || cell.n < minimum) return [];
      const synergy = cell.baseline === undefined ? undefined : cell.rate - cell.baseline;
      return [{ name, cell, teams: cell.n, rate: cell.rate, baseline: cell.baseline, synergy }];
    });
    return rows.sort((a, b) => {
      const left = a[metric],
        right = b[metric];
      // Keep missing baselines below measured values in either direction.
      if ((left === undefined) !== (right === undefined)) return left === undefined ? 1 : -1;
      const order =
        metric === 'name'
          ? displayName(a.name).localeCompare(displayName(b.name))
          : Number(left) - Number(right);
      return (ascending ? order : -order) || b.teams - a.teams || a.name.localeCompare(b.name);
    });
  });
  let expanded = $state(false);
  let shown = $derived(expanded ? sorted : sorted.slice(0, previewSize));
</script>

{#if pairs.length}
  <section class="panel" id="synergies">
    <div class="bar">
      <div>
        <h2>Team synergies</h2>
        <p>
          Synergy compares the win rate with {displayName(detail)} to the expected win rate. ± shows the approximate
          95% margin.
          <a href="/faq#synergy">How it works ↗</a>
        </p>
      </div>
      <div class="tools">
        <select
          aria-label="Team size"
          value={selected}
          onchange={(e) => {
            size = Number(e.currentTarget.value);
            bucket = -1;
          }}
        >
          {#each sizes as n}<option value={n}>{n}v{n}</option>{/each}
        </select>
        {#if cuts.length}
          <select aria-label="Teammate Elo" bind:value={bucket}>
            <option value={-1}>All Elo bands</option>
            {#each bands as k}<option value={k}>{band(k, cuts)}</option>{/each}
          </select>
        {/if}
        <select aria-label="Minimum teams" bind:value={minimum}>
          <option value={0}>All samples</option>
          {#each [20, 50, 100, 500] as n}<option value={n}>{n}+ teams</option>{/each}
        </select>
      </div>
    </div>
    <div class="scroll">
      <table id="teammate-rows" aria-label="Teammates">
        <thead>
          <tr>
            {#each columns as [key, title]}
              <th aria-sort={metric === key ? (ascending ? 'ascending' : 'descending') : undefined}>
                <button onclick={() => sort(key)}>
                  {title}{metric === key ? (ascending ? ' ↑' : ' ↓') : ''}
                </button>
              </th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#each shown as { name, cell }}
            {@const direction = synergyDirection(cell)}
            <tr>
              <td>
                <a class="entity" href="/civs/{encodeURIComponent(name)}{query}">
                  <Crest {name} size={28} />{displayName(name)}
                </a>
              </td>
              <td title="{cell.w}W · {cell.n - cell.w}L">
                {cell.n.toLocaleString('en-US')}{cell.thin ? '*' : ''}
              </td>
              <td>{cell.rate.toFixed(1)}%</td>
              <td>{cell.baseline === undefined ? '—' : cell.baseline.toFixed(1) + '%'}</td>
              <td class:win={direction > 0} class:loss={direction < 0}>
                {difference(cell)}
              </td>
            </tr>
          {:else}
            <tr><td colspan="5">No teammates meet this minimum.</td></tr>
          {/each}
        </tbody>
      </table>
    </div>
    {#if shown.some((r) => r.cell.thin)}<p class="note">
        * Fewer than 20 teams together or for either civ apart.
      </p>{/if}
    {#if sorted.length > previewSize}
      <TableExpansion bind:expanded controls="teammate-rows" count={sorted.length} label="teammates" />
    {/if}
  </section>
{/if}

<style>
  .scroll {
    overflow-x: auto;
  }
  .bar,
  .tools {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  p {
    font-size: 13px;
    color: var(--muted);
    margin: 4px 0 0;
  }
  p a {
    color: var(--accent);
  }
  .note {
    padding: 10px 16px;
  }
  .win {
    color: var(--win);
  }
  .loss {
    color: var(--loss);
  }
  td:not(:first-child) {
    font-family: 'IBM Plex Mono';
    white-space: nowrap;
  }
  @media (max-width: 650px) {
    th,
    td {
      padding: 5px 3px;
      font-size: 11px;
    }
    td:last-child {
      width: 10ch;
      white-space: normal;
      text-wrap: balance;
    }
    .entity {
      font-size: 12px;
      gap: 3px;
      white-space: nowrap;
    }
    .entity :global(:is(img, svg)) {
      width: 19px;
      height: 19px;
    }
    select {
      font-size: 12px;
      padding: 4px;
    }
  }
</style>
