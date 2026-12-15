<script lang="ts">
  import { page } from '$app/state';
  import { plausibleEndpoint, plausibleScript } from '../lib/analytics';
  import { origin } from '../lib/navigation';

  let { children } = $props();
</script>

<svelte:head>
  {#if page.url.origin === origin}
    <!-- Privacy-friendly analytics by Plausible -->
    <script async data-plausible-endpoint={plausibleEndpoint} src={plausibleScript}></script>
  {/if}
</svelte:head>

{@render children()}
