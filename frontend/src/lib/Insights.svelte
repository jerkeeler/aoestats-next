<script lang="ts">
  import { intervals, periodLabel, type DateRange } from './time';
  import Crest from './Crest.svelte';
  import { band, displayName } from './filters';
  import {
    comparisonWindow,
    frame,
    placeCrests,
    chartScale,
    quadrant,
    trails,
    type Sample,
    type InsightRow,
  } from './insightSeries';

  let {
    rows,
    totals,
    periods,
    range,
    patches,
    patch,
    patchLabel,
    cuts,
    query,
  }: {
    rows: InsightRow[];
    totals: Sample[];
    periods: string[];
    range: DateRange | null;
    patches: string[];
    patch: string;
    patchLabel: (number: string) => string;
    cuts: number[];
    query: string;
  } = $props();

  let spread = $state(true);
  let width = $state(0);
  let height = $state(0);
  let bucket = $state(-1);
  const minGames = 50;
  let choice = $state('');
  let hover = $state('');
  let playing = $state(false);
  let index = $state<number | null>(null);
  let withTrails = $state(true);
  let releases = $derived(range ? periods : comparisonWindow(patches, patch).reverse());
  let byFrame = $derived.by(() => {
    const groups = new Map<string, InsightRow[]>();
    for (const row of rows) {
      if (!groups.has(row.patch)) groups.set(row.patch, []);
      groups.get(row.patch)!.push(row);
    }
    return groups;
  });
  let labels = $derived(
    releases.map((id, i) => (range ? periodLabel(periods, i, range.to) : patchLabel(id))),
  );
  let combined = $derived(!!range || patch === 'all');
  let frames = $derived(releases.map((id) => frame(id, byFrame.get(id) ?? [], bucket, minGames)));
  let aggregate = $derived(frame('all', totals, bucket, minGames));
  let displayed = $derived(combined ? [...frames, aggregate] : frames);
  let step = $derived(index ?? (combined ? -1 : frames.length - 1));
  let current = $derived(step === -1 ? aggregate : frames[step]);
  let scale = $derived(chartScale(displayed));
  let locations = $derived(placeCrests(current, scale, spread ? width : 0, height));
  let names = $derived(
    [...new Set(displayed.flatMap((f) => f.points.map((p) => p.name)))].sort((a, b) =>
      displayName(a).localeCompare(displayName(b)),
    ),
  );
  let selected = $derived(
    hover ||
      choice ||
      current.points.reduce((top, r) => (!top || r.picks > top.picks ? r : top), current.points[0])?.name ||
      names[0],
  );
  let active = $derived(current.points.find((row) => row.name === selected));
  let focused = $derived(!!(hover || choice));
  let segments = $derived(
    withTrails && step > 0 ? trails(frames.slice(Math.max(0, step - 4), step + 1), Math.min(step, 4)) : [],
  );
  // Avoid obscuring a selected civilization's path with hundreds of other trails.
  let tracks = $derived(focused ? segments.filter((s) => s.from.name === selected) : segments);
  let anchors = $derived(focused ? locations.filter((p) => p.row.name === selected) : locations);
  let trailOpacity = $derived(current.points.length > 30 ? 0.16 : 0.45);
  let hasMotion = $derived(frames.filter((f) => f.points.length).length > 1);
  let frameLabel = $derived(
    step < 0 ? (range ? 'Full date range' : 'All patches') : (range ? '' : 'Patch ') + labels[step],
  );
  let detailLink = $derived.by(() => {
    const params = new URLSearchParams(query);
    if (!range) params.set('patch', current.id);
    return '/civs/' + encodeURIComponent(selected) + '?' + params;
  });
  function jump(i: number) {
    playing = false;
    hover = '';
    index = i;
  }
  function play() {
    if (playing) {
      playing = false;
      return;
    }
    if (step < 0 || step === frames.length - 1) index = 0;
    playing = true;
  }
  $effect(() => {
    if (!playing) return;
    const next = step + 1;
    const timer = setTimeout(() => {
      index = next;
      if (next === frames.length - 1) playing = false;
    }, 1600);
    return () => clearTimeout(timer);
  });
