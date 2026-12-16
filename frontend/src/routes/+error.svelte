<script lang="ts">
  import '../app.css';
  import { page } from '$app/state';
  let heading = $derived(page.error?.message || 'Page unavailable');
</script>

<svelte:head>
  <title>{page.status} · {heading} · aoestats</title>
  <meta
    name="description"
    content={heading + '. Return to the Age of Empires II civilization rankings on aoestats.'}
  />
  <meta name="robots" content="noindex" />
</svelte:head>

<main class="wrap">
  <div class="intro">
    <div>
      <div class="eyebrow">aoestats / {page.status}</div>
      <h1>{heading}</h1>
    </div>
  </div>
  <a href="/">Return to civilization rankings</a>
</main>
