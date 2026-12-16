<script lang="ts">
  import { brackets } from './navigation';
  let { min, max, cuts }: { min: number | null; max: number | null; cuts: number[] } = $props();
  function apply(e: MouseEvent, lo: string, hi: string) {
    const form = (e.currentTarget as HTMLButtonElement).form!;
    for (const [key, value] of Object.entries({ min: lo, max: hi })) {
      (form.elements.namedItem(key) as HTMLInputElement).value = value;
    }
    const splits = form.elements.namedItem('cuts') as HTMLInputElement | null;
    if (splits) splits.disabled = true;
    form.requestSubmit();
    if (splits) splits.disabled = false;
  }
</script>

<div class="presets" role="group" aria-label="Elo presets">
  <span>Quick Elo</span>
  {#each brackets as [name, lo, hi]}
    <button
      type="button"
      title={lo && hi ? 'Above ' + lo + ' through ' + hi + ' Elo' : name}
      aria-pressed={!cuts.length && String(min ?? '') === lo && String(max ?? '') === hi}
      onclick={(e) => apply(e, lo, hi)}
    >
      {name}
    </button>
  {/each}
</div>

<style>
  .presets {
    display: flex;
    align-items: center;
    gap: 6px;
    flex: 0 0 100%;
    grid-column: 1/-1;
    flex-wrap: wrap;
  }
  span {
    color: var(--muted);
    font-size: 13px;
    margin-right: 5px;
  }
  button {
    font:
      12px 'IBM Plex Mono',
      monospace;
    border: 1px solid var(--line);
    background: var(--surface-2);
    color: var(--ink-2);
    border-radius: 6px;
    padding: 4px 10px;
  }
  button:hover,
  button[aria-pressed='true'] {
    color: var(--accent);
    border-color: var(--accent);
    background: rgb(var(--c-accent) / 0.08);
  }
  @media (max-width: 620px) {
    .presets {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
    }
    span {
      grid-column: 1/-1;
    }
    button {
      padding: 8px 1px;
    }
  }
</style>
