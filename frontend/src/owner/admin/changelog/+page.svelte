<script lang="ts">
  import MarkdownField from './MarkdownField.svelte';
  let { data, form } = $props();
</script>

<svelte:head>
  <title>Changelog · aoestats admin</title>
  <meta name="description" content="Write, preview and publish updates to the aoestats changelog." />
  <meta name="robots" content="noindex,nofollow" />
</svelte:head>
<main class="wrap">
  <div class="intro">
    <div>
      <div class="eyebrow">Administration</div>
      <h1>Changelog</h1>
    </div>
    <a href="https://aoestats.io/changelog" rel="noreferrer">View public changelog ↗</a>
  </div>
  {#if form}<p class="notice" role="status">{form.message}</p>{/if}
  <section class="panel">
    <h2>New entry</h2>
    {@render editor()}
  </section>
  <h2 class="section">Published entries <span>{data.entries.length}</span></h2>
  {#each data.entries as entry (entry.id)}
    <details class="panel" open={form?.savedId === entry.id}>
      <summary><time datetime={entry.released}>{entry.released}</time></summary>
      {@render editor(entry)}
      <details class="remove">
        <summary>Remove entry</summary>
        <form method="post">
          <input type="hidden" name="id" value={entry.id} />
          <input type="hidden" name="revision" value={entry.revision} />
          <label class="confirm">
            <input type="checkbox" name="confirm" value={entry.id} required />Permanently remove this entry
            from the public changelog
          </label>
          <button name="decision" value="remove">Confirm removal</button>
        </form>
      </details>
    </details>
  {:else}
    <p>No entries published yet.</p>
  {/each}
</main>
{#snippet editor(entry?: (typeof data.entries)[number])}
  <form method="post">
    {#if entry}
      <input type="hidden" name="id" value={entry.id} />
      <input type="hidden" name="revision" value={entry.revision} />
    {/if}
    <label>
      Release date<input
        type="date"
        name="released"
        max={data.today}
        required
        value={entry?.released ?? data.today}
      />
    </label>
    <MarkdownField source={entry?.markdown ?? ''} />
    <button name="decision" value={entry ? 'save' : 'publish'}>
      {entry ? 'Save changes' : 'Publish entry'}
    </button>
  </form>
{/snippet}

<style>
  .wrap {
    max-width: 820px;
  }
  .intro {
    flex-wrap: wrap;
    justify-content: space-between;
  }
  .panel,
  .notice {
    padding: 22px;
  }
  .notice {
    border-left: 3px solid var(--accent);
    background: var(--surface);
  }
  .section {
    margin: 30px 0 12px;
  }
  span {
    color: var(--muted);
    font-weight: 400;
    margin-left: 10px;
    font-size: 14px;
  }
  summary {
    cursor: pointer;
    font-weight: 600;
    color: var(--accent);
    overflow-wrap: anywhere;
  }
  form {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
    margin-top: 18px;
  }
  input[type='date'] {
    max-width: 220px;
  }
  button {
    justify-self: start;
    background: var(--accent);
    color: var(--bg);
    font-weight: 600;
    padding: 10px 18px;
    border-radius: 6px;
    border: 0;
  }
  .remove {
    border-top: 1px solid var(--line);
    margin-top: 20px;
    padding-top: 16px;
  }
  .remove summary {
    color: var(--loss);
  }
  .remove button {
    background: var(--loss);
  }
  .confirm {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .confirm input {
    width: 18px;
    height: 18px;
    flex: none;
  }
  @media (max-width: 600px) {
    .panel {
      padding: 16px;
    }
  }
</style>
