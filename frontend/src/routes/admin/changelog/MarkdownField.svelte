<script lang="ts">
  import ChangelogBody from '../../../lib/ChangelogBody.svelte';
  import { renderChangelog } from '../../../lib/changelog';

  let { source }: { source: string } = $props();
  let markdown = $derived(source);
</script>

<label>
  Changes (Markdown)
  <textarea
    name="changes"
    rows="7"
    maxlength="20000"
    required
    placeholder={'- **Added** a new map filter\n- Updated the [rankings](/)'}
    bind:value={markdown}></textarea>
</label>
{#if markdown.trim()}
  <section aria-label="Preview">
    <div class="eyebrow">Preview</div>
    <ChangelogBody html={renderChangelog(markdown)} />
  </section>
{/if}

<style>
  textarea {
    font:
      14px/1.6 'IBM Plex Mono',
      monospace;
    color: var(--ink);
    padding: 12px;
    border: 1px solid var(--axis);
    background: var(--bg);
    border-radius: 6px;
    resize: vertical;
    min-width: 0;
  }
  section {
    border-top: 1px solid var(--line);
    padding-top: 16px;
  }
</style>
