<script lang="ts">
  import { untrack } from 'svelte';
  import { intervals, previousPeriod, recentDates, type DateRange } from './time';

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
  const calendar = ['week', 'month', 'quarter', 'year'] as const;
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
    <label>
      Quick dates
      <select
        onchange={(e) => {
          const picker = e.currentTarget;
          const preset = picker.value;
          if (!preset) return;
          const unit = calendar.find((key) => key === preset);
          dates = unit ? previousPeriod(unit) : recentDates(Number(preset));
          picker.value = '';
        }}
      >
        <option value="">Choose dates…</option>
        <optgroup label="Through today">
          {#each [7, 30, 90, 365] as days}<option value={days}>Last {days} days</option>{/each}
        </optgroup>
        <optgroup label="Complete calendar periods">
          {#each calendar as unit}<option value={unit}>Last {unit}</option>{/each}
        </optgroup>
      </select>
    </label>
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
  }
  @media (max-width: 400px) {
    .dates {
      grid-template-columns: 1fr;
    }
  }
</style>
