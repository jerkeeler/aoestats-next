<script lang="ts">
  import { tick, untrack } from 'svelte';
  import {
    defaultDays,
    defaultRange,
    intervals,
    matchingPreset,
    presetDates,
    recentDays,
    type DateRange,
  } from './time';

  let {
    patch,
    patches,
    range,
    rolling,
    patchName,
  }: {
    patch: string;
    patches: string[];
    range: DateRange | null;
    rolling: boolean;
    patchName: (id: string) => string;
  } = $props();
  const standard = String(defaultDays);
  // The parent keys the form by the applied filters, so drafts survive toggling.
  let mode = $state(untrack(() => (range ? 'dates' : 'patch')));
  let selected = $state(untrack(() => patch || patches[0] || 'all'));
  let dates = $state(
    untrack(() => {
      const { from, to } = range ?? defaultRange();
      return { from, to };
    }),
  );
  let interval = $state(untrack(() => range?.interval ?? 'week'));
  // An empty preset shows the custom date fields.
  let preset = $state(untrack(() => (rolling || !range ? standard : (matchingPreset(dates) ?? ''))));
  // The default selection submits no dates, so its URL keeps following today.
  let pinned = $derived(preset !== standard || interval !== 'week');
  let presets = $state<HTMLSelectElement>();
  let first = $state<HTMLInputElement>();
  // Custom dates start from the dates on screen. Focus follows when one control replaces the other.
  async function choose(next: string) {
    const swapped = !next || !preset;
    preset = next;
    if (next) dates = presetDates(next);
    if (!swapped) return;
    await tick();
    (next ? presets : first)?.focus();
  }
</script>

<div class="period">
  <span id="period-label">Filter by</span>
  <div class="toggle" role="radiogroup" aria-labelledby="period-label">
    <label><input type="radio" value="dates" bind:group={mode} />By date</label>
    <label><input type="radio" value="patch" bind:group={mode} />By patch</label>
  </div>
</div>
{#if mode === 'dates'}
  <div class="dates" class:custom={!preset}>
    {#if preset}
      <label class="preset">
        Dates (UTC)
        <select bind:this={presets} value={preset} onchange={(e) => choose(e.currentTarget.value)}>
          <optgroup label="Through today">
            {#each recentDays as days}<option value={String(days)}>Last {days} days</option>{/each}
          </optgroup>
          <optgroup label="Complete calendar periods">
            {#each intervals as unit}<option value={unit}>Last {unit}</option>{/each}
          </optgroup>
          <option value="">Custom dates…</option>
        </select>
      </label>
      {#if pinned}
        <input type="hidden" name="from" value={dates.from} />
        <input type="hidden" name="to" value={dates.to} />
      {/if}
    {:else}
      <div class="between">
        <span id="custom-label">Dates (UTC)</span>
        <div class="pair" role="group" aria-labelledby="custom-label">
          <input
            type="date"
            name="from"
            aria-label="From"
            required
            bind:this={first}
            bind:value={dates.from}
            max={dates.to}
          />
          <i aria-hidden="true">–</i>
          <input type="date" name="to" aria-label="Through" required bind:value={dates.to} min={dates.from} />
          <button
            type="button"
            title="Back to quick dates"
            aria-label="Back to quick dates"
            onclick={() => choose(standard)}
          >
            ×
          </button>
        </div>
      </div>
    {/if}
    <label class="group">
      Group by
      <select name={pinned ? 'interval' : undefined} bind:value={interval}>
        {#each intervals as unit}
          <option value={unit}>{unit[0].toUpperCase() + unit.slice(1)}</option>
        {/each}
      </select>
    </label>
  </div>
{:else}
  <label class="patch-filter">
    Patch
    <select name="patch" bind:value={selected}>
      <option value="all">All patches</option>
      {#each patches as num}<option value={num}>{patchName(num)}</option>{/each}
    </select>
  </label>
{/if}

<style>
  .period,
  .between {
    display: grid;
    gap: 5px;
    font-size: 13px;
    color: var(--ink-2);
  }
  .toggle,
  .pair {
    display: flex;
    align-items: center;
    height: 36px;
    border: 1px solid var(--axis);
    border-radius: 6px;
    background: var(--bg);
  }
  .toggle {
    padding: 3px;
    gap: 2px;
  }
  .toggle label {
    display: flex;
    flex: 1;
    align-items: center;
    justify-content: center;
    min-width: 0;
    height: 100%;
    padding: 0 10px;
    border-radius: 4px;
    font-size: 14px;
    white-space: nowrap;
    position: relative;
  }
  .toggle label:hover {
    color: var(--ink);
  }
  .toggle label:has(:checked) {
    color: var(--accent);
    background: rgb(var(--c-accent) / 0.12);
    box-shadow: inset 0 0 0 1px rgb(var(--c-accent) / 0.55);
  }
  .toggle label:has(:focus-visible) {
    outline: 2px solid var(--accent);
    outline-offset: 1px;
  }
  .toggle input {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    margin: 0;
    opacity: 0;
    cursor: pointer;
  }
  .dates {
    display: flex;
    flex: none;
    align-items: end;
    gap: 12px;
    min-width: 0;
  }
  /* Safari sizes the group from these widths. A basis below a label's minimum overlaps the next field. */
  label.preset,
  label.group,
  .between {
    flex: none;
    min-width: 0;
  }
  label.preset {
    width: 150px;
  }
  label.group {
    width: 112px;
  }
  .between {
    width: 310px;
  }
  .pair:focus-within {
    border-color: var(--accent);
  }
  .pair input {
    flex: 1;
    height: 100%;
    padding: 0 6px;
    border: 0;
    background: none;
    outline: 0;
  }
  .pair i {
    color: var(--muted);
    font-style: normal;
  }
  .pair button {
    flex: 0 0 28px;
    height: 100%;
    padding: 0;
    border: 0;
    border-left: 1px solid var(--line);
    background: none;
    color: var(--muted);
    font-size: 18px;
    line-height: 1;
  }
  .pair button:hover {
    color: var(--ink);
  }
  @media (max-width: 1297px) {
    .period,
    .dates {
      grid-column: span 2;
    }
    .dates.custom {
      grid-column: 1 / -1;
    }
    label.preset,
    label.group {
      flex: 1 1 0;
      width: auto;
    }
    .between {
      flex: 3 1 0;
      width: auto;
    }
  }
  @media (min-width: 851px) and (max-width: 1297px) {
    .period:has(+ .dates.custom) {
      grid-column: span 4;
    }
  }
  @media (max-width: 850px) {
    .period,
    .dates {
      grid-column: 1 / -1;
    }
    .dates {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }
    .dates label {
      grid-column: auto;
    }
    .dates.custom > * {
      grid-column: 1 / -1;
    }
  }
</style>
