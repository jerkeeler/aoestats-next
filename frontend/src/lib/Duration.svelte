<script lang="ts">
  import { band } from './filters';
  import type { Row } from './server/stats';
  let { rows, cuts, showRate }: { rows: Row[]; cuts: number[]; showRate: boolean } = $props();
  let bucket = $state(-1),
    hover = $state(-1);
  let series = $derived.by(() => {
    const bins = Array.from({ length: 10 }, (_, i) => ({
      label: i === 0 ? '5–10' : i === 9 ? '90+' : i * 10 + '–' + (i + 1) * 10,
      n: 0,
      w: 0,
      g: 0,
    }));
    for (const r of rows) {
      if (bucket !== -1 && r.bucket !== bucket) continue;
      const bin = bins[Math.min(9, parseInt(r.name) / 10)];
      bin.n += r.picks;
      bin.w += r.wins;
      bin.g += r.games;
    }
    return bins.map((v) => ({ ...v, pct: v.n ? (v.w / v.n) * 100 : 0 }));
  });
  let peak = $derived(Math.max(...series.map((r) => r.g)));
  let chosen = $derived(series[hover] ?? series.find((r) => r.g === peak)!);
</script>

<section class="panel duration">
  <div class="bar">
    <h2>Game length</h2>
    {#if cuts.length}<select aria-label="Game length Elo" bind:value={bucket}>
        <option value={-1}>All Elo bands</option>{#each [...new Set(rows.map((r) => r.bucket))] as k}<option
            value={k}
          >
            {band(k, cuts)}
          </option>{/each}
      </select>{/if}
    <div class="key">
      <span>Games</span>{#if showRate}<span>Win rate</span>{/if}
    </div>
  </div>
  <div class="readout">
    <b>{chosen.label} min</b> · {chosen.g.toLocaleString('en-US')}
    {chosen.g === 1 ? 'game' : 'games'}
    {#if showRate && chosen.n}
      · <strong>{chosen.pct.toFixed(1)}%</strong> · {chosen.w}W {chosen.n - chosen.w}L{/if}
  </div>
  <div class="plot" class:single={!showRate}>
    {#each [0, 25, 50, 75, 100] as tick}
      <div class="axis" class:middle={tick === 50} style:bottom={tick + '%'}>
        <span>{Math.round((peak * tick) / 100)}</span>{#if showRate}<span>{tick}%</span>{/if}
      </div>
    {/each}
    {#each series as r, i}
      <button
        class:active={r === chosen}
        onfocus={() => (hover = i)}
        onclick={() => (hover = i)}
        onmouseenter={() => (hover = i)}
        aria-label="{r.label} minutes, {r.g} {r.g === 1 ? 'game' : 'games'}{showRate && r.n
          ? ', ' + r.pct.toFixed(1) + '% win rate'
          : ''}"
      >
        <i style:height={(100 * r.g) / Math.max(1, peak) + '%'}></i>
        {#if showRate && r.n}<em style:bottom={r.pct + '%'} class:thin={r.n < 20}></em>{/if}
        <small>{i === 0 ? 5 : i * 10}{i === 9 ? '+' : ''}</small>
      </button>
    {/each}
    {#if showRate}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        {#each series as r, i}
          {#if i > 0 && r.n && series[i - 1].n}
            <line
              x1={10 * i - 5}
              x2={10 * i + 5}
              y1={100 - series[i - 1].pct}
              y2={100 - r.pct}
              stroke-dasharray={Math.min(r.n, series[i - 1].n) < 20 ? '4 4' : 'none'}
            />
          {/if}
        {/each}
      </svg>
    {/if}
  </div>
  <p>
    In-game minutes · Bars start at the marked minute{showRate
      ? ' · Hollow points have fewer than 20 picks'
      : ''}
  </p>
</section>

<style>
  .duration {
    container-type: inline-size;
    --series: var(--accent);
    --curve: var(--tier);
  }
  .bar,
  .key {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
  }
  .bar {
    padding-bottom: 8px;
  }
  .key {
    gap: 18px;
    font-size: 13px;
    color: var(--ink-2);
  }
  .key span:before {
    content: '';
    display: inline-block;
    width: 10px;
    height: 10px;
    margin-right: 7px;
    background: var(--series);
    border-radius: 2px;
  }
  .key span + span:before {
    background: var(--curve);
    border-radius: 50%;
  }
  .readout {
    font: 13px 'IBM Plex Mono';
    margin: 0 18px;
    color: var(--ink-2);
  }
  strong {
    color: var(--curve);
  }
  .plot {
    height: 196px;
    position: relative;
    display: flex;
    margin: 30px 64px 36px;
  }
  .single {
    margin-right: 24px;
  }
  .axis {
    position: absolute;
    width: 100%;
    height: 1px;
    background: var(--line);
    pointer-events: none;
  }
  .axis span,
  small {
    position: absolute;
    right: calc(100% + 8px);
    transform: translateY(-50%);
    color: var(--ink-2);
    font: 11px 'IBM Plex Mono';
  }
  .axis span + span {
    left: calc(100% + 8px);
    color: var(--curve);
  }
  .middle {
    background: var(--axis);
  }
  button {
    position: relative;
    border: none;
    padding: 0;
    background: transparent;
    flex: 1;
  }
  button.active {
    background: var(--hover);
  }
  i {
    position: absolute;
    bottom: 0;
    left: 16%;
    width: 68%;
    border-radius: 4px 4px 0 0;
    background: linear-gradient(var(--series), color-mix(in srgb, var(--series) 32%, transparent));
    opacity: 0.62;
  }
  .active i {
    opacity: 1;
  }
  em {
    position: absolute;
    left: 50%;
    width: 11px;
    height: 11px;
    border: 2px solid var(--curve);
    border-radius: 50%;
    background: var(--curve);
    transform: translate(-50%, 50%);
    z-index: 1;
  }
  em.thin {
    background: var(--surface);
  }
  small {
    top: calc(100% + 16px);
    right: 50%;
    transform: translate(50%, -50%);
  }
  svg {
    position: absolute;
    width: 100%;
    height: 100%;
    pointer-events: none;
  }
  line {
    stroke: var(--curve);
    stroke-width: 2.5;
    vector-effect: non-scaling-stroke;
  }
  p {
    color: var(--muted);
    font-size: 12px;
    text-align: center;
    padding: 0 12px 4px;
  }
  @container (max-width: 600px) {
    .plot {
      margin-inline: 45px;
      height: 192px;
    }
    .bar {
      gap: 8px;
    }
    .axis span,
    small {
      font-size: 10px;
    }
    .readout {
      font-size: 11px;
      margin-inline: 12px;
    }
  }
</style>
