<script lang="ts">
  import { band, displayName } from './filters';
  import { tick } from 'svelte';
  import { byWinRate } from './ranked';
  import type { Pair, Row } from './server/stats';
  import Crest from './Crest.svelte';
  let { pairs, rows, query, cuts }: { pairs: Pair[]; rows: Row[]; query: string; cuts: number[] } = $props();
  let limit = $state(0),
    detailed = $state(false),
    selected = $state(''),
    bucket = $state(-1);
  let names = $derived(byWinRate(rows, bucket).map((r) => r.name));
  let visible = $derived.by(() => {
    if (!limit) return names;
    // Keep a focused civ in the grid without moving it ahead of higher win rates.
    if (names.indexOf(selected) >= limit) return [...names.slice(0, limit - 1), selected];
    return names.slice(0, limit);
  });
  let fitted = $derived(!limit && !detailed && visible.length > 10);
  let matrix = $derived.by(() => {
    const cells = new Map<string, { n: number; w: number }>();
    for (const p of pairs) {
      if (bucket !== -1 && bucket !== p.bucket) continue;
      const k = p.name + '/' + p.opponent,
        c = cells.get(k) ?? { n: 0, w: 0 };
      c.n += p.pairs;
      c.w += p.wins;
      cells.set(k, c);
    }
    return cells;
  });
  let x = $state(1),
    y = $state(0);
  let grid: HTMLDivElement;
  let a = $derived(visible[y]),
    b = $derived(visible[x] ?? visible[0]);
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
    const above = rect.top > 155;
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
    x = y === 0 && visible.length > 1 ? 1 : 0;
    grid.scrollTo(0, 0);
    if (y && !fitted) grid.querySelector(`[data-pos="${y}-0"]`)?.scrollIntoView({ block: 'nearest' });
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
<section class="panel heat" id="matchups">
  <div class="bar">
    <div>
      <h2>Head-to-head</h2>
      <p>Row win rate against each opponent · Highest overall win rates first</p>
    </div>
    <div class="tools">
      {#if cuts.length}<select aria-label="Matchup Elo" bind:value={bucket} onchange={reset}>
          <option value={-1}>All Elo bands</option>{#each [...new Set(rows.map((r) => r.bucket))] as k}<option
              value={k}
            >
              {band(k, cuts)}
            </option>{/each}
        </select>{/if}
      {#if !limit && visible.length > 10}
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
        <option value={10}>Top 10 by win rate</option><option value={20}>Top 20 by win rate</option><option
          value={0}
        >
          All civilizations
        </option>
      </select>
    </div>
  </div>
  <div class="scale">
    {#if a && b}
      <div class="duel">
        <a href="/civs/{encodeURIComponent(a)}{query}"><Crest name={a} size={24} />{displayName(a)}</a>
        <small>vs</small>
        <a href="/civs/{encodeURIComponent(b)}{query}"><Crest name={b} size={24} />{displayName(b)}</a>
        {#if current}<strong>{((100 * current.w) / current.n).toFixed(1)}%</strong><small>
            {current.w}W · {current.n - current.w}L
          </small>{:else}<small>No data</small>{/if}
      </div>
    {/if}
    <small>25% <i></i> 75% · Faded below 20 pairings</small>
  </div>
  <div class="matrix" onscroll={hide} class:fitted style:--count={visible.length} bind:this={grid}>
    <table aria-label="Civilization head-to-head win rates">
      <thead>
        <tr>
          <th>{fitted ? visible.length + ' civs' : 'Playing as'}</th>{#each visible as n, j}<th
              class:lit={j === x}
            >
              <a href="/civs/{encodeURIComponent(n)}{query}" aria-label={displayName(n)}>
                <Crest name={n} />
              </a>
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
            {#each visible as opp, j}
              {@const cell = matrix.get(name + '/' + opp)}
              {@const pct = cell ? (100 * cell.w) / cell.n : 50}
              <td>
                <button
                  tabindex={i === y && j === (visible.length === 1 ? 0 : x) ? 0 : -1}
                  data-pos="{i}-{j}"
                  class:active={i === y && j === x}
                  class:empty={!cell}
                  class:faded={cell && cell.n < 20}
                  style:--color={pct >= 50 ? 'var(--win)' : 'var(--loss)'}
                  style:--amount={Math.min(1, Math.abs(pct - 50) / 25)}
                  aria-label="{displayName(name)} vs {displayName(opp)}, {cell
                    ? pct.toFixed(1) + '%, ' + cell.n + ' pairings'
                    : 'no data'}"
                  onkeydown={(e) => move(e, i, j)}
                  aria-describedby={tip && i === y && j === x ? 'matchup-tooltip' : undefined}
                  onclick={(e) => inspect(e.currentTarget, i, j)}
                  onfocus={(e) => inspect(e.currentTarget, i, j)}
                  onblur={hide}
                  onmousemove={(e) => inspect(e.currentTarget, i, j)}
                  onpointerleave={(e) => {
                    if (e.pointerType === 'mouse' && e.currentTarget === anchor) hide();
                  }}
                >
                  {#if !fitted}{#if cell}{pct.toFixed(0)}%{:else}<span>–</span>{/if}{/if}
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
      id="matchup-tooltip"
      role="tooltip"
      class:above={tip.above}
      style:left={tip.left + 'px'}
      style:top={tip.top + 'px'}
    >
      <div class="side">
        <Crest name={a} size={25} />{displayName(a)}
        {#if current}<strong>{((100 * current.w) / current.n).toFixed(1)}%</strong>{/if}
      </div>
      <div class="side">
        <Crest name={b} size={25} />{displayName(b)}
        {#if current}<strong>{((100 * (current.n - current.w)) / current.n).toFixed(1)}%</strong>{/if}
      </div>
      {#if current}
        <div class="split"><span style:width={(100 * current.w) / current.n + '%'}></span></div>
        <small>
          {current.w}W · {current.n - current.w}L
          <span>{current.n.toLocaleString('en-US')} {current.n === 1 ? 'pairing' : 'pairings'}</span>
        </small>
      {:else}<small>No pairings for these filters</small>{/if}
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
      padding: 4px;
    }
    .duel {
      font-size: 12px;
      gap: 4px;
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
