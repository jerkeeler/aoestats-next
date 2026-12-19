<script lang="ts">
  import { band, displayName } from './filters';
  import { tick, untrack } from 'svelte';
  import { goto } from '$app/navigation';
  import { byWinRate, mapQuery } from './ranked';
  import type { Pair, Row } from './server/stats';
  import Crest from './Crest.svelte';
  import {
    mapMatrix,
    opponentMatrix,
    teamMatrix,
    difference,
    synergyDirection,
    type Cell,
    type MapPick,
    type TeamRow,
  } from './matrix';
  import { interval } from './interval';
  import { combine } from './highlights';

  let {
    pairs = [],
    rows,
    maps = [],
    teams = [],
    query,
    cuts,
  }: {
    pairs?: Pair[];
    rows: Row[];
    maps?: MapPick[];
    teams?: TeamRow[];
    query: string;
    cuts: number[];
  } = $props();
  let limit = $state(0),
    detailed = $state(false),
    selected = $state(''),
    bucket = $state(-1);
  let mapView = $derived(maps.length > 0);
  let sizes = $derived([...new Set(teams.filter((r) => r.name !== r.partner).map((r) => r.size))].sort());
  let teamView = $derived(teams.length > 0);
  let id = $derived(mapView ? 'map-matrix' : teamView ? 'synergies' : 'matchups');
  let size = $state(0);
  let metric = $state(untrack(() => (teamView ? 'delta' : 'rate')));
  let delta = $derived(metric === 'delta');
  let sortMap = $state('');
  let allMaps = $state(false);
  let bandOptions = $derived.by(() => {
    const samples = teamView
      ? teams.filter((r) => r.size === (size || sizes[0]) && r.name !== r.partner)
      : rows;
    return [...new Set(samples.map((r) => r.bucket))].sort((a, b) => a - b);
  });
  let mapNames = $derived(
    mapView
      ? combine(rows.filter((r) => bucket === -1 || r.bucket === bucket))
          .sort((a, b) => b.games - a.games || a.name.localeCompare(b.name))
          .map((r) => r.name)
      : [],
  );
  let content = $derived.by(() => {
    if (mapView) return mapMatrix(maps, bucket);
    if (teamView) return teamMatrix(teams, size || sizes[0], bucket, delta ? 'synergy' : 'rate');
    return { names: byWinRate(rows, bucket).map((r) => r.name), cells: opponentMatrix(pairs, bucket) };
  });
  let matrix = $derived(content.cells);
  let names = $derived.by(() => {
    if (!sortMap) return content.names;
    const score = (name: string) => measure(matrix.get(name + '/' + sortMap)) ?? -Infinity;
    return [...content.names].sort((a, b) => score(b) - score(a));
  });
  let limitLabel = $derived(sortMap ? '' : teamView && delta ? ' by synergy' : ' by win rate');
  let relation = $derived(mapView ? 'on' : teamView ? 'with' : 'vs');
  let unit = $derived(mapView ? 'picks' : teamView ? 'teams' : 'pairings');
  let title = $derived(mapView ? 'Civilizations by map' : teamView ? 'Team synergies' : 'Head-to-head');
  function measure(cell?: Cell) {
    if (!cell) return;
    if (delta) return cell.baseline === undefined ? undefined : cell.rate - cell.baseline;
    return metric === 'share' ? cell.share : cell.rate;
  }
  function format(value: number, digits = 1) {
    if (delta) return (Number(value.toFixed(digits)) > 0 ? '+' : '') + value.toFixed(digits) + ' pp';
    return value.toFixed(digits) + '%';
  }
  function reading(cell: Cell, missing: string) {
    const value = measure(cell);
    if (value === undefined) return missing;
    return delta ? difference(cell) : format(value);
  }
  function civLink(name: string, map: string) {
    const params = new URLSearchParams(query);
    if (mapView) params.set('map', map);
    return '/civs/' + encodeURIComponent(name) + '?' + params;
  }
  let visible = $derived.by(() => {
    if (!limit) return names;
    // Keep a focused civ in the grid without changing the order.
    if (names.indexOf(selected) >= limit) return [...names.slice(0, limit - 1), selected];
    return names.slice(0, limit);
  });
  // Teammates share a result, so put the highest ranks at the top and right.
  let columns = $derived(
    mapView ? (allMaps ? mapNames : mapNames.slice(0, 10)) : teamView ? [...visible].reverse() : visible,
  );
  let fitted = $derived(!mapView && !limit && !detailed && visible.length > 10);
  function initialColumn(row: number) {
    if (mapView) return Math.max(0, columns.indexOf(sortMap));
    return columns.length > 1 && visible[row] === columns[0] ? 1 : 0;
  }
  let x = $state(untrack(() => initialColumn(0))),
    y = $state(0);
  let grid: HTMLDivElement;
  let a = $derived(visible[y]),
    b = $derived(columns[x] ?? columns[0]);
  let current = $derived(matrix.get(a + '/' + b));
  let tip = $state<{ left: number; top: number; above: boolean } | null>(null);
  let anchor: HTMLButtonElement | undefined;
  function hide() {
    anchor = undefined;
    tip = null;
  }
  function inspect(target: HTMLButtonElement, i: number, j: number) {
    if (target === anchor) return;
    anchor = target;
    x = j;
    y = i;
    const rect = target.getBoundingClientRect();
    const above = rect.top > (mapView || teamView ? 215 : 155);
    tip = {
      left: Math.max(8, Math.min(innerWidth - 272, rect.left + rect.width / 2 - 132)),
      top: above ? rect.top - 10 : rect.bottom + 10,
      above,
    };
  }
  async function reset() {
    hide();
    await tick();
    y = Math.max(0, visible.indexOf(selected));
    x = initialColumn(y);
    grid.scrollTo(0, 0);
    if ((y || sortMap) && !fitted)
      grid.querySelector(`[data-pos="${y}-${x}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }
  function move(e: KeyboardEvent, i: number, j: number) {
    const d = (
      { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] } as Record<
        string,
        number[]
      >
    )[e.key];
    if (!d) return;
    e.preventDefault();
    grid.querySelector<HTMLButtonElement>(`[data-pos="${i + d[0]}-${j + d[1]}"]`)?.focus();
  }
</script>

<svelte:window
  onkeydown={(e) => {
    if (e.key === 'Escape') hide();
  }}
  onresize={hide}
  onscroll={hide}
  onblur={hide}
  onpointerdown={(e) => {
    if (!grid.contains(e.target as Node)) hide();
  }}
/>
<section class="panel heat" {id} aria-label={title}>
  <div class="bar">
    <div>
      <h2>{title}</h2>
      {#if mapView}
        <p>
          {metric === 'share'
            ? 'Share of all picks on each map'
            : delta
              ? 'Win rate compared with this civ across selected maps'
              : 'Win rate on each map'} · Select a map heading to sort
        </p>
      {:else if teamView}
        <p>
          {#if delta}
            Synergy is the win rate together minus the expected win rate.
            <a href="/faq#synergy">How it works ↗</a>
          {:else}
            Win rate together
          {/if}
        </p>
        <p>
          Sorted by {delta
            ? 'positive minus negative pairings, excluding faded cells'
            : 'overall win rate for this team size'} · Highest at the top and right
        </p>
      {:else}
        <p>Row win rate against each opponent · Highest overall win rates first</p>
      {/if}
    </div>
    <div class="tools">
      {#if teamView}
        <select
          aria-label="Team size"
          value={size || sizes[0]}
          onchange={(e) => {
            size = Number(e.currentTarget.value);
            bucket = -1;
            reset();
          }}
        >
          {#each sizes as n}<option value={n}>{n}v{n}</option>{/each}
        </select>
      {/if}
      {#if mapView || teamView}
        <select aria-label="Heatmap statistic" bind:value={metric} onchange={reset}>
          <option value="rate">Win rate</option>
          {#if mapView}<option value="share">Pick rate</option>{/if}
          <option value="delta">{mapView ? 'Win rate vs. overall' : 'Synergy'}</option>
        </select>
      {/if}
      {#if mapNames.length > 10}
        <button
          type="button"
          class="zoom"
          onclick={() => {
            allMaps = !allMaps;
            sortMap = '';
            reset();
          }}
        >
          {allMaps ? 'Top 10 maps' : 'All maps'}
        </button>
      {/if}
      {#if cuts.length}<select
          aria-label={teamView ? 'Team Elo' : 'Matchup Elo'}
          bind:value={bucket}
          onchange={() => {
            sortMap = '';
            reset();
          }}
        >
          <option value={-1}> All Elo bands </option>{#each bandOptions as k}<option value={k}>
              {band(k, cuts)}
            </option>{/each}
        </select>{/if}
      {#if !mapView && !limit && visible.length > 10}
        <button
          type="button"
          class="zoom"
          aria-pressed={detailed}
          onclick={() => {
            detailed = !detailed;
            reset();
          }}
        >
          {detailed ? 'Fit matrix' : 'Show percentages'}
        </button>
      {/if}
      <select aria-label="Focus civilization" bind:value={selected} onchange={reset}>
        <option value="">Focus a civilization</option>{#each [...names].sort() as name}<option value={name}>
            {displayName(name)}
          </option>{/each}
      </select>
      <select aria-label="Matrix size" bind:value={limit} onchange={reset}>
        <option value={10}>Top 10{limitLabel}</option>
        <option value={20}>Top 20{limitLabel}</option>
        <option value={0}> All civilizations </option>
      </select>
    </div>
  </div>
  <div class="scale">
    {#if a && b}
      <div class="duel">
        <a href={civLink(a, b)}><Crest name={a} size={24} />{displayName(a)}</a>
        <small>{relation}</small>
        <a href="/{mapView ? 'maps' : 'civs'}/{encodeURIComponent(b)}{mapView ? mapQuery(query) : query}">
          <Crest name={b} kind={mapView ? 'maps' : 'civs'} size={24} />{displayName(b)}
        </a>
        <small class:synergy={teamView && delta}>
          {#if current}
            <strong>{reading(current, '—')}</strong>
            {current.w}W · {current.n - current.w}L
          {:else}No data{/if}
        </small>
      </div>
    {/if}
    <small>
      {delta ? '−10 pp' : metric === 'share' ? '0%' : '25%'} <i class:share={metric === 'share'}></i>
      {delta ? '+10 pp' : metric === 'share' ? '10%' : '75%'}
      <span>Faded below 20 {unit}{teamView ? ' together or apart' : ''}</span>
      {#if teamView && delta}<span>Neutral when the 95% interval includes zero</span>{/if}
    </small>
  </div>
  <div
    class="matrix"
    class:maps={mapView}
    onscroll={hide}
    class:fitted
    style:--count={visible.length}
    bind:this={grid}
  >
    <table aria-label={mapView || teamView ? title : 'Civilization head-to-head win rates'}>
      <thead>
        <tr>
          <th>{fitted ? visible.length + ' civs' : 'Playing as'}</th>{#each columns as n, j}<th
              class:lit={j === x}
            >
              {#if mapView}
                <button
                  type="button"
                  class="map-sort"
                  aria-label={displayName(n)}
                  aria-pressed={sortMap === n}
                  onclick={() => {
                    sortMap = sortMap === n ? '' : n;
                    reset();
                  }}
                >
                  <Crest name={n} kind="maps" />{displayName(n)}{sortMap === n ? ' ↓' : ''}
                </button>
              {:else}
                <a href="/civs/{encodeURIComponent(n)}{query}" aria-label={displayName(n)}>
                  <Crest name={n} />
                </a>
              {/if}
            </th>{/each}
        </tr>
      </thead>
      <tbody>
        {#each visible as name, i}
          <tr>
            <th class:lit={i === y}>
              <a aria-label={displayName(name)} href="/civs/{encodeURIComponent(name)}{query}">
                <Crest {name} size={28} /><span>{displayName(name)}</span>
              </a>
            </th>
            {#each columns as opp, j}
              {@const cell = matrix.get(name + '/' + opp)}
              {@const value = measure(cell)}
              {@const neutral = teamView && delta && cell && !synergyDirection(cell)}
              {@const offset = (value ?? 0) - (metric === 'rate' ? 50 : 0)}
              <td>
                <button
                  tabindex={i === y && j === x ? 0 : -1}
                  data-pos="{i}-{j}"
                  class:active={i === y && j === x}
                  class:empty={value === undefined}
                  class:faded={cell?.thin}
                  style:--color={metric === 'share'
                    ? 'var(--accent)'
                    : offset >= 0
                      ? 'var(--win)'
                      : 'var(--loss)'}
                  style:--amount={value === undefined || neutral
                    ? 0
                    : Math.min(1, Math.abs(offset) / (metric === 'rate' ? 25 : 10))}
                  aria-label="{displayName(name)} {relation} {displayName(opp)}, {cell
                    ? reading(cell, 'No baseline') + ', ' + cell.n + ' ' + unit
                    : 'no data'}"
                  onkeydown={(e) => move(e, i, j)}
                  aria-describedby={tip && i === y && j === x ? id + '-tooltip' : undefined}
                  onclick={(e) => {
                    if (
                      mapView &&
                      cell &&
                      (e.detail === 0 || (e instanceof PointerEvent && e.pointerType === 'mouse'))
                    ) {
                      goto(civLink(name, opp));
                      return;
                    }
                    inspect(e.currentTarget, i, j);
                  }}
                  onfocus={(e) => inspect(e.currentTarget, i, j)}
                  onblur={hide}
                  onmousemove={(e) => inspect(e.currentTarget, i, j)}
                  onpointerleave={(e) => {
                    if (e.pointerType === 'mouse' && e.currentTarget === anchor) hide();
                  }}
                >
                  {#if !fitted}{#if value !== undefined}{format(
                        value,
                        metric === 'rate' ? 0 : 1,
                      )}{:else}<span>–</span>{/if}{/if}
                </button>
              </td>
            {/each}
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
  {#if tip && a && b}
    <div
      class="tooltip"
      id="{id}-tooltip"
      role="tooltip"
      class:above={tip.above}
      style:left={tip.left + 'px'}
      style:top={tip.top + 'px'}
    >
      <div class="side">
        <Crest name={a} size={25} />{displayName(a)}
        {#if current}<strong>{current.rate.toFixed(1)}%</strong>{/if}
      </div>
      <div class="side">
        {#if teamView || mapView}<small>{relation}</small>{/if}
        <Crest name={b} kind={mapView ? 'maps' : 'civs'} size={25} />{displayName(b)}
        {#if current && !mapView && !teamView}<strong>
            {((100 * (current.n - current.w)) / current.n).toFixed(1)}%
          </strong>{/if}
      </div>
      {#if current}
        <div class="split"><span style:width={(100 * current.w) / current.n + '%'}></span></div>
        <small>
          {current.w}W · {current.n - current.w}L
          <span>{current.n.toLocaleString('en-US')} {current.n === 1 ? unit.slice(0, -1) : unit}</span>
        </small>
        {#if mapView}
          {@const ci = interval(current.w, current.n)}
          <small>Pick rate {current.share?.toFixed(1)}% <span>vs. overall {difference(current)}</span></small>
          <small>Win rate 95% CI · {ci[0].toFixed(1)}–{ci[1].toFixed(1)}%</small>
        {:else if teamView}
          <small>
            Expected {current.baseline === undefined ? '—' : current.baseline.toFixed(1) + '%'}
          </small>
          <small>Synergy <span>{difference(current)}</span></small>
        {/if}
      {:else}<small>No {unit} for these filters</small>{/if}
    </div>
  {/if}
</section>

<style>
  .heat {
    padding: 0 20px 20px;
    scroll-margin-top: 16px;
  }
  .bar {
    padding: 18px 0 12px;
    flex-wrap: wrap;
  }
  p {
    margin: 4px 0 0;
    color: var(--muted);
    font-size: 13px;
  }
  .tools,
  .scale,
  .duel,
  small,
  a {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .scale {
    justify-content: space-between;
    margin-bottom: 10px;
    min-height: 32px;
  }
  .duel {
    font-weight: 500;
    font-size: 14px;
  }
  .duel a {
    white-space: nowrap;
    gap: 5px;
  }
  strong {
    color: var(--accent);
    font-size: 14px;
    margin-left: 5px;
  }
  small {
    color: var(--ink-2);
    font: 12px 'IBM Plex Sans';
  }
  i {
    width: 88px;
    height: 8px;
    background: linear-gradient(90deg, var(--loss), var(--hm-neutral), var(--win));
    border-radius: 3px;
  }
  p a {
    display: inline;
    color: var(--accent);
  }
  .map-sort {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 3px;
    width: 100%;
    min-width: 85px;
    max-width: 150px;
    margin: auto;
    padding: 6px;
    font-size: 12px;
    white-space: normal;
    line-height: 1.2;
  }
  .map-sort[aria-pressed='true'] {
    color: var(--accent);
  }
  i.share {
    background: linear-gradient(90deg, var(--hm-neutral), var(--accent));
  }
  .matrix.maps {
    scroll-padding-top: 90px;
  }
  .matrix {
    overflow: auto;
    max-height: 630px;
    scroll-padding: 56px 0 0 155px;
  }
  table {
    border-spacing: 3px;
    border-collapse: separate;
  }
  th,
  td {
    border: none;
    padding: 0;
    height: auto;
    text-align: center;
    background: var(--surface);
  }
  th {
    position: sticky;
    z-index: 1;
    top: 0;
    font: 500 14px 'IBM Plex Sans';
    color: var(--ink-2);
  }
  th:first-child {
    left: 0;
    text-align: left;
    min-width: 150px;
  }
  thead th {
    height: 44px;
    box-shadow: 0 0 0 3px var(--surface);
  }
  thead th:first-child {
    z-index: 2;
    font-size: 12px;
  }
  tbody th {
    top: auto;
    box-shadow: 0 0 0 3px var(--surface);
  }
  a {
    color: inherit;
    justify-content: center;
    flex-wrap: nowrap;
  }
  tbody a {
    justify-content: start;
  }
  .lit {
    color: var(--accent);
  }
  td button {
    border: 0;
    border-radius: 4px;
    width: 100%;
    min-width: 56px;
    height: 38px;
    font: 500 13px 'IBM Plex Mono';
    color: var(--hm-text);
    background: color-mix(in srgb, var(--color) calc(var(--amount) * var(--hm-ramp)), var(--hm-neutral));
  }
  button span {
    color: var(--muted);
  }
  .faded {
    opacity: 0.65;
  }
  .active,
  button:focus-visible {
    outline: 2px solid var(--ink);
    outline-offset: -2px;
    opacity: 1;
  }
  @media (max-width: 760px) {
    .heat {
      padding: 0 12px 12px;
    }
    tbody span,
    thead th:first-child {
      font-size: 0;
    }
    th:first-child {
      min-width: 34px;
    }
    tbody a {
      gap: 0;
      justify-content: center;
    }
    .matrix {
      scroll-padding-left: 42px;
    }
    .tools {
      width: 100%;
      display: grid;
      grid-template-columns: 1fr 1fr;
    }
    select {
      font-size: 12px;
      min-width: 0;
      padding: 4px;
    }
    .duel {
      font-size: 12px;
      gap: 4px;
    }
    .duel .synergy {
      flex-basis: 100%;
    }
    .duel strong {
      margin-left: 0;
      font-size: 12px;
    }
    td button {
      height: 36px;
      min-width: 47px;
      font-size: 12px;
    }
  }
  .zoom {
    border: 1px solid var(--axis);
    border-radius: 6px;
    background: var(--surface-2);
    color: var(--accent);
    font-size: 13px;
    height: 36px;
    padding: 0 10px;
  }
  .zoom:hover {
    border-color: var(--accent);
  }
  .fitted {
    container-type: inline-size;
    max-height: none;
    overflow: clip;
    scroll-padding: 0;
  }
  .fitted table {
    table-layout: fixed;
    border-spacing: 1px;
    --cell: min(30px, calc(68svh / var(--count)), calc(110cqw / var(--count)));
  }
  .fitted th {
    position: static;
    box-shadow: none;
    min-width: 0;
    height: var(--cell);
    font-size: clamp(9px, var(--cell), 12px);
  }
  .fitted th:first-child {
    width: 116px;
  }
  .fitted thead th {
    height: 24px;
  }
  .fitted a {
    height: var(--cell);
    gap: 4px;
    white-space: nowrap;
    overflow: hidden;
  }
  .fitted thead a {
    height: 22px;
  }
  .fitted a :global(:is(img, svg)) {
    width: var(--cell);
    height: var(--cell);
    filter: none;
  }
  .fitted thead a :global(:is(img, svg)) {
    width: min(100%, 20px);
    height: 20px;
  }
  .fitted td button {
    padding: 0;
    display: block;
    min-width: 0;
    height: var(--cell);
    border-radius: 1px;
    --hm-ramp: 82%;
  }
  .fitted td button.empty {
    background: var(--bg);
  }
  .fitted .lit {
    background: var(--surface-2);
  }
  .fitted .active {
    outline-offset: -1px;
  }
  @media (max-width: 760px) {
    .zoom {
      grid-column: 1/-1;
      order: 1;
    }
    .fitted table {
      --cell: min(28px, calc(100cqw / var(--count)));
      border-spacing: 0;
    }
    .fitted th:first-child {
      width: 20px;
      font-size: 0;
    }
    .fitted thead th:first-child {
      font-size: 0;
    }
    .fitted th a {
      visibility: hidden;
    }
    .fitted th.lit a {
      visibility: visible;
      overflow: visible;
      justify-content: center;
    }
    .fitted th.lit a :global(:is(img, svg)) {
      width: 18px;
      height: 18px;
    }
    .fitted th.lit span {
      display: none;
    }
    .fitted tr:has(.lit) td button:not(.active) {
      filter: brightness(1.25);
    }
    .fitted td button.active {
      position: relative;
      z-index: 1;
      outline-width: 2px;
    }
    .fitted td button {
      border-radius: 0;
      box-shadow: inset 0 0 0 0.35px var(--surface);
    }
  }
  .tooltip {
    position: fixed;
    z-index: 30;
    width: min(264px, calc(100vw - 16px));
    background: var(--surface);
    border: 1px solid var(--axis);
    border-radius: 10px;
    box-shadow: var(--shadow-pop);
    pointer-events: none;
    padding: 12px 14px;
    display: grid;
    gap: 7px;
  }
  .above {
    transform: translateY(-100%);
  }
  .side {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 14px;
    font-weight: 500;
    overflow-wrap: anywhere;
  }
  .side strong {
    margin-left: auto;
    font: 600 14px 'IBM Plex Mono';
    color: var(--win);
  }
  .side + .side strong {
    color: var(--loss);
  }
  .split {
    height: 5px;
    border-radius: 4px;
    overflow: hidden;
    background: var(--loss);
  }
  .split span {
    display: block;
    height: 100%;
    background: var(--win);
  }
  .tooltip small {
    justify-content: space-between;
    font: 12px 'IBM Plex Mono';
  }
</style>
