<script lang="ts">
  import { clock, type DetailStats } from './ranked';
  import { label } from './filters';
  let { stats, detail }: { stats: DetailStats; detail: string } = $props();
</script>

<section
  class="panel metrics"
  aria-label={stats.kind === 'maps' ? 'Map statistics' : 'Civilization statistics'}
>
  {#if stats.kind === 'maps'}
    <div><small>Map play rate</small><strong>{stats.share.toFixed(2)}%</strong></div>
    <p>
      {stats.games.toLocaleString('en-US')} of {stats.total.toLocaleString('en-US')}
      {stats.total === 1 ? 'match' : 'matches'} across all maps
    </p>
  {:else}
    <div>
      <small>Pick rate</small><strong>{stats.share.toFixed(2)}%</strong><span>
        {stats.picks.toLocaleString('en-US')}
        {stats.picks === 1 ? 'pick' : 'picks'}
      </span>
    </div>
    <div>
      <small>Win rate rank</small><strong>#{stats.rank}</strong>
      {#if stats.movement}
        {@const m = stats.movement}
        <span class:win={m.change !== null && m.change > 0} class:loss={m.change !== null && m.change < 0}>
          {m.change === null
            ? 'No comparison'
            : m.change === 0
              ? 'No change'
              : (m.change > 0 ? '↑ ' : '↓ ') + Math.abs(m.change)}
          <small>{m.previous} → {m.patch}</small>
        </span>
      {/if}
    </div>
    <div><small>Average length</small><strong>{clock(stats.mean)}</strong><span>in-game</span></div>
    {#if !detail.startsWith('unknown-')}
      <a
        href={'https://aoe2techtree.net/#' + encodeURIComponent(label(detail))}
        target="_blank"
        rel="noopener noreferrer"
      >
        Tech tree ↗
      </a>
    {/if}
  {/if}
</section>

<style>
  .metrics {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 14px 36px;
    padding: 15px 20px;
    margin-bottom: 12px;
  }
  div {
    display: grid;
    grid-template-columns: auto auto;
    align-items: baseline;
    gap: 3px 12px;
  }
  small {
    grid-column: 1 / -1;
    color: var(--muted);
    font: 13px 'IBM Plex Sans';
  }
  strong {
    font: 600 20px 'IBM Plex Mono';
  }
  p,
  span {
    margin: 0;
    color: var(--ink-2);
    font-size: 14px;
  }
  span small {
    margin-left: 6px;
  }
  a {
    margin-left: auto;
    font-size: 15px;
  }
  .win {
    color: var(--win);
  }
  .loss {
    color: var(--loss);
  }
  @media (max-width: 650px) {
    .metrics {
      align-items: flex-start;
      padding: 12px 14px;
      gap: 12px 20px;
    }
    div {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    strong {
      font-size: 17px;
    }
    p,
    span,
    small {
      font-size: 12px;
    }
    span small {
      display: block;
      margin: 0;
    }
  }
</style>
