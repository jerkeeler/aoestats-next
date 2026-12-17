<script lang="ts">
  import { comparisons, minimumGames, minimumPlayers, type Curve } from './mastery';
  import { displayName } from './filters';
  import MasteryCurve from './MasteryCurve.svelte';
  import MasteryRanking from './MasteryRanking.svelte';

  let {
    curves,
    updated,
    detail,
    query,
  }: { curves: Curve[]; updated: string; detail: string; query: string } = $props();
  let rows = $derived(comparisons(curves));
  let curve = $derived(curves.find((c) => c.name === detail));
</script>

<section class="panel" id="mastery" aria-labelledby="mastery-heading">
  <div class="bar">
    <div>
      <h2 id="mastery-heading">Civilization mastery</h2>
      <p>
        {detail
          ? 'Win rate by previous observed games with ' + displayName(detail)
          : 'Win rate by previous observed games with the same civilization'} ·
        <a href="/faq#mastery">How it works ↗</a>
      </p>
    </div>
    {#if detail}<a href="/insights{query}#mastery">Compare civilizations →</a>{/if}
  </div>
  <p class="explanation">
    We may have missed earlier games. Each group can include different players, so the gaps can’t tell you how
    much practice will improve your results.
  </p>
  {#if detail && curve}
    <MasteryCurve {curve} />
  {:else if !detail && rows.length}
    <MasteryRanking {rows} {query} />
  {:else}
    <p class="empty">
      Too few games or players for this comparison. Try more maps, a wider Elo range or all patches.
    </p>
  {/if}
  <div class="note">
    <span>
      Minimum {minimumGames} games and {minimumPlayers} players per group. 50+ means more than 50 prior games.
    </span>
    <span>Updated {updated.slice(0, 10)} {updated.slice(11, 16)} UTC</span>
  </div>
</section>

<style>
  .bar,
  .note {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    justify-content: space-between;
  }
  .bar > a {
    font-size: 14px;
  }
  p {
    font-size: 14px;
    color: var(--ink-2);
    margin: 4px 0 0;
  }
  .explanation {
    padding: 0 18px 14px;
    margin: 0;
  }
  .note,
  .empty {
    border-top: 1px solid var(--line);
    padding: 10px 18px;
  }
  .note {
    font-size: 12px;
    color: var(--muted);
  }
  .empty {
    padding-block: 26px;
    text-align: center;
  }
</style>
