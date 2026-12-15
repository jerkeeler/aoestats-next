<script lang="ts">
  import Crest from './Crest.svelte';
  import { label } from './filters';
  import { comparisonWindow } from './insightSeries';
  let {
    rows,
    patches,
  }: { rows: { name: string; patch: string; picks: number; rate: number }[]; patches: string[] } = $props();
  let names = $derived([...new Set(rows.map((r) => r.name))]);
  let choice = $state('');
  let selected = $derived(choice || names[0]);
</script>

<section class="panel">
  <div class="bar">
    <h2>Win rate by patch</h2>
    {#if names.length > 1}<div class="entity">
        <Crest name={selected} /><select aria-label="Compare civilization" bind:value={choice}>
          {#each names as n}<option value={n}>{label(n)}</option>{/each}
        </select>
      </div>{/if}
  </div>
  {#each comparisonWindow(patches, 'all') as patch}
    {@const row = rows.find((r) => r.name === selected && r.patch === patch)}
    {#if row}
      <div class="trend">
        <span>{patch}</span>
        <div><i style:width={row.rate + '%'} class:loss={row.rate < 50}></i></div>
        <b>{row.rate.toFixed(1)}%</b><small>{row.picks.toLocaleString('en-US')} picks</small>
      </div>
    {/if}
  {/each}
</section>

<style>
  select {
    max-width: 210px;
  }
  .trend {
    display: grid;
    grid-template-columns: 70px 1fr 60px 100px;
    gap: 10px;
    align-items: center;
    padding: 11px 18px;
    border-top: 1px solid var(--line);
    font: 13px 'IBM Plex Mono';
  }
  .trend div {
    background: var(--surface-2);
    position: relative;
  }
  .trend i {
    display: block;
    height: 13px;
    background: var(--win);
  }
  .trend i.loss {
    background: var(--loss);
  }
  .trend div:after {
    content: '';
    position: absolute;
    left: 50%;
    height: 19px;
    top: -3px;
    border-left: 1px solid var(--ink);
  }
  .trend small {
    text-align: right;
    color: var(--ink-2);
  }
  @media (max-width: 540px) {
    .trend {
      grid-template-columns: 56px 1fr 45px;
    }
    .trend small {
      display: none;
    }
  }
</style>
