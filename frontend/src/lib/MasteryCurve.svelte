<script lang="ts">
  import { priorGames, winScale, type Curve } from './mastery';
  import { displayName } from './filters';
  let { curve }: { curve: Curve } = $props();
  let active = $state<number | null>(null);
  let scale = $derived(winScale([curve.overall, ...curve.points.flatMap((p) => (p ? [p.low, p.high] : []))]));
  const x = (i: number) => ((i + 0.5) * 100) / priorGames.length + '%';
  const y = (v: number) => 100 - scale.position(v) + '%';
</script>

<div class="curve">
  <div class="chart">
    <div class="legend">
      <span>Win rate</span><span>95% interval</span><span>Overall {curve.overall.toFixed(1)}%</span>
    </div>
    {#if curve.points.some(Boolean)}
      <div class="plot">
        {#each scale.ticks as tick}
          <div class="rule" style:top={y(tick)}><span>{tick}%</span></div>
        {/each}
        <svg width="100%" height="100%" aria-hidden="true">
          <line
            x1="0"
            x2="100%"
            y1={y(curve.overall)}
            y2={y(curve.overall)}
            stroke="var(--tier)"
            stroke-dasharray="5 4"
          />
          {#each curve.points as point, i}
            {@const previous = curve.points[i - 1]}
            {#if point}
              {#if previous}
                <line
                  x1={x(i - 1)}
                  x2={x(i)}
                  y1={y(previous.rate)}
                  y2={y(point.rate)}
                  stroke="var(--accent)"
                  stroke-width="2.5"
                />
              {/if}
              <line
                x1={x(i)}
                x2={x(i)}
                y1={y(point.low)}
                y2={y(point.high)}
                stroke="var(--accent)"
                opacity="0.32"
                stroke-linecap="round"
                stroke-width="9"
              />
              <circle
                cx={x(i)}
                cy={y(point.rate)}
                r={active === i ? 7 : 5}
                fill="var(--accent)"
                stroke="var(--surface)"
                stroke-width="2"
              />
              <text x={x(i)} y={y(point.high)} dy="-12" text-anchor="middle">{point.rate.toFixed(1)}%</text>
            {/if}
          {/each}
        </svg>
        {#each priorGames as label, i}
          {@const point = curve.points[i]}
          <span class="label" style:left={x(i)}>{label}</span>
          {#if point}
            <button
              class="band"
              class:active={active === i}
              style:left={x(i)}
              style:width={100 / priorGames.length + '%'}
              aria-label={label + ' prior games, ' + point.rate.toFixed(1) + '% win rate'}
              aria-describedby={active === i ? 'mastery-tooltip' : undefined}
              onpointerenter={(e) => {
                if (e.pointerType !== 'touch') active = i;
              }}
              onpointerleave={(e) => {
                if (e.pointerType !== 'touch' && active === i) active = null;
              }}
              onfocus={() => (active = i)}
              onblur={() => {
                if (active === i) active = null;
              }}
              onclick={() => (active = i)}
              onkeydown={(e) => {
                if (e.key === 'Escape') active = null;
              }}
            ></button>
            {#if active === i}
              <div
                id="mastery-tooltip"
                role="tooltip"
                class:below={point.rate >= 50}
                style:left={'clamp(108px, ' + x(i) + ', 100% - 108px)'}
              >
                <strong>{label} prior games · {point.rate.toFixed(1)}% WR</strong>
                <span>95% CI {point.low.toFixed(1)}%–{point.high.toFixed(1)}%</span>
              </div>
            {/if}
          {/if}
        {/each}
      </div>
      <div class="caption">Previous observed games with {displayName(curve.name)}</div>
    {:else}
      <p>Too few games or players to show a win rate for any group.</p>
    {/if}
  </div>
  <table aria-label="Win rate by prior games">
    <thead><tr><th>Prior games</th><th>Win rate</th><th>Games</th><th>Players</th></tr></thead>
    <tbody>
      {#each curve.points as point, i}
        <tr>
          <td>{priorGames[i]}</td>
          {#if point}
            <td>
              <strong>{point.rate.toFixed(1)}%</strong><span>
                {point.low.toFixed(1)}–{point.high.toFixed(1)}%
              </span>
            </td>
          {:else}
            <td class="missing" title="Insufficient data">—</td>
          {/if}
          <td>{curve.samples[i].games.toLocaleString('en-US')}</td>
          <td>{curve.samples[i].players.toLocaleString('en-US')}</td>
        </tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  .curve {
    display: grid;
    grid-template-columns: 1.5fr minmax(410px, 1fr);
    border-top: 1px solid var(--line);
  }
  .chart {
    padding: 16px 18px 12px;
    min-width: 0;
  }
  .legend {
    display: flex;
    gap: 6px 18px;
    flex-wrap: wrap;
    align-items: center;
    font-size: 13px;
    color: var(--ink-2);
  }
  .legend span {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .legend span::before {
    content: '';
    width: 17px;
    border-top: 3px solid var(--accent);
  }
  .legend span:nth-child(2)::before {
    opacity: 0.4;
    border-width: 8px;
    border-radius: 3px;
  }
  .legend span:last-child::before {
    border-top: 2px dashed var(--tier);
  }
  .plot {
    height: 186px;
    margin: 12px 0 30px 34px;
    position: relative;
    font: 12px 'IBM Plex Mono';
    color: var(--muted);
  }
  .rule {
    position: absolute;
    width: 100%;
    border-top: 1px solid var(--line);
  }
  .rule span {
    position: absolute;
    right: calc(100% + 7px);
    transform: translateY(-50%);
  }
  svg {
    position: relative;
    overflow: visible;
  }
  text {
    fill: var(--ink);
    paint-order: stroke;
    stroke: var(--surface);
    stroke-width: 4px;
    font-weight: 600;
  }
  .label {
    position: absolute;
    top: 100%;
    transform: translateX(-50%);
    color: var(--ink-2);
  }
  .band {
    position: absolute;
    top: 0;
    height: 100%;
    transform: translateX(-50%);
    border: 0;
    background: transparent;
    cursor: crosshair;
  }
  .band.active {
    background: rgb(var(--c-accent) / 0.07);
  }
  [role='tooltip'] {
    position: absolute;
    top: 4px;
    z-index: 1;
    transform: translateX(-50%);
    pointer-events: none;
    padding: 9px 12px;
    background: var(--surface-2);
    border: 1px solid var(--axis);
    border-radius: 6px;
    box-shadow: var(--shadow-pop);
    color: var(--ink-2);
    font: 13px/1.5 'IBM Plex Sans';
    white-space: nowrap;
  }
  [role='tooltip'].below {
    top: auto;
    bottom: 4px;
  }
  [role='tooltip'] strong {
    display: block;
    color: var(--ink);
  }
  .caption {
    text-align: center;
    font-size: 13px;
    color: var(--muted);
  }
  table {
    border-left: 1px solid var(--line);
  }
  th {
    border-top: 0;
  }
  td strong {
    color: var(--accent);
    font-weight: 600;
  }
  td span {
    display: block;
    font-size: 11px;
    color: var(--muted);
  }
  .missing {
    color: var(--muted);
  }
  @media (max-width: 870px) {
    .curve {
      grid-template-columns: 1fr;
    }
    table {
      border-left: 0;
    }
  }
  @media (max-width: 520px) {
    .chart {
      padding: 12px;
    }
    .legend {
      gap: 6px 10px;
      font-size: 11px;
    }
    .plot {
      font-size: 11px;
    }
    td,
    th {
      padding: 7px 5px;
      font-size: 11px;
    }
    td span {
      font-size: 10px;
    }
  }
</style>
