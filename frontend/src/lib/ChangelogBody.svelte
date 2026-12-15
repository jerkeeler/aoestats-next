<script lang="ts">
  // Only pass HTML produced by renderChangelog.
  let { html }: { html: string } = $props();
</script>

<div class="changelog-body">{@html html}</div>

<style>
  .changelog-body {
    line-height: 1.65;
    overflow-wrap: anywhere;
    min-width: 0;
    margin-top: 10px;
  }
  .changelog-body :global(:is(h1, h2, h3, h4, h5, h6)) {
    font-size: 1.15em;
    margin: 1.25em 0 0.5em;
    letter-spacing: normal;
  }
  .changelog-body :global(:is(p, ul, ol, pre, blockquote)) {
    margin: 0.65em 0;
  }
  .changelog-body :global(:is(ul, ol)) {
    padding-inline-start: 1.4em;
  }
  .changelog-body :global(blockquote) {
    padding-inline-start: 1em;
    border-left: 3px solid var(--axis);
    color: var(--ink-2);
  }
  .changelog-body :global(code) {
    font:
      0.9em 'IBM Plex Mono',
      monospace;
    background: var(--surface-2);
    border-radius: 4px;
    padding: 0.1em 0.3em;
  }
  .changelog-body :global(pre) {
    overflow-x: auto;
    padding: 12px;
    background: var(--surface-2);
    border-radius: 6px;
  }
  .changelog-body :global(pre code) {
    padding: 0;
  }
  .changelog-body :global(img) {
    max-width: 100%;
    height: auto;
  }
  .changelog-body > :global(:first-child) {
    margin-top: 0;
  }
  .changelog-body > :global(:last-child) {
    margin-bottom: 0;
  }
</style>
