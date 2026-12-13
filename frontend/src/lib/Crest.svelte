<script lang="ts">
  import { label } from './filters';
  let { name, kind = 'civs', size = 32 }: { name: string; kind?: string; size?: number } = $props();
  const files = import.meta.glob('/static/*/*.webp', { query: '?url', import: 'default' });
  let folder = $derived(kind === 'opponent' ? 'civs' : kind);
</script>

{#if '/static/' + folder + '/' + name + '.webp' in files}
  <img width={size} height={size} src="/{folder}/{name}.webp" alt="" title={label(name)} />
{:else if folder === 'maps'}
  <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
    <path d="M16 1 31 16 16 31 1 16Z" fill="var(--surface-2)" stroke="var(--control)" />
    <path d="M7 19l6-8 4 6 3-4 5 6z" fill="var(--muted)" />
  </svg>
{:else if folder === 'civs'}
  <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
    <title>{label(name)}</title><path
      d="M3 5L16 1L29 5V15Q28 25 16 31Q3 25 3 15Z"
      fill="var(--surface-2)"
      stroke="var(--control)"
    /><text x="16" y="22" text-anchor="middle" fill="var(--ink-2)" font-size="19">?</text>
  </svg>
{/if}

<style>
  img,
  svg {
    object-fit: contain;
    flex: none;
    filter: drop-shadow(0 2px 2px #0002);
  }
</style>
