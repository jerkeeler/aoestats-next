<script lang="ts">
  import type { backups } from './server/backups';
  let { weeks }: { weeks: Awaited<ReturnType<typeof backups>> } = $props();
  const date = (day: string) =>
    new Date(day).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      timeZone: 'UTC',
    });
  const size = (n: number) => (n < 1048576 ? Math.ceil(n / 1024) + ' KB' : (n / 1048576).toFixed(1) + ' MB');
</script>

<div class="explain">
  <p>
    Ranked matches and player results, published every Sunday at 06:15 UTC. Each week runs Sunday through
    Saturday by match start time.
  </p>
  <p>
    Join the two Parquet files on <code>game_id</code>. To verify a download, compare its SHA-256 checksum
    with the value below.
  </p>
</div>
{#each weeks as week, i}
  <section class="panel archive">
    <div class="period">
      <h2>{date(week.week)} – {date(week.end)}</h2>
      {#if i === 0}<span>Latest</span>{/if}
    </div>
    {#each week.files as file}
      <div class="file">
        <div>
          <a href={'/backups/' + week.week + '/' + file.name} download>
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              aria-hidden="true"
            >
              <path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5" />
            </svg>
            {file.name}
          </a>
          <small>{file.rows.toLocaleString('en-US')} rows · {size(file.size)}</small>
        </div>
        <div class="hash"><small>SHA-256</small><code>{file.sha256}</code></div>
      </div>
    {/each}
  </section>
{:else}
  <p class="panel empty">No completed weekly exports yet.</p>
{/each}

<style>
  .explain {
    color: var(--ink-2);
    margin-bottom: 28px;
    line-height: 1.6;
  }
  p {
    margin: 4px 0;
  }
  .period,
  .file,
  a {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .period,
  .file,
  .empty {
    padding: 20px 24px;
  }
  .period {
    flex-wrap: wrap;
    background: var(--surface-2);
  }
  .period span {
    font-size: 12px;
    color: var(--win);
    border: 1px solid currentColor;
    border-radius: 20px;
    padding: 2px 10px;
  }
  h2 {
    margin: 0;
  }
  .archive {
    padding: 0;
    margin-bottom: 20px;
  }
  .file {
    display: grid;
    grid-template-columns: minmax(210px, 1fr) 2fr;
    border-top: 1px solid var(--line);
  }
  a {
    font-weight: 600;
    width: fit-content;
    gap: 7px;
  }
  small {
    display: block;
    font-size: 13px;
    color: var(--muted);
    margin-top: 5px;
  }
  code {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 13px;
    overflow-wrap: anywhere;
    user-select: all;
  }
  .hash {
    min-width: 0;
  }
  .hash small {
    margin: 0 0 4px;
    letter-spacing: 0.08em;
    font-size: 11px;
  }
  @media (max-width: 850px) {
    .file {
      grid-template-columns: 1fr;
    }
    .period,
    .file {
      padding: 16px;
    }
    .period {
      gap: 6px;
    }
    h2 {
      font-size: 16px;
    }
  }
</style>
