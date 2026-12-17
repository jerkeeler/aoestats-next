<script lang="ts">
  import type { Snippet } from 'svelte';

  let { title, children }: { title: string; children: Snippet } = $props();
</script>

<details>
  <summary class="bar">
    <h2>{title}</h2>
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 16 16" fill="none">
      <path d="m3 6 5 5 5-5" stroke="currentColor" stroke-width="1.6" />
    </svg>
  </summary>
  {@render children()}
</details>

<style>
  summary {
    cursor: pointer;
    list-style: none;
    color: var(--accent);
  }
  summary::-webkit-details-marker {
    display: none;
  }
  summary:hover {
    background: var(--surface-2);
  }
  summary:focus-visible {
    outline-offset: -3px;
  }
  details[open] svg {
    transform: rotate(180deg);
  }
</style>
