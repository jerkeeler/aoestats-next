<script lang="ts">
  import type { siteData } from './server/site';
  import { longDate } from './navigation';
  let {
    releases,
    selected = '',
    full = false,
    older = false,
  }: {
    releases: Awaited<ReturnType<typeof siteData>>['releases'];
    selected?: string;
    full?: boolean;
    older?: boolean;
  } = $props();
  let current = $derived(releases.find((p) => p.number === selected));
  let top = $derived(releases[0]);
  let show = $derived(
    full ? releases : top && !top.published ? [top] : current ? [current] : top ? [top] : [],
  );
</script>

{#if show.length}
  <div class="updates" class:full>
    {#each show as release}
      <div class="release">
        <b>
          {release === top && !older
            ? release.published
              ? 'Latest patch'
              : 'Collecting data for patch'
            : 'Patch'}
          {release.number}
        </b>
        {#if full && !release.published && (release !== top || older)}<small>Notes only</small>{/if}
        <time datetime={release.released}>{longDate(release.released)}</time>
        {#if release.description && full}<span>{release.description}</span>{/if}
        {#if release.url}<a href={release.url} target="_blank" rel="noreferrer">Official notes ↗</a>{/if}
      </div>
    {/each}
  </div>
{/if}

<style>
  .release {
    display: flex;
    align-items: baseline;
    gap: 6px 12px;
    flex-wrap: wrap;
    color: var(--muted);
    font-size: 13px;
  }
  b {
    font-weight: 500;
    color: var(--ink-2);
  }
  .full .release {
    padding: 12px 0;
    border-bottom: 1px solid var(--line);
    font-size: 15px;
  }
  .full .release:last-child {
    border: 0;
  }
  .full span {
    flex-basis: 100%;
    order: 3;
  }
  .full a {
    margin-left: auto;
  }
</style>