</script>

<section class="panel insights" aria-labelledby="meta-title">
  <div class="bar">
    <h2 id="meta-title">Civilization meta</h2>
    <div class="tools">
      <label class="check"><input type="checkbox" bind:checked={spread} /> Spread crests</label>
      {#if hasMotion}
        <label class="check"><input type="checkbox" bind:checked={withTrails} /> Trails</label>
      {/if}
      {#if cuts.length}
        <select
          aria-label="Insights Elo"
          bind:value={bucket}
          onchange={() => {
            choice = '';
            jump(combined ? -1 : frames.length - 1);
          }}
        >
          <option value={-1}>All Elo bands</option>
          {#each Array(cuts.length + 1) as _, i}<option value={i}>{band(i, cuts)}</option>{/each}
        </select>
      {/if}
    </div>
  </div>

  <div class="body">
    <div class="main">
      <div class="axis"><span>Win rate ↑</span><strong aria-live="polite">{frameLabel}</strong></div>
      {#if current.points.length}
        <div
          class="plot"
          bind:clientWidth={width}
          bind:clientHeight={height}
          style:--cross={scale.x(current.meanShare) + '%'}
          style:--level={scale.y(current.meanWin) + '%'}
        >
          <span class="zone gems">Hidden gems</span>
          <span class="zone meta">Meta</span>
          <span class="zone meh">Meh</span>
          <span class="zone fans">Fan favorites</span>
          {#each scale.rates as rate}
            <div class="rule y" style:top={scale.y(rate) + '%'}><span>{+rate.toFixed(1)}%</span></div>
          {/each}
          {#each scale.shares as share}
            <div class="rule x" style:left={scale.x(share) + '%'}><span>{+share.toFixed(1)}%</span></div>
          {/each}
          <div class="split horizontal"></div>
          <div class="split vertical"></div>
          <svg class="tracks" class:focused aria-hidden="true">
            {#each tracks as { from, to, age }}
              {@const highlight = from.name === selected}
              <g class:highlight style:opacity={(highlight ? 1 : trailOpacity) / (1 + 0.36 * age)}>
                <line
                  x1={scale.x(from.share) + '%'}
                  y1={scale.y(from.rate) + '%'}
                  x2={scale.x(to.share) + '%'}
                  y2={scale.y(to.rate) + '%'}
                />
                <circle
                  cx={scale.x(from.share) + '%'}
                  cy={scale.y(from.rate) + '%'}
                  r={highlight ? 4 : 2.5}
                />
              </g>
            {/each}
            {#each anchors as { row, x, y, cx, cy }}
              {#if x !== cx || y !== cy}
                <g class:highlight={row.name === selected} style:opacity={row.name === selected ? 1 : 0.55}>
                  <line stroke-dasharray="2 2" x1={x + '%'} y1={y + '%'} x2={cx + '%'} y2={cy + '%'} />
                  <circle cx={x + '%'} cy={y + '%'} r={row.name === selected ? 3 : 1.3} />
                </g>
              {/if}
            {/each}
          </svg>
          {#each locations as { row, cx, cy } (row.name)}
            <button
              type="button"
              class="crest"
              class:small={current.points.length > 30}
              class:active={row.name === selected}
              class:faded={focused && row.name !== selected}
              style:left={cx + '%'}
              style:top={cy + '%'}
              aria-pressed={choice === row.name}
              aria-label={displayName(row.name) +
                ', ' +
                row.rate.toFixed(2) +
                '% win rate, ' +
                row.share.toFixed(2) +
                '% pick rate, ' +
                row.picks +
                ' picks'}
              onmouseenter={() => (hover = row.name)}
              onmouseleave={() => (hover = '')}
              onfocus={() => (hover = row.name)}
              onblur={() => (hover = '')}
              onclick={() => {
                choice = choice === row.name ? '' : row.name;
              }}
            >
              <Crest name={row.name} size={32} />
            </button>
          {/each}
        </div>
        <div class="x-label">Pick rate →</div>
      {:else if current.hidden}
        <div class="empty" role="status">
          No civilization reached {minGames} games. Try a wider Elo range or more maps.
        </div>
      {:else}
        <div class="empty">No picks in this period and Elo band.</div>
      {/if}
      {#if frames.length}
        <div class="timeline">
          {#if hasMotion}
            <button
              type="button"
              class="play"
              onclick={play}
              aria-label={(playing ? 'Pause ' : 'Play ') + (range ? 'periods' : 'patches')}
            >
              {#if playing}Ⅱ Pause{:else}▶ Play{/if}
            </button>
          {/if}
          {#if combined && !(range && frames.length > 5)}<button
              type="button"
              aria-pressed={step === -1}
              onclick={() => jump(-1)}
            >
              All
            </button>{/if}
          {#if range && frames.length > 5}
            <select
              aria-label="Show period"
              value={step}
              onchange={(e) => jump(Number(e.currentTarget.value))}
            >
              <option value={-1}>Full date range</option>
              {#each labels as label, i}<option value={i}>{label}</option>{/each}
            </select>
          {:else}
            {#each frames as release, i}
              <button
                type="button"
                aria-label={(range ? 'Show ' : 'Show patch ') + labels[i]}
                aria-pressed={step === i}
                onclick={() => jump(i)}
              >
                {labels[i]}
              </button>
            {/each}
          {/if}
        </div>
      {/if}
    </div>
    <aside>
      <div class="picker">
        {#if selected}<Crest name={selected} size={36} />{/if}
        <select
          aria-label="Compare civilization"
          value={choice}
          onchange={(e) => {
            choice = e.currentTarget.value;
            hover = '';
          }}
        >
          <option value="">Most picked</option>
          {#each names as name}<option value={name}>{displayName(name)}</option>{/each}
        </select>
      </div>
      {#if selected}
        <a class="detail" href={detailLink}>{displayName(selected)} ↗</a>
        {#if active}
          <div class="category">
            {quadrant(active, current)} · {active.games.toLocaleString('en-US')}
            {active.games === 1 ? 'game' : 'games'}
            {#if active.games !== active.picks}
              · {active.picks.toLocaleString('en-US')} picks{/if}
          </div>
          <div class="values">
            <div>Win rate<b>{active.rate.toFixed(2)}%</b></div>
            <div>Pick rate<b>{active.share.toFixed(2)}%</b></div>
          </div>
        {:else}
          <p>Fewer than {minGames} games for this selection.</p>
        {/if}
        {#if frames.length}
          <div class="history">
            <h3>Win rate by {range ? intervals[range.interval] : 'patch'}</h3>
            {#each frames as release, i}
              {@const point = release.points.find((p) => p.name === selected)}
              <button
                type="button"
                class:now={step === i}
                onclick={() => jump(i)}
                aria-label={(range ? '' : 'Patch ') +
                  labels[i] +
                  ', ' +
                  (point
                    ? point.rate.toFixed(1) + '% win rate, ' + point.picks + ' picks'
                    : 'no qualifying picks')}
              >
                <span>{labels[i]}</span>
                <div>
                  {#if point}<i class:loss={point.rate < 50} style:width={point.rate + '%'}></i>{/if}
                </div>
                <span>{point ? point.rate.toFixed(1) + '%' : '—'}</span>
              </button>
            {/each}
          </div>
        {/if}
      {/if}
      <p>
        Select a crest to inspect a civilization.{' '}{#if hasMotion}
          Play {range ? 'the selected periods' : 'up to five patches'} to see it move. Fading trails mark earlier
          results.{:else}
          Animation needs two {range ? 'periods' : 'patches'} with qualifying results.{/if}
      </p>
    </aside>
  </div>
  {#if current.points.length}
    <div class="note">
      Only civilizations with at least {minGames} games are shown. Pick rates include all picks. Dashed lines show
      the visible civilizations’ average pick rate ({current.meanShare.toFixed(2)}%) and average win rate with
      a 50% floor ({current.meanWin.toFixed(2)}%).{' '}{#if spread}
        Dots show exact values where crests overlap.{/if}
    </div>
  {/if}
</section>

<style>
  .insights {
    --amber: rgb(var(--c-tier));
    --rule: rgb(var(--c-axis) / 0.32);
  }
  .bar {
    border-bottom: 1px solid var(--line);
    flex-wrap: wrap;
  }
  .tools,
  .timeline,
  .picker,
  .axis {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }
  .tools .check {
    flex: none;
    min-width: 0;
    gap: 6px;
  }
  .tools select {
    max-width: 190px;
  }
  .body {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 286px;
  }
  .main {
    min-width: 0;
    padding: 18px 24px;
  }
  .axis {
    justify-content: space-between;
    margin-bottom: 12px;
  }
  .axis,
  .x-label,
  .category,
  .history button,
  .rule,
  .timeline {
    font:
      12px 'IBM Plex Mono',
      monospace;
    color: var(--ink-2);
  }
  .axis strong {
    color: var(--ink);
  }
  .plot,
  .empty {
    height: clamp(355px, 34vw, 450px);
    position: relative;
  }
  .empty {
    display: grid;
    place-content: center;
    color: var(--muted);
  }
  .plot {
    margin: 0 0 0 47px;
    border: 1px solid var(--line);
    border-radius: 8px;
  }
  .zone {
    position: absolute;
    display: flex;
    padding: 10px 14px;
    background: color-mix(in srgb, currentColor 8%, transparent);
    font-size: 14px;
    font-weight: 600;
    white-space: nowrap;
  }
  .gems {
    inset: 0 auto auto 0;
    width: var(--cross);
    height: var(--level);
    color: var(--accent);
    border-top-left-radius: 8px;
  }
  .meta {
    inset: 0 0 auto var(--cross);
    height: var(--level);
    color: var(--win);
    justify-content: end;
    border-top-right-radius: 8px;
  }
  .meh {
    inset: var(--level) auto 0 0;
    width: var(--cross);
    color: var(--loss);
    align-items: end;
    border-bottom-left-radius: 8px;
  }
  .fans {
    inset: var(--level) 0 0 var(--cross);
    color: var(--amber);
    justify-content: end;
    align-items: end;
    border-bottom-right-radius: 8px;
  }
  .rule,
  .split,
  .rule span,
  .tracks,
  .crest {
    position: absolute;
  }
  .rule {
    font-size: 11px;
  }
  .y {
    width: 100%;
    border-top: 1px solid var(--rule);
  }
  .x {
    height: 100%;
    border-left: 1px solid var(--rule);
  }
  .y span {
    right: calc(100% + 9px);
    transform: translateY(-50%);
  }
  .x span {
    top: calc(100% + 7px);
    transform: translateX(-50%);
  }
  .x-label {
    text-align: center;
    margin: 29px 0 0 47px;
  }
  .split {
    border-color: var(--control);
  }
  .horizontal {
    width: 100%;
    top: var(--level);
    border-top: 1px dashed var(--control);
  }
  .vertical {
    height: 100%;
    left: var(--cross);
    border-left: 1px dashed var(--control);
  }
  .tracks {
    width: 100%;
    height: 100%;
    inset: 0;
    pointer-events: none;
  }
  .tracks.focused {
    z-index: 1;
    filter: drop-shadow(0 0 2px var(--surface));
  }
  .tracks g {
    stroke: var(--muted);
    fill: var(--muted);
    stroke-width: 1.4;
  }
  .tracks .highlight {
    stroke: var(--accent);
    fill: var(--accent);
    stroke-width: 2.3;
  }
  .crest {
    transform: translate(-50%, -50%);
    display: grid;
    place-items: center;
    border: 0;
    background: transparent;
    padding: 0;
    border-radius: 50%;
    transition:
      top 0.7s ease,
      left 0.7s ease,
      opacity 0.14s;
  }
  .crest :global(img),
  .crest :global(svg) {
    width: 31px;
    height: 31px;
    pointer-events: none;
  }
  .crest.small :global(img),
  .crest.small :global(svg) {
    width: 24px;
    height: 24px;
  }
  .crest.faded {
    opacity: 0.28;
  }
  .crest.active,
  .crest:focus-visible {
    z-index: 2;
    box-shadow:
      0 0 0 2px var(--bg),
      0 0 0 4px var(--accent);
    background: var(--surface);
  }
  .timeline {
    margin: 14px 0 0 47px;
    gap: 6px;
    justify-content: center;
  }
  .timeline button {
    min-height: 33px;
    overflow-wrap: anywhere;
    background: transparent;
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 0 9px;
  }
  .timeline .play,
  .timeline button[aria-pressed='true'],
  .timeline button:hover {
    background: rgb(var(--c-accent) / 0.09);
    color: var(--accent);
    border-color: rgb(var(--c-accent) / 0.48);
  }
  aside {
    padding: 20px;
    border-left: 1px solid var(--line);
    background: rgb(var(--c-surface-2) / 0.28);
    min-width: 0;
  }
  .picker {
    flex-wrap: nowrap;
  }
  .picker select {
    flex: 1;
  }
  .detail {
    display: block;
    font-weight: 600;
    color: var(--accent);
    font-size: 21px;
    margin: 14px 0 3px;
    overflow-wrap: anywhere;
  }
  .category {
    font-size: 12px;
  }
  .values {
    display: grid;
    grid-template-columns: 1fr 1fr;
    margin: 18px 0;
    color: var(--muted);
    font-size: 13px;
  }
  .values b {
    display: block;
    font: 500 21px 'IBM Plex Mono';
    color: var(--ink);
    margin-top: 2px;
  }
  p,
  .note {
    font-size: 13px;
    color: var(--muted);
    line-height: 1.5;
  }
  p {
    margin: 18px 0 0;
  }
  .note,
  .history {
    border-top: 1px solid var(--line);
  }
  .note {
    padding: 13px 20px;
  }
  h3 {
    margin: 14px 0 8px;
    font-size: 15px;
  }
  .history {
    max-height: 360px;
    overflow-y: auto;
  }
  .timeline select {
    max-width: 100%;
  }
  .history button {
    display: grid;
    align-items: center;
    grid-template-columns: minmax(0, 1.5fr) 1fr 48px;
    gap: 8px;
    min-height: 32px;
    width: 100%;
    border: 0;
    background: none;
    padding: 4px 0;
    border-radius: 4px;
  }
  .history span:first-child {
    text-align: left;
    text-wrap: balance;
    overflow-wrap: anywhere;
    font-family: 'IBM Plex Sans', sans-serif;
  }
  .history button.now,
  .history button:hover {
    color: var(--accent);
  }
  .history span:last-child {
    text-align: right;
  }
  .history button div {
    position: relative;
    background: var(--line);
    height: 8px;
  }
  .history i {
    display: block;
    height: 100%;
    background: var(--win);
  }
  .history i.loss {
    background: var(--loss);
  }
  .history button div:after {
    content: '';
    position: absolute;
    left: 50%;
    top: -2px;
    height: 12px;
    border-left: 1px solid var(--ink);
  }
  @media (max-width: 920px) {
    .body {
      grid-template-columns: minmax(0, 1fr);
    }
    aside {
      border: 0;
      border-top: 1px solid var(--line);
    }
    .main {
      padding: 15px;
    }
    .timeline {
      margin-left: 0;
    }
  }
  @media (max-width: 540px) {
    .timeline button:not(.play) {
      flex: 1 1 45%;
      padding: 6px;
      text-wrap: balance;
    }
    .plot {
      margin-left: 36px;
      height: 320px;
    }
    .zone {
      padding: 8px 6px;
      font-size: 12px;
    }
    .crest :global(img),
    .crest :global(svg),
    .crest.small :global(img),
    .crest.small :global(svg) {
      width: 20px;
      height: 20px;
    }
    .crest.active :global(img),
    .crest.active :global(svg) {
      width: 26px;
      height: 26px;
    }
    .rule {
      font-size: 10px;
    }
    .y span {
      right: calc(100% + 4px);
    }
    .timeline button {
      padding: 0 6px;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .crest {
      transition: none;
    }
  }
</style>
