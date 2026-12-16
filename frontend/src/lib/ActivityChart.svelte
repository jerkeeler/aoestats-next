<script lang="ts">
  import { longDate } from './navigation';

  let { counts, start, today }: { counts: number[]; start?: string; today: string } = $props();
  let daily = $derived(!!start);
  let title = $derived(daily ? 'Daily ranked games' : 'Time of day');
  let peak = $derived(Math.max(0, ...counts));
  let total = $derived(counts.reduce((sum, n) => sum + n, 0));
  let selected = $state<number>();
  let index = $derived(selected ?? counts.indexOf(peak));
  let games = $derived(counts[index]);
  let last = $derived(counts.length - 1);
  let unit = $derived(Math.ceil(10 ** Math.floor(Math.log10(Math.max(1, peak / 4))) / 4));
  let ceiling = $derived(Math.ceil(peak / (4 * unit)) * 4 * unit);
  let width = $state(0);
  let ticks = $derived.by(() => {
    const steps = Math.min(last, width > 430 ? 6 : 3);
    if (!daily) return Array.from({ length: steps }, (_, i) => i * (24 / steps));
    if (steps < 1) return [0];
    return Array.from({ length: steps + 1 }, (_, i) => Math.round((last * i) / steps));
  });
  function x(i: number) {
    return daily && last ? (100 * i) / last : (100 * (i + 0.5)) / counts.length;
  }
  function label(i: number, short = false) {
    if (!start) return String(i).padStart(2, '0') + ':00';
    const day = new Date(start);
    day.setUTCDate(day.getUTCDate() + i);
    const date = longDate(day.toISOString());
    if (!short) return date;
    return last > 180 ? date.slice(0, 3) + ' ’' + date.slice(-2) : date.split(',')[0];
  }
  function inspect(event: PointerEvent & { currentTarget: HTMLInputElement }) {
    // Native range thumbs inset the endpoints, which shifts the selected day on long timelines.
    if (event.type === 'pointerdown') {
      event.preventDefault();
      event.currentTarget.focus({ preventScroll: true });
      event.currentTarget.setPointerCapture(event.pointerId);
    }
    const { left, width } = event.currentTarget.getBoundingClientRect();
    const fraction = (event.clientX - left) / width;
    const i = daily ? Math.round(fraction * last) : Math.floor(fraction * counts.length);
    selected = Math.min(last, Math.max(0, i));
  }
</script>

<section class="panel" class:daily aria-label={title}>
  <div class="heading">
    <div>
      <h2>{title}</h2>
      <p>{start ? longDate(start) + ' – ' + longDate(today) : 'All games · Last 90 days'}</p>
    </div>
    <div class="total"><strong>{total.toLocaleString('en-US')}</strong> games</div>
  </div>
  {#if peak}
    {@const reading =
      label(index) +
      (daily ? '' : ' UTC') +
      ' · ' +
      games.toLocaleString('en-US') +
      (games === 1 ? ' game' : ' games')}
    <div class="readout">
      {#if games === peak}<b>Peak</b>{/if}
      {reading}
    </div>
    <div class="plot" bind:clientWidth={width}>
      {#each [0, 25, 50, 75, 100] as tick}
        <div class="gridline" style:bottom={tick + '%'}>
          <small>{((ceiling * tick) / 100).toLocaleString('en-US')}</small>
        </div>
      {/each}
      {#if daily}
        {@const points = counts.map((n, i) => x(i) + ',' + (100 - (100 * n) / ceiling)).join(' ')}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="daily-fill" x1="0" x2="0" y1="0" y2="1">
              <stop stop-color="currentColor" stop-opacity=".23" />
              <stop offset="1" stop-color="currentColor" stop-opacity="0" />
            </linearGradient>
          </defs>
          <polygon points="0,100 {points} 100,100" fill="url(#daily-fill)" />
          <polyline
            {points}
            fill="none"
            stroke="currentColor"
            stroke-width="2.5"
            stroke-linejoin="round"
            vector-effect="non-scaling-stroke"
          />
        </svg>
        <div class="cursor" style:left={x(index) + '%'}>
          <i style:bottom={(games * 100) / ceiling + '%'}></i>
        </div>
      {:else}
        {#each counts as count, i}
          <div class="column" class:active={index === i} style:height={(100 * count) / ceiling + '%'}></div>
        {/each}
      {/if}
      {#each ticks as tick}
        <small class="tick" style:left={x(tick) + '%'}>
          {label(tick, true)}
        </small>
      {/each}
      <input
        type="range"
        min="0"
        max={last}
        value={index}
        aria-label={daily ? 'Inspect daily ranked games' : 'Inspect game start hour'}
        aria-valuetext={reading}
        oninput={(e) => (selected = e.currentTarget.valueAsNumber)}
        onpointermove={inspect}
        onpointerdown={inspect}
      />
    </div>
  {:else}
    <p class="empty">No games recorded in this period.</p>
  {/if}
</section>

<style>
  section {
    --series: var(--accent);
    padding: 18px;
    color: var(--ink-2);
    font-size: 13px;
  }
  .daily {
    --series: var(--win);
  }
  .heading {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: baseline;
    gap: 6px;
  }
  h2,
  strong {
    color: var(--ink);
  }
  p {
    margin: 5px 0 0;
  }
  strong,
  .readout {
    font-family: 'IBM Plex Mono', monospace;
  }
  strong {
    font-size: 17px;
  }
  .readout {
    margin-top: 20px;
    color: var(--ink);
  }
  b {
    color: var(--series);
    margin-right: 6px;
  }
  .plot {
    position: relative;
    margin: 24px 12px 28px 63px;
    height: 210px;
    display: flex;
    align-items: flex-end;
    justify-content: space-around;
    color: var(--series);
  }
  .gridline {
    position: absolute;
    width: 100%;
    height: 1px;
    background: var(--line);
  }
  small {
    color: var(--ink-2);
    font-size: 11px;
    position: absolute;
    white-space: nowrap;
    right: calc(100% + 9px);
    transform: translateY(-50%);
  }
  .tick {
    right: auto;
    top: calc(100% + 10px);
    transform: translateX(-50%);
  }
  .column {
    width: 3.3%;
    position: relative;
    border-radius: 3px 3px 0 0;
    background: linear-gradient(currentColor, color-mix(in srgb, currentColor 42%, transparent));
    opacity: 0.68;
  }
  .active {
    opacity: 1;
    background: currentColor;
  }
  svg,
  input {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
  }
  .cursor {
    position: absolute;
    height: 100%;
    border-left: 1px dashed currentColor;
  }
  i {
    position: absolute;
    width: 12px;
    height: 12px;
    background: currentColor;
    border: 2px solid var(--surface);
    border-radius: 50%;
    transform: translate(-55%, 50%);
  }
  input {
    margin: 0;
    padding: 0;
    border: 0;
    opacity: 0;
    cursor: crosshair;
    touch-action: pan-y;
  }
  .plot:has(:focus-visible) {
    outline: 2px solid var(--accent);
    outline-offset: 4px;
  }
  .empty {
    margin: 50px auto;
    text-align: center;
  }
  @media (max-width: 490px) {
    section {
      padding: 14px;
    }
    .total {
      width: 100%;
    }
    .plot {
      margin-left: 55px;
      height: 170px;
    }
    .readout {
      font-size: 12px;
      margin-top: 12px;
    }
  }
</style>
