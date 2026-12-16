<script lang="ts">
  import { patchLabel } from '../../../lib/navigation';
  let { data, form } = $props();
  const utc = (d?: Date | null) => d?.toISOString().slice(0, 19) ?? '';
  const date = (d?: Date | null) => utc(d).replace('T', ' ') + ' UTC';
  const pending = $derived(data.reviews.filter((r) => r.status !== 'approved'));
</script>

<svelte:head>
  <title>Patch review · aoestats</title>
  <meta
    name="description"
    content="Review Age of Empires II builds and manage patches for aoestats ranked statistics."
  />
  <meta name="robots" content="noindex,nofollow" />
</svelte:head>

<main class="wrap">
  <div class="intro">
    <div>
      <div class="eyebrow">Administration</div>
      <h1>Patch review</h1>
    </div>
  </div>
  {#if form}<p class="notice" role="status">{form.message}</p>{/if}
  {#if data.current}
    <section class="panel current">
      <div>
        <div class="eyebrow">Live patch</div>
        <h2>{data.current.number}</h2>
      </div>
      <div>
        {data.current.description}
        <div class="meta">
          {#if data.current.started_at}{date(data.current.started_at)}{/if}
          {#if data.current.gamemod_id}
            · Game mod {data.current.gamemod_id}{/if}
        </div>
      </div>
      {#if data.current.url?.startsWith('https://www.ageofempires.com/news/')}<a
          href={data.current.url}
          rel="noreferrer"
          target="_blank"
        >
          Official notes ↗
        </a>{/if}
    </section>
  {/if}
  {#each data.reviews.filter((r) => r.status === 'approved') as queued}
    <p class="notice">
      Patch {queued.number} is queued for publication.
      <a href="/admin/patches" data-sveltekit-reload>Refresh status</a>
    </p>
  {/each}
  <h2 class="section">Awaiting review <span>{pending.length}</span></h2>
  {#each pending as row (row.id)}
    <section class="panel" id={'candidate-' + row.gamemod_id}>
      <h2>{row.gamemod_id ? 'Game mod ' + row.gamemod_id : 'Patch ' + row.number}</h2>
      {#if row.status === 'conflict'}<p role="alert">
          The patch calendar changed before publication. Check the number, build and start time.
        </p>{/if}
      {#if row.match_id}
        <p class="meta">
          Ranked match {row.match_id} · First seen {date(row.first_seen)}
          {#if row.app_binary_checksum !== null}<br />Binary checksum {row.app_binary_checksum} · Data checksum
            {row.data_checksum}{/if}
        </p>
      {/if}
      {@render editor(row)}
    </section>
  {:else}
    <section class="panel empty">No new ranked builds to review.</section>
  {/each}
  <details class="panel">
    <summary>Add a patch manually</summary>
    {@render editor()}
  </details>
  <h2 class="section">Patch calendar <span>{data.releases.length}</span></h2>
  {#each data.releases as patch (patch.number)}
    <details class="panel release">
      <summary>
        Edit patch {patchLabel(patch.number, patch.description)}
        <span class="meta">
          {patch.published ? 'Published' : 'Unpublished'} · {utc(patch.started_at).slice(0, 10)}
        </span>
      </summary>
      {#if patch.conflict === false}
        <p>Changes queued. <a href="/admin/patches" data-sveltekit-reload>Refresh status</a></p>
      {:else}
        {#if patch.conflict}<p role="alert">
            Another edit changed the calendar. Check the current values and save again.
          </p>{/if}
        {@render editor(undefined, patch)}
      {/if}
    </details>
  {/each}
</main>

{#snippet editor(row?: (typeof data.reviews)[number], patch?: (typeof data.releases)[number])}
  {@const hint = patch ?? (row?.number ? row : data.suggestion)}
  <form method="post" class="editor">
    {#if patch}
      <input type="hidden" name="original" value={patch.number} />
      <input type="hidden" name="revision" value={patch.revision} />
    {/if}
    {#if row}<input type="hidden" name="id" value={row.id} />{/if}
    <label>
      Patch number<input
        name="number"
        required
        inputmode="numeric"
        pattern={'[1-9][0-9]{3,8}'}
        value={hint?.number ?? ''}
      />
    </label>
    <label>
      Release time (UTC)<input
        type="datetime-local"
        name="start"
        step="1"
        required
        value={utc(hint?.started_at ?? row?.first_seen)}
      />
    </label>
    {#if !row}<label class="wide">
        Game mod ID (optional)<input
          name="mod"
          value={patch?.gamemod_id ?? ''}
          inputmode="numeric"
          pattern={'[1-9][0-9]{0,8}'}
        />
      </label>{/if}
    <label class="wide">
      Official patch notes<input
        type="url"
        name="url"
        required={!patch}
        value={hint?.url ?? ''}
        placeholder="https://www.ageofempires.com/news/…"
      />
    </label>
    <label class="wide">
      Description (2–3 words recommended)<input
        name="description"
        maxlength="300"
        value={hint?.description ?? ''}
      />
    </label>
    {#if !row}
      <label>
        Binary checksum (optional)<input name="binary" value={patch?.app_binary_checksum ?? ''} />
      </label>
      <label>Data checksum (optional)<input name="data" value={patch?.data_checksum ?? ''} /></label>
    {/if}
    {#if patch}
      <label class="wide publish">
        <input name="published" type="checkbox" checked={patch.published} /> Published in ranked statistics
      </label>
    {/if}
    <div class="actions wide">
      <button class="apply" name="decision" value={patch ? 'edit' : row ? 'approve' : 'add'}>
        {patch ? 'Save changes' : row ? 'Approve patch' : 'Add patch'}
      </button>
      {#if row}<button class="quiet" name="decision" value="dismiss" formnovalidate>
          Dismiss build
        </button>{/if}
    </div>
  </form>
{/snippet}

<style>
  .publish {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .publish input {
    width: 18px;
    height: 18px;
    accent-color: var(--accent);
  }
  .release summary span {
    margin-left: 10px;
    display: inline-block;
    font-weight: 400;
  }
  .wrap {
    max-width: 820px;
  }
  .current,
  .actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }
  .panel,
  .notice {
    padding: 22px;
  }
  .current {
    justify-content: flex-start;
  }
  .current a {
    margin-left: auto;
  }
  .section {
    margin: 30px 0 12px;
  }
  .section span,
  .meta,
  .empty {
    color: var(--muted);
    font-size: 14px;
  }
  .meta {
    margin-top: 4px;
  }
  .notice {
    border-left: 3px solid var(--accent);
    background: var(--surface);
  }
  .editor {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    margin-top: 18px;
  }
  .wide {
    grid-column: 1/-1;
  }
  .quiet {
    border: 0;
    background: transparent;
    color: var(--ink-2);
  }
  .quiet:hover {
    text-decoration: underline;
  }
  .apply {
    height: auto;
    padding: 10px 18px;
    background: var(--accent);
    color: var(--bg);
    font-weight: 600;
    border: 0;
  }
  summary {
    cursor: pointer;
    font-weight: 600;
    color: var(--accent);
  }
  @media (max-width: 600px) {
    .editor {
      grid-template-columns: minmax(0, 1fr);
    }
    .current a {
      margin-left: 0;
    }
    .panel {
      padding: 16px;
    }
  }
</style>
