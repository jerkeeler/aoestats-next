<script lang="ts">
  import PatchMetric from './PatchMetric.svelte';
  import { page } from '$app/state';
  import { band } from './filters';
  import { followPatch, patchHistory, type Release } from './history';
  import type { Row } from './server/stats';
  let {
    calendar,
    rows,
    cuts,
    patch,
    interval = 'patch',
  }: { interval?: string; calendar: Release[]; rows: Row[]; cuts: number[]; patch: string } = $props();
  let bucket = $state(-1),
    focus = $state(-1);
  let compare = $state(true);
  let visible = $derived(!patch || patch === 'all' || compare ? calendar : calendar.slice(-1));
  let series = $derived(patchHistory(visible, rows, bucket));
  let points = $derived(series.points);
  let latest = $derived(points.findLastIndex((p) => p.picks > 0));
  let initial = $derived(!patch || patch === 'all' ? latest : points.length - 1);
  let index = $derived(focus >= 0 && focus < points.length ? focus : initial);
  let current = $derived(points[index]);
  let previous = $derived(points[index - 1]);
  let change = $derived(
    current?.rate != null && previous?.rate != null ? current.rate - previous.rate : null,
  );
  let extent = $derived(
    Math.max(10, ...points.map((p) => Math.ceil(Math.abs((p.rate ?? 50) - 50) / 10) * 10)),
  );
  function y(rate: number) {
    return 50 - ((rate - 50) * 50) / extent;
  }
  let full = $derived.by(() => {
    const params = new URLSearchParams(page.url.search);
    params.set('patch', 'all');
    return page.url.pathname + '?' + params + '#history';
  });
</script>

