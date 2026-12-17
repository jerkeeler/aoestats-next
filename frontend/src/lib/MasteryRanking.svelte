<script lang="ts">
  import Crest from './Crest.svelte';
  import TableExpansion, { previewSize } from './TableExpansion.svelte';
  import { displayName } from './filters';
  import { spreadCrests } from './insightSeries';
  import {
    gapInterval,
    masteryScale,
    priorGames,
    sortedComparisons,
    type Comparison,
    type Metric,
  } from './mastery';

  let { rows, query }: { rows: Comparison[]; query: string } = $props();
  const columns: [Metric, string][] = [
    ['name', 'Civilization'],
    ['first', 'First observed WR'],
    ['returning', priorGames[1] + ' WR'],
    ['regular', priorGames[2] + ' WR'],
    ['veteran', priorGames[3] + ' WR'],
    ['returningGap', '1–20 gap'],
    ['regularGap', '21–50 gap'],
    ['specialistShare', 'Specialist share'],
    ['share', '1–20 share'],
    ['games', '1–20 games'],
    ['players', '1–20 players'],
  ];
  const gap = (n: number) => (n >= 0.05 ? '+' : '') + (Math.abs(n) < 0.05 ? 0 : n).toFixed(1) + ' pp';
  let tip = $state<{ x: number; y: number; text: string; id: string } | null>(null);
  function explain(target: HTMLButtonElement, id: string, text: string) {
    const rect = target.getBoundingClientRect();
    tip = {
      x: Math.min(innerWidth - 122, Math.max(122, rect.left + rect.width / 2)),
      y: rect.top > 64 ? rect.top - 48 : rect.bottom + 6,
      id,
      text,
    };
  }

  let metric = $state<Metric>('returningGap');
  let ascending = $state(false);
  let expanded = $state(false);
  let sorted = $derived(sortedComparisons(rows, metric, ascending));
  let shown = $derived(expanded ? sorted : sorted.slice(0, previewSize));
  let choice = $state('');
  let hover = $state('');
  let spread = $state(true);
  let names = $derived(sortedComparisons(rows, 'name', true));
  let selected = $derived(rows.find((r) => r.name === (choice || hover)) ?? sorted[0]);
  let width = $state(0),
    height = $state(0);
  let showTrails = $state(true);
  let focused = $derived(choice || hover);
  let hasTrails = $derived(rows.some((row) => row.regular !== null));
  let scale = $derived(masteryScale(rows));
  const y = (rate: number) => 100 - scale.position(rate);
  let locations = $derived(
    spreadCrests(
      names.map((row) => ({
        row,
        x: scale.position(row.first),
        y: y(row.returning),
      })),
      50,
      50,
      spread ? width : 0,
      height,
    ),
  );

  function sort(key: Metric) {
    ascending = metric === key ? !ascending : key === 'name';
    metric = key;
  }
</script>

<svelte:window
  onscroll={() => (tip = null)}
  onresize={() => (tip = null)}
  onkeydown={(e) => {
    if (e.key === 'Escape') tip = null;
  }}
