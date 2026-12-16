<script lang="ts">
  import { followPatch, type patchHistory } from './history';
  let {
    points,
    metric,
    interval,
    active,
    focus,
  }: {
    points: ReturnType<typeof patchHistory>['points'];
    interval: string;
    metric: 'rank' | 'share';
    active: number;
    focus: (i: number) => void;
  } = $props();
  const isRank = $derived(metric === 'rank');
  const tone = $derived(isRank ? 'var(--tier)' : 'var(--win)');
  const title = $derived((isRank ? 'Rank by ' : 'Pick rate by ') + interval);
  const peak = $derived(Math.max(1, ...points.map((p) => p[metric] ?? 0)));
  // Rank 1 should always be at the top. Compare pick shares against zero.
  const steps = $derived(Math.max(1, Math.ceil((peak - (isRank ? 1 : 0)) / 4)));
  const tick = $derived(Array.from({ length: 5 }, (_, i) => (isRank ? 1 + i * steps : (4 - i) * steps)));
  function y(n: number) {
    return (100 * (isRank ? n - 1 : 4 * steps - n)) / (4 * steps);
  }
  function format(value: number | null) {
    return value === null ? '—' : isRank ? '#' + value : value.toFixed(2) + '%';
  }
  const current = $derived(points[active]);
</script>

<section class="panel metric" style:--tone={tone}>
  <div class="bar">
    <h2>{title}</h2>
    <span>{interval === 'patch' ? 'Patch ' : ''}{current.label}</span><strong>
      {format(current[metric])}
    </strong>
  </div>
  <div class="chart" class:single={points.length === 1}>
    <div class="axis">
      {#each tick as t, i}
        <span style:top={i * 25 + '%'}>{isRank ? '#' + t : t + '%'}</span>
      {/each}
    </div>
    <div class="scroller" use:followPatch={active}>
      <div class="plot" style:--count={points.length}>
        {#each tick as t, i}<i style:top={i * 25 + '%'}></i>{/each}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          {#each points as point, i}
            {@const value = point[metric]}
            {@const prior = points[i - 1]?.[metric]}
            {#if value !== null && prior != null}
              <line
                x1={(100 * (i - 0.5)) / points.length}
                x2={(100 * (i + 0.5)) / points.length}
                y1={y(prior)}
                y2={y(value)}
              />
            {/if}
          {/each}
        </svg>
        {#each points as point, i}
          {@const value = point[metric]}
          <button
            class:active={i === active}
            onfocus={() => focus(i)}
            onclick={() => focus(i)}
            onmousemove={() => focus(i)}
            title={point.label}
            aria-label={(interval === 'patch' ? 'Patch ' : '') +
              point.label +
              ', ' +
              format(value) +
              ', ' +
              point.picks +
              (point.picks === 1 ? ' pick' : ' picks')}
          >
            {#if value !== null}
              <em style:top={y(value) + '%'} class:thin={point.picks < 20}></em>
            {:else}–{/if}
            <small>{point.tick ?? point.number}</small>
          </button>
        {/each}
      </div>
    </div>
  </div>
</section>

<style>
  .metric {
    padding: 0 18px 10px;
  }
  .bar {
    padding: 14px 0 6px;
    min-height: 50px;
    flex-wrap: wrap;
    gap: 5px 10px;
  }
  h2 {
    margin-right: auto;
  }
  .bar span {
    color: var(--muted);
    font-size: 13px;
  }
  strong {
    color: var(--tone);
    font: 600 16px 'IBM Plex Mono';
  }
  .chart {
    display: flex;
    --height: 126px;
  }
  .chart.single {
    --height: 82px;
  }
  .axis {
    width: 40px;
    flex: none;
    height: var(--height);
    margin-top: 18px;
    position: relative;
  }
  .axis span {
    position: absolute;
    right: 10px;
    transform: translateY(-50%);
    font: 11px 'IBM Plex Mono';
    color: var(--ink-2);
  }
  .scroller {
    overflow-x: auto;
    flex: 1;
    padding: 18px 0 34px;
  }
  .plot {
    min-width: calc(var(--count) * 62px);
    height: var(--height);
    position: relative;
    display: flex;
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
    stroke: var(--tone);
    stroke-width: 2.2;
    vector-effect: non-scaling-stroke;
  }
  i {
    border-top: 1px solid var(--line);
  }
  button {
    position: relative;
    flex: 1;
    background: none;
    border: none;
    padding: 0;
    color: var(--muted);
  }
  button.active {
    background: var(--hover);
    color: var(--tone);
  }
  em,
  small {
    position: absolute;
    left: 50%;
    transform: translate(-50%, -50%);
  }
  em {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    border: 2px solid var(--tone);
    background: var(--tone);
  }
  em.thin {
    background: var(--surface);
  }
  .active em {
    box-shadow: 0 0 0 5px color-mix(in srgb, var(--tone) 20%, transparent);
  }
  small {
    white-space: nowrap;
    top: calc(100% + 19px);
    font-size: 11px;
  }
  @media (max-width: 650px) {
    .metric {
      padding-inline: 12px;
    }
    .bar span {
      font-size: 12px;
    }
    h2 {
      font-size: 16px;
    }
    strong {
      font-size: 14px;
    }
  }
</style>