<section class="panel history" id="history">
  <div class="bar">
    <h2>Win rate by {interval}</h2>
    {#if !patch}<span>
        {calendar.length}
        {calendar.length === 1 ? 'period' : 'periods'} · UTC
      </span>{:else if patch !== 'all'}
      {#if calendar.length > 1}
        <label class="check">
          <input type="checkbox" bind:checked={compare} onchange={() => (focus = -1)} />
          Compare {calendar.length} patches through {points.at(-1)?.label}
        </label>
      {/if}
      <a class="compare" href={full}>All patches combined →</a>
    {:else}
      <span>Latest {calendar.length} {calendar.length === 1 ? 'patch' : 'patches'}</span>
    {/if}
    {#if cuts.length}
      <select
        aria-label={patch ? 'Patch history Elo' : 'Date history Elo'}
        bind:value={bucket}
        onchange={() => (focus = -1)}
      >
        <option value={-1}>All Elo bands</option>
        {#each Array(cuts.length + 1) as _, i}<option value={i}>{band(i, cuts)}</option>{/each}
      </select>
    {/if}
  </div>
  {#if latest >= 0}
    <div class="readout">
      <b>{patch ? 'Patch ' : ''}{current.label}</b>
      {#if current.released}<time datetime={current.released}>{current.released}</time>{/if}
      {#if current.rate !== null}
        <strong>{current.rate.toFixed(1)}%</strong>
        {#if change !== null}<span class:negative={change < 0}>
            {change > 0 ? '+' : ''}{change.toFixed(1)} pp vs previous {patch ? 'patch' : 'period'}
          </span>{/if}
        <small>
          {current.wins.toLocaleString('en-US')}W · {(current.picks - current.wins).toLocaleString('en-US')}L
          · {current.picks.toLocaleString('en-US')}
          {current.picks === 1 ? 'pick' : 'picks'}
        </small>
      {:else}No picks{/if}
    </div>
    <div class="chart" class:single={points.length === 1}>
      <div class="axis">
        {#each [50 + extent, 50 + extent / 2, 50, 50 - extent / 2, 50 - extent] as rate}
          <span style:top={y(rate) + '%'}>{rate}%</span>
        {/each}
      </div>
      <div class="scroll" use:followPatch={index}>
        <div class="plot" style:--count={points.length}>
          {#each [0, 25, 50, 75, 100] as line}<i class:mid={line === 50} style:top={line + '%'}></i>{/each}
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            {#each points as p, i}
              {@const prior = points[i - 1]}
              {#if p.rate !== null && prior?.rate != null}
                <line
                  x1={(100 * (i - 0.5)) / points.length}
                  x2={(100 * (i + 0.5)) / points.length}
                  y1={y(prior.rate)}
                  y2={y(p.rate)}
                  stroke-dasharray={Math.min(p.picks, prior.picks) < 20 ? '5 4' : 'none'}
                />
              {/if}
            {/each}
          </svg>
          {#each points as p, i}
            <button
              class:active={index === i}
              onfocus={() => (focus = i)}
              onclick={() => (focus = i)}
              onmousemove={() => (focus = i)}
              title={p.label}
              aria-label="{patch ? 'Patch ' : ''}{p.label}, {p.rate === null
                ? 'no picks'
                : p.rate.toFixed(1) + '% wins, ' + p.picks + (p.picks === 1 ? ' pick' : ' picks')}"
            >
              {#if p.rate !== null}
                <em class:thin={p.picks < 20} style:top={y(p.rate) + '%'}></em>
              {:else}<span>–</span>{/if}
              <small class:sparse={points.length > 4 && (points.length - 1 - i) % 3 !== 0}>
                {p.tick ?? p.number}
              </small>
            </button>
          {/each}
        </div>
      </div>
    </div>
    <p>
      {points.length > 1 ? 'Oldest to newest · ' : ''}Hollow points have fewer than 20 picks{#if points.some((p) => !p.picks)}
        · Gaps indicate no picks{/if}
    </p>
  {:else if !series.unassigned}
    <p>No picks in this Elo band for this selection.</p>
  {/if}
  {#if series.unassigned}
    <p>
      {series.unassigned.toLocaleString('en-US')}
      {series.unassigned === 1 ? 'pick has' : 'picks have'} no assigned patch and {series.unassigned === 1
        ? 'is'
        : 'are'} excluded from the timeline.
    </p>
  {/if}
</section>
{#if latest >= 0}
  <div class="companion">
    <PatchMetric {points} {interval} metric="rank" active={index} focus={(i) => (focus = i)} />
    <PatchMetric {points} {interval} metric="share" active={index} focus={(i) => (focus = i)} />
  </div>
{/if}

<style>
  .companion {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: 20px;
  }
  @media (max-width: 900px) {
    .companion {
      grid-template-columns: 1fr;
    }
  }
  .history {
    scroll-margin-top: 16px;
    padding: 0 18px 15px;
  }
  .bar {
    padding: 14px 0 8px;
    flex-wrap: wrap;
    min-height: 50px;
  }
  .check {
    font-size: 14px;
  }
  .compare {
    color: var(--accent);
    font-size: 14px;
    background: var(--surface-2);
    padding: 8px 12px;
    border-radius: 7px;
    border: 1px solid var(--axis);
  }
  .chart.single {
    --height: 90px;
  }
  .bar h2 {
    margin-right: auto;
  }
  .readout {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px 14px;
    font-size: 14px;
  }
  time,
  p,
  .readout small {
    color: var(--muted);
    font: 13px 'IBM Plex Sans';
  }
  strong {
    font: 600 17px 'IBM Plex Mono';
    color: var(--accent);
  }
  .readout span {
    color: var(--win);
    font-size: 13px;
  }
  .readout .negative {
    color: var(--loss);
  }
  .readout small {
    margin-left: auto;
  }
  .chart {
    display: flex;
    --height: 160px;
  }
  .axis {
    position: relative;
    width: 46px;
    flex: none;
    height: var(--height);
    margin-top: 20px;
  }
  .axis span {
    position: absolute;
    right: 10px;
    transform: translateY(-50%);
    font: 11px 'IBM Plex Mono';
    color: var(--ink-2);
  }
  .scroll {
    overflow-x: auto;
    flex: 1;
    padding: 20px 0 34px;
  }
  .plot {
    min-width: calc(var(--count) * 76px);
    position: relative;
    display: flex;
    height: var(--height);
  }
  svg,
  i {
    position: absolute;
    width: 100%;
    pointer-events: none;
  }
  svg {
    height: 100%;
  }
  line {
    stroke: var(--accent);
    stroke-width: 2.5;
    vector-effect: non-scaling-stroke;
  }
  i {
    border-top: 1px solid var(--line);
  }
  .mid {
    border-top: 1px dashed var(--control);
  }
  button {
    background: none;
    flex: 1;
    position: relative;
    padding: 0;
    border: none;
    color: var(--muted);
  }
  .active {
    background: var(--hover);
    color: var(--accent);
  }
  em,
  button small {
    position: absolute;
    left: 50%;
    transform: translate(-50%, -50%);
  }
  em {
    width: 11px;
    height: 11px;
    border-radius: 50%;
    border: 2px solid var(--accent);
    background: var(--accent);
  }
  em.thin {
    background: var(--surface);
  }
  .active em {
    box-shadow: 0 0 0 5px color-mix(in srgb, var(--accent) 22%, transparent);
  }
  button small {
    white-space: nowrap;
    top: calc(100% + 18px);
    font-size: 12px;
  }
  p {
    margin: 6px 0 0;
  }
  @media (max-width: 650px) {
    .history {
      padding-inline: 12px;
    }
    .readout small {
      margin-left: 0;
    }
    .readout {
      gap: 4px 10px;
    }
    .chart {
      --height: 130px;
    }
    .axis {
      width: 38px;
    }
    .bar {
      gap: 8px;
    }
    .bar select {
      font-size: 12px;
    }
    p {
      font-size: 12px;
    }
  }
  @media (max-width: 760px) {
    .plot {
      min-width: calc(var(--count) * 32px);
    }
    button small {
      font-size: 10px;
    }
    button small.sparse {
      display: none;
    }
    button:last-child small {
      left: auto;
      right: 0;
      transform: translateY(-50%);
    }
    button:first-of-type:not(:last-child) small {
      left: 0;
      transform: translateY(-50%);
    }
  }
</style>