/>
{#snippet gapValue(id: string, value: number, margin: number | null)}
  {@const ci = gapInterval(value, margin)}
  {@const text = ci ? '95% CI ' + gap(ci.low) + ' to ' + gap(ci.high) : 'Interval unavailable'}
  <button
    class="gap"
    class:positive={ci?.positive}
    class:negative={ci?.negative}
    aria-describedby={tip?.id === id ? 'gap-tip' : undefined}
    onpointerenter={(e) => {
      if (e.pointerType !== 'touch') explain(e.currentTarget, id, text);
    }}
    onpointerleave={(e) => {
      if (e.pointerType !== 'touch' && tip?.id === id) tip = null;
    }}
    onfocus={(e) => explain(e.currentTarget, id, text)}
    onblur={() => {
      if (tip?.id === id) tip = null;
    }}
    onclick={(e) => explain(e.currentTarget, id, text)}
  >
    {gap(value)}
  </button>
{/snippet}
{#if tip}
  <div id="gap-tip" role="tooltip" style:left={tip.x + 'px'} style:top={tip.y + 'px'}>{tip.text}</div>
{/if}

<div class="compare">
  <div class="chart">
    <div class="axis">
      <span>Win rate ↑</span>
      {#if hasTrails}
        <label class="check"><input type="checkbox" bind:checked={showTrails} />Show mastery trails</label>
      {/if}
      <label class="check"><input type="checkbox" bind:checked={spread} />Spread mastery crests</label>
    </div>
    <div class="plot" class:focused={!!focused} bind:clientWidth={width} bind:clientHeight={height}>
      {#each scale.ticks as tick}
        <div class="horizontal" class:mid={tick === 50} style:bottom={scale.position(tick) + '%'}>
          <span>{tick}%</span>
        </div>
        <div class="vertical" class:mid={tick === 50} style:left={scale.position(tick) + '%'}>
          <span>{tick}%</span>
        </div>
      {/each}
      <svg aria-hidden="true" width="100%" height="100%">
        <line x1="0%" y1="100%" x2="100%" y2="0%" stroke="var(--control)" stroke-dasharray="5 4" />
      </svg>
      <svg class="anchors" aria-hidden="true" width="100%" height="100%">
        {#each locations as { x, y, cx, cy, row }}
          {#if (cx !== x || cy !== y) && (!focused || focused === row.name)}
            <g class:highlight={row.name === selected.name}>
              <line stroke-dasharray="2 2" x1={x + '%'} x2={cx + '%'} y1={y + '%'} y2={cy + '%'} />
              <circle cx={x + '%'} cy={y + '%'} r={focused ? 3.5 : 2.2} />
            </g>
          {/if}
        {/each}
      </svg>
      {#each locations as { row, cx, cy } (row.name)}
        <button
          class="mark"
          class:active={selected.name === row.name}
          style:left={cx + '%'}
          style:top={cy + '%'}
          aria-label={displayName(row.name) +
            ', first ' +
            row.first.toFixed(1) +
            '%, 1–20 ' +
            row.returning.toFixed(1) +
            '%'}
          aria-pressed={choice === row.name}
          onmouseenter={() => (hover = row.name)}
          onmouseleave={() => (hover = '')}
          onfocus={() => (hover = row.name)}
          onblur={() => (hover = '')}
          onclick={() => (choice = choice === row.name ? '' : row.name)}
        >
          <Crest name={row.name} size={26} />
        </button>
      {/each}
      {#if showTrails && hasTrails}
        <svg class="trails" aria-hidden="true" width="100%" height="100%">
          {#each locations as { row, x, y: start }}
            {#if row.regular !== null && (!focused || focused === row.name)}
              {@const end = y(row.regular) + '%'}
              <line x1={x + '%'} x2={x + '%'} y1={start + '%'} y2={end} />
              <rect x={x + '%'} y={end} width="9" height="9" />
            {/if}
          {/each}
        </svg>
      {/if}
    </div>
    <div class="xlabel">First observed game win rate →</div>
    <div class="key">
      <span>1–20 crest · Dot marks exact rate</span>
      {#if showTrails && hasTrails}
        <span><b>◆</b> 21–50</span>
      {/if}
      <span>Dashed diagonal = equal win rates</span>
    </div>
  </div>
  <aside>
    <div class="picker">
      <Crest name={selected.name} size={38} />
      <select
        aria-label="Mastery civilization"
        value={selected.name}
        onchange={(e) => {
          choice = e.currentTarget.value;
          hover = '';
        }}
      >
        {#each names as row}<option value={row.name}>{displayName(row.name)}</option>{/each}
      </select>
    </div>
    <dl aria-live="polite">
      <div>
        <dt>First observed</dt>
        <dd>{selected.first.toFixed(1)}%</dd>
      </div>
      <div>
        <dt>1–20 prior games</dt>
        <dd>{selected.returning.toFixed(1)}%</dd>
      </div>
      {#if selected.regular !== null}
        <div>
          <dt><b>◆</b> 21–50 prior games</dt>
          <dd>{selected.regular.toFixed(1)}%</dd>
        </div>
      {/if}
      <div>
        <dt>1–20 vs. first</dt>
        <dd>{@render gapValue('early', selected.returningGap, selected.returningMargin)}</dd>
      </div>
      {#if selected.regularGap !== null}
        <div>
          <dt>21–50 vs. first</dt>
          <dd>{@render gapValue('later', selected.regularGap, selected.regularMargin)}</dd>
        </div>
      {/if}
    </dl>
    <p>
      <a href="/faq#specialist">Specialist share</a>
      {#if selected.specialistShare !== null}
        <strong>{selected.specialistShare.toFixed(1)}%</strong>
      {:else}
        — insufficient history
      {/if}
      <br />We could classify {selected.coverage.toFixed(1)}% of {displayName(selected.name)} picks.
    </p>
    <a href="/civs/{encodeURIComponent(selected.name)}{query}#mastery">
      {displayName(selected.name)} curve →
    </a>
  </aside>
</div>
<div class="heading">
  <h3>Mastery leaderboard</h3>
  <span>
    {rows.length} civilizations · Gaps vs. first observed WR · Hover or tap a gap for its 95% interval
  </span>
</div>
<div class="scroll" onscroll={() => (tip = null)}>
  <table id="mastery-rows" aria-label="Mastery leaderboard">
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
      {#each shown as row (row.name)}
        <tr
          class:chosen={selected.name === row.name}
          onmouseenter={() => (hover = row.name)}
          onmouseleave={() => (hover = '')}
        >
          <td>
            <a class="entity" href="/civs/{encodeURIComponent(row.name)}{query}#mastery">
              <Crest name={row.name} size={26} />{displayName(row.name)}
            </a>
          </td>
          <td>{row.first.toFixed(1)}%</td>
          <td>{row.returning.toFixed(1)}%</td>
          {#each [row.regular, row.veteran] as rate}
            {#if rate === null}
              <td class="missing" title="Insufficient data">—</td>
            {:else}
              <td>{rate.toFixed(1)}%</td>
            {/if}
          {/each}
          {#each [row.returningGap, row.regularGap] as difference, i}
            {#if difference === null}
              <td class="missing" title="Insufficient data">—</td>
            {:else}
              <td>
                {@render gapValue(
                  row.name + '-' + i,
                  difference,
                  i === 0 ? row.returningMargin : row.regularMargin,
                )}
              </td>
            {/if}
          {/each}
          <td>
            {row.specialistShare === null ? '—' : row.specialistShare.toFixed(1) + '%'}
            <small>{row.coverage.toFixed(1)}% covered</small>
          </td>
          <td>{row.share.toFixed(1)}%</td>
          <td>{row.games.toLocaleString('en-US')}</td>
          <td>{row.players.toLocaleString('en-US')}</td>
        </tr>
      {/each}
    </tbody>
  </table>
</div>
{#if sorted.length > previewSize}
  <TableExpansion bind:expanded controls="mastery-rows" count={sorted.length} label="civilizations" />
{/if}

<style>
  .compare {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 285px;
    border-block: 1px solid var(--line);
  }
  .chart {
    padding: 14px 22px 10px;
    color: var(--ink-2);
    font-size: 13px;
  }
  .axis {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }
  .axis > span {
    margin-right: auto;
  }
  .axis label {
    flex: none;
    gap: 6px;
    font-size: 12px;
    height: auto;
  }
  .key {
    display: flex;
    justify-content: center;
    flex-wrap: wrap;
    gap: 4px 14px;
    text-align: center;
    color: var(--muted);
    font-size: 12px;
    margin-top: 6px;
  }
  .plot {
    height: 340px;
    position: relative;
    margin: 6px 0 28px 34px;
    font: 11px 'IBM Plex Mono';
    color: var(--muted);
  }
  .horizontal,
  .vertical,
  svg,
  .mark {
    position: absolute;
  }
  .horizontal {
    width: 100%;
    border-top: 1px solid var(--line);
  }
  .vertical {
    height: 100%;
    border-left: 1px solid var(--line);
  }
  .mid {
    border-color: var(--axis);
  }
  .horizontal span {
    position: absolute;
    right: calc(100% + 7px);
    transform: translateY(-50%);
  }
  .vertical span {
    position: absolute;
    top: calc(100% + 4px);
    transform: translateX(-50%);
  }
  .xlabel {
    text-align: center;
  }
  svg {
    inset: 0;
    pointer-events: none;
  }
  g {
    stroke: var(--control);
    fill: var(--control);
  }
  g.highlight {
    stroke: var(--accent);
    fill: var(--accent);
    stroke-width: 2;
  }
  .focused .anchors,
  .trails {
    z-index: 2;
  }
  .trails,
  b {
    color: var(--accent);
  }
  .trails line {
    stroke: currentColor;
    stroke-width: 2;
  }
  .trails rect {
    fill: currentColor;
    stroke: var(--surface);
    stroke-width: 1.5;
    transform-box: fill-box;
    transform-origin: center;
    transform: translate(-50%, -50%) rotate(45deg);
  }
  .mark {
    display: flex;
    transform: translate(-50%, -50%);
    background: none;
    border: 0;
    padding: 0;
    transition: opacity 0.12s;
  }
  .plot.focused .mark:not(.active) {
    opacity: 0.45;
  }
  .mark.active {
    z-index: 1;
    box-shadow: 0 0 0 3px var(--accent);
    border-radius: 50%;
    background: var(--surface);
  }
  aside {
    padding: 22px;
    align-content: center;
    background: var(--surface-2);
    font-size: 14px;
  }
  .picker,
  .heading,
  dl div {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  select {
    flex: 1;
  }
  dl {
    margin: 18px 0;
  }
  dl div {
    justify-content: space-between;
    padding: 5px 0;
  }
  dd {
    font: 600 16px 'IBM Plex Mono';
    margin: 0;
  }
  p {
    color: var(--ink-2);
    min-height: 3lh;
  }
  .heading {
    padding: 14px 18px;
    justify-content: space-between;
    flex-wrap: wrap;
    color: var(--muted);
    font-size: 13px;
  }
  h3 {
    margin: 0;
    font-size: 17px;
    color: var(--ink);
    font-weight: 600;
  }
  .scroll {
    overflow-x: auto;
  }
  td {
    height: 43px;
    white-space: nowrap;
    padding-block: 6px;
  }
  .missing {
    color: var(--muted);
  }
  .chosen {
    background: rgb(var(--c-accent) / 0.07);
  }
  small {
    display: block;
    color: var(--muted);
    font: 11px 'IBM Plex Sans';
  }
  .gap {
    font: inherit;
    color: inherit;
    border: 0;
    padding: 4px 0;
    background: none;
    text-decoration: underline dotted var(--muted);
    text-underline-offset: 4px;
    cursor: help;
  }
  #gap-tip {
    position: fixed;
    z-index: 20;
    transform: translateX(-50%);
    pointer-events: none;
    padding: 10px;
    font: 13px 'IBM Plex Sans';
    white-space: nowrap;
    background: var(--surface-2);
    border: 1px solid var(--axis);
    border-radius: 6px;
    box-shadow: var(--shadow-pop);
  }
  .positive {
    color: var(--win);
  }
  .negative {
    color: var(--loss);
  }
  @media (max-width: 830px) {
    .compare {
      grid-template-columns: minmax(0, 1fr);
    }
    .chart {
      padding-inline: 12px;
    }
    .axis {
      gap: 4px 10px;
    }
    .axis > span {
      flex-basis: 100%;
    }
    .axis label {
      min-height: 24px;
    }
    .mark :global(:is(img, svg)) {
      width: 21px;
      height: 21px;
    }
    aside {
      padding: 14px 16px;
    }
    dl {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      margin: 8px 0;
      gap: 4px;
    }
    dl div {
      display: block;
      font-size: 12px;
    }
    dd {
      font-size: 14px;
    }
    p {
      min-height: 0;
      margin: 6px 0;
    }
    td,
    th {
      font-size: 11px;
      padding-inline: 6px;
    }
    .entity {
      font-size: 12px;
      gap: 4px;
    }
    td:first-child,
    th:first-child {
      position: sticky;
      left: 0;
      background: var(--surface);
    }
    th:first-child {
      background: var(--surface-2);
    }
  }
</style>
