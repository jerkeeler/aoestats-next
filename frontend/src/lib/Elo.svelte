<script lang="ts">
  import { band } from './filters';
  import { interval } from './interval';
  import type { Row } from './server/stats';
  let { rows, cuts }: { rows: Row[]; cuts: number[] } = $props();
  const maxShare = $derived(Math.max(1, ...rows.map((r) => r.share)));
  let sorted = $derived([...rows].sort((a, b) => Number(a.name) - Number(b.name)));
</script>

<section class="panel elo">
  <div class="bar">
    <h2>Win rate by Elo</h2>
    <small><a href="/faq#confidence">95% confidence interval</a></small>
  </div>
  <div class="row axis">
    <span>Match Elo</span>
    <div><span>0%</span><span>50%</span><span>100%</span></div>
    <span>Win rate</span><span>Picks</span>
  </div>
  {#each sorted.filter((r) => r.picks) as r}
    {@const [lo, hi] = interval(r.wins, r.picks)}
    {@const name = band(Number(r.name), cuts).replace(' to ', '–')}
    <div
      class="row"
      class:loss={r.rate < 50}
      title="{r.wins} {r.wins === 1 ? 'win' : 'wins'} from {r.picks} {r.picks === 1
        ? 'pick'
        : 'picks'} · 95% confidence interval {lo.toFixed(1)}–{hi.toFixed(1)}%"
    >
      <span>{name}</span>
      <div class="range">
        <i style:left={lo + '%'} style:width={hi - lo + '%'}></i><b style:left={r.rate + '%'}></b>
      </div>
      <strong>{r.rate.toFixed(1)}%</strong>
      <span>{r.picks.toLocaleString('en-US')}</span>
    </div>
  {/each}
  <p>Wider intervals indicate more uncertainty in the win rate.</p>
</section>
<section class="panel elo pick-chart">
  <div class="bar shares">
    <h2>Pick rate by Elo</h2>
    <small>Share of player picks</small>
  </div>
  <div class="row axis">
    <span>Match Elo</span>
    <div><span>0%</span><span>{maxShare.toFixed(1)}%</span></div>
    <span>Pick rate</span><span>Picks</span>
  </div>
  {#each sorted as r}
    {@const name = band(Number(r.name), cuts).replace(' to ', '–')}
    <div
      class="row pick"
      title={r.picks.toLocaleString('en-US') +
        ' of ' +
        r.population?.toLocaleString('en-US') +
        (r.population === 1 ? ' pick' : ' picks')}
    >
      <span>{name}</span>
      <div class="meter"><i style:width={(100 * r.share) / maxShare + '%'}></i></div>
      <strong>{r.share.toFixed(2)}%</strong>
      <span>{r.picks.toLocaleString('en-US')}</span>
    </div>
  {/each}
  <p>Each band uses all civilization picks at that Elo.</p>
</section>

<style>
  .pick {
    --tone: var(--accent);
  }
  .meter {
    position: relative;
    height: 8px;
    border-radius: 3px;
    background: var(--surface-2);
  }
  .meter i {
    left: 0;
    opacity: 1;
    height: 100%;
  }
  .elo {
    container-type: inline-size;
    padding: 0 14px;
    --tone: var(--win);
  }
  .bar {
    padding-inline: 0;
  }
  small a {
    color: inherit;
    text-decoration: underline dotted;
    text-underline-offset: 3px;
  }
  small a:hover {
    color: var(--accent);
  }
  small,
  p {
    color: var(--muted);
    font: 12px 'IBM Plex Sans';
  }
  .row {
    display: grid;
    grid-template-columns: 110px 1fr 66px 54px;
    gap: 10px;
    align-items: center;
    height: 31px;
    text-align: right;
    font: 13px 'IBM Plex Mono';
  }
  .row > span:first-child {
    text-align: left;
  }
  .axis {
    font: 12px 'IBM Plex Sans';
    color: var(--ink-2);
  }
  .axis div {
    display: flex;
    justify-content: space-between;
  }
  .loss {
    --tone: var(--loss);
  }
  strong {
    color: var(--tone);
  }
  .range {
    position: relative;
    background: var(--line);
    height: 1px;
  }
  .range:before,
  i,
  b {
    content: '';
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    background: var(--tone);
  }
  .range:before {
    left: 50%;
    height: 31px;
    width: 1px;
    background: var(--axis);
  }
  i {
    height: 6px;
    border-radius: 4px;
    opacity: 0.48;
  }
  b {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    transform: translate(-50%, -50%);
  }
  @container (max-width: 440px) {
    .row {
      grid-template-columns: 85px 1fr 52px 42px;
      gap: 6px;
      font-size: 11px;
    }
    .axis {
      font-size: 10px;
    }
    h2 {
      font-size: 17px;
    }
    small {
      font-size: 11px;
    }
    .bar {
      flex-wrap: wrap;
    }
    .bar {
      gap: 5px;
    }
  }
  @container (max-width:320px) {
    .row {
      grid-template-columns: 74px 1fr 42px 40px;
      gap: 4px;
      font-size: 10px;
    }
    .axis div span:nth-child(2):not(:last-child) {
      display: none;
    }
  }
</style>
