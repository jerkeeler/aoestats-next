<script module lang="ts">
  export const previewSize = 10;
</script>

<script lang="ts">
  import { tick } from 'svelte';

  let {
    expanded = $bindable(),
    controls,
    count,
    label,
    perBand = false,
  }: {
    expanded: boolean;
    controls: string;
    count: number;
    label: string;
    perBand?: boolean;
  } = $props();

  async function toggle(event: MouseEvent & { currentTarget: HTMLButtonElement }) {
    const panel = event.currentTarget.closest('section');
    expanded = !expanded;
    await tick();
    if (!expanded && panel && panel.getBoundingClientRect().top < 0) panel.scrollIntoView({ block: 'start' });
  }
</script>

<button class="expand" aria-controls={controls} aria-expanded={expanded} onclick={toggle}>
  {#if expanded}Show top {previewSize}{perBand ? ' per band' : ''}
  {:else}Show all {count} {perBand ? 'results' : label}{/if}
  <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none">
    <path d="m3 6 5 5 5-5" stroke="currentColor" stroke-width="1.6" />
  </svg>
</button>

<style>
  .expand {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 12px;
    background: var(--surface-2);
    border: 0;
    border-top: 1px solid var(--line);
    color: var(--accent);
    font-size: 14px;
    font-weight: 600;
  }
  .expand:hover {
    color: var(--accent-hover);
  }
  .expand[aria-expanded='true'] svg {
    transform: rotate(180deg);
  }
</style>
