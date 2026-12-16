<script lang="ts">
  import { durationBins } from './duration';
  import { band } from './filters';
  import type { Row } from './server/stats';
  let {
    rows,
    cuts,
    edges,
    showRate,
  }: { rows: Row[]; cuts: number[]; edges: number[]; showRate: boolean } = $props();
  let bucket = $state(-1),
    hover = $state(-1);
  let series = $derived(durationBins(rows, edges, bucket));
  let peak = $derived(Math.max(...series.map((r) => r.games)));
  let chosen = $derived(series[hover] ?? series.find((r) => r.games === peak)!);
  let width = $derived(100 / series.length);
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
    <b>{chosen.label} min</b> · {chosen.games.toLocaleString('en-US')}
    {chosen.games === 1 ? 'game' : 'games'}
    {#if showRate && chosen.picks}
      · <strong>{chosen.rate.toFixed(1)}%</strong> · {chosen.wins}W {chosen.picks - chosen.wins}L{/if}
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
        aria-label="{r.label} minutes, {r.games} {r.games === 1 ? 'game' : 'games'}{showRate && r.picks
          ? ', ' + r.rate.toFixed(1) + '% win rate'
          : ''}"
      >
        <i style:height={(100 * r.games) / Math.max(1, peak) + '%'}></i>
        {#if showRate && r.picks}<em style:bottom={r.rate + '%'} class:thin={r.picks < 20}></em>{/if}
        <small>{r.start}{i === series.length - 1 ? '+' : ''}</small>
      </button>
    {/each}
    {#if showRate}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        {#each series as r, i}
          {#if i > 0 && r.picks && series[i - 1].picks}
            <line
              x1={width * (i - 0.5)}
              x2={width * (i + 0.5)}
              y1={100 - series[i - 1].rate}
              y2={100 - r.rate}
              stroke-dasharray={Math.min(r.picks, series[i - 1].picks) < 20 ? '4 4' : 'none'}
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
