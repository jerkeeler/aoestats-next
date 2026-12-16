<script lang="ts">
  import { untrack } from 'svelte';
  import { intervals, recentDates, type DateRange } from './time';

  let {
    patch,
    patches,
    range,
    patchName,
  }: {
    patch: string;
    patches: string[];
    range: DateRange | null;
    patchName: (id: string) => string;
  } = $props();
  // The parent keys the form by the applied filters, so drafts survive toggling.
  let selected = $state(untrack(() => (range ? 'dates' : patch)));
  let dates = $state(untrack(() => (range ? { from: range.from, to: range.to } : recentDates(30))));
  let interval = $state(untrack(() => range?.interval ?? 'week'));
</script>

<label class="patch-filter">
  Patch or dates
  <select name={selected === 'dates' ? undefined : 'patch'} bind:value={selected}>
    <option value="dates">Date range</option>
    <option value="all">All patches</option>
    {#each patches as num}<option value={num}>{patchName(num)}</option>{/each}
  </select>
</label>
{#if selected === 'dates'}
  <div class="dates">
    <label>From (UTC)<input type="date" name="from" required bind:value={dates.from} max={dates.to} /></label>
    <label>
      Through (UTC)<input type="date" name="to" required bind:value={dates.to} min={dates.from} />
    </label>
    <label>
      Group by
      <select name="interval" bind:value={interval}>
        {#each Object.entries(intervals) as [id, text]}
          <option value={id}>{text[0].toUpperCase() + text.slice(1)}</option>
        {/each}
      </select>
    </label>
    <div class="shortcuts" role="group" aria-label="Recent dates">
      {#each [7, 30, 90, 365] as days}
        <button type="button" onclick={() => (dates = recentDates(days))}>Last {days} days</button>
      {/each}
    </div>
  </div>
{/if}

<style>
  .dates {
    display: flex;
    flex: 1 0 100%;
    grid-column: 1 / -1;
    gap: 12px;
    align-items: end;
    flex-wrap: wrap;
    padding: 12px;
    background: var(--surface-2);
    border-radius: 8px;
  }
  .dates label {
    min-width: 148px;
    flex: 1;
  }
  .shortcuts {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  button {
    border: 1px solid var(--axis);
    background: var(--surface);
    border-radius: 6px;
    padding: 0 10px;
    height: 36px;
    font-size: 13px;
  }
  button:hover {
    color: var(--accent);
    border-color: var(--accent);
  }
  @media (min-width: 1151px) {
    .dates {
      order: 1;
    }
  }
  @media (max-width: 850px) {
    .dates {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }
    .dates label {
      min-width: 0;
    }
    input {
      padding-inline: 4px;
      font-size: 13px;
    }
    .shortcuts {
      display: grid;
      grid-column: 1 / -1;
      grid-template-columns: 1fr 1fr;
    }
  }
  @media (max-width: 400px) {
    .dates {
      grid-template-columns: 1fr;
    }
  }
</style>
