<script lang="ts">
  import { goto } from '$app/navigation';
  import { tick } from 'svelte';
  import Crest from './Crest.svelte';
  import { displayName } from './filters';
  let { civs, maps, query }: { civs: string[]; maps: string[]; query: string } = $props();
  let dialog: HTMLDialogElement;
  let input: HTMLInputElement;
  let term = $state('');
  let active = $state(0);
  const normalize = (s: string) => s.toLowerCase().replace(/[\s_-]+/g, '');
  let items = $derived.by(() => {
    const needle = normalize(term);
    const results = (kind: 'civs' | 'maps', values: string[]) =>
      values
        .map((name) => ({ kind, name, text: displayName(name) }))
        .filter((v) => normalize(v.text).includes(needle))
        .sort(
          (a, b) =>
            normalize(a.text).indexOf(needle) - normalize(b.text).indexOf(needle) ||
            a.text.localeCompare(b.text),
        );
    const c = results('civs', civs),
      m = results('maps', maps);
    return needle
      ? [...c, ...m]
          .sort((a, b) => normalize(a.text).indexOf(needle) - normalize(b.text).indexOf(needle))
          .slice(0, 12)
      : [...c.slice(0, 4), ...m.slice(0, 4)];
  });
  function open() {
    term = '';
    active = 0;
    dialog.showModal();
    input.focus();
  }
  function shortcut(e: KeyboardEvent) {
    if (
      e.key !== '/' ||
      dialog.open ||
      e.ctrlKey ||
      e.altKey ||
      e.metaKey ||
      (e.target instanceof Element && e.target.closest('input,textarea,select,[contenteditable]'))
    )
      return;
    e.preventDefault();
    open();
  }
  function navigate(i: number) {
    const item = items[i];
    if (!item) return;
    const params = new URLSearchParams(query);
    if (item.kind === 'maps') params.delete('map');
    dialog.close();
    goto('/' + item.kind + '/' + encodeURIComponent(item.name) + (params.size ? '?' + params : ''));
  }
  async function keys(e: KeyboardEvent) {
    if (e.isComposing) return;
    if (e.key === 'Enter') {
      e.preventDefault();
      navigate(active);
      return;
    }
    if (!items.length || !['ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    active = (active + (e.key === 'ArrowUp' ? -1 : 1) + items.length) % items.length;
    await tick();
    document.getElementById('jump-' + active)?.scrollIntoView({ block: 'nearest' });
  }
</script>

<svelte:window onkeydown={shortcut} />
{#snippet icon()}
  <svg
    width="18"
    height="18"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="2"
    aria-hidden="true"
  >
    <circle cx="10" cy="10" r="7" /><path d="m15 15 6 6" />
  </svg>
{/snippet}
<button
  type="button"
  class="launch"
  aria-label="Search civilizations and maps"
  aria-keyshortcuts="/"
  onclick={open}
>
  {@render icon()} <span>Search<span class="long">{' '}civilizations and maps</span></span><kbd>/</kbd>
</button>
<dialog
  bind:this={dialog}
  aria-label="Jump to a civilization or map"
  onpointerdown={(e) => {
    if (e.target === dialog) dialog.close();
  }}
>
  <div>
    <div class="field">
      {@render icon()}
      <input
        bind:this={input}
        role="combobox"
        placeholder="Search civilizations and maps"
        aria-label="Find a civilization or map"
        aria-expanded="true"
        aria-controls="jump-list"
        aria-autocomplete="list"
        aria-activedescendant={items.length ? 'jump-' + active : undefined}
        autocomplete="off"
        bind:value={term}
        oninput={() => {
          active = 0;
          document.getElementById('jump-list')?.scrollTo(0, 0);
        }}
        onkeydown={keys}
      />
      <button type="button" onclick={() => dialog.close()} aria-label="Close search">×</button>
    </div>
    <div id="jump-list" role="listbox" aria-label="Search results">
      {#each items as item, i}
        <button
          role="option"
          id={'jump-' + i}
          type="button"
          tabindex="-1"
          aria-selected={active === i}
          onclick={() => navigate(i)}
          onpointermove={() => (active = i)}
        >
          <Crest kind={item.kind} name={item.name} size={30} /><strong>{item.text}</strong><small>
            {item.kind === 'maps' ? 'Map' : 'Civilization'}
          </small>
        </button>
      {:else}<p>No matching civilizations or maps.</p>{/each}
    </div>
    <div class="help"><kbd>↑</kbd><kbd>↓</kbd> Select <kbd>Enter</kbd> Open <kbd>Esc</kbd> Close</div>
  </div>
</dialog>

<style>
  button {
    background: none;
    border: none;
    color: inherit;
  }
  .launch,
  .field,
  #jump-list button,
  .help {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .launch {
    border: 1px solid var(--line);
    border-radius: 8px;
    color: var(--muted);
    background: var(--bg);
    font-size: 14px;
    padding: 8px 11px;
  }
  .launch:hover {
    border-color: var(--accent);
    color: var(--ink);
  }
  kbd {
    padding: 1px 6px;
    font:
      12px 'IBM Plex Mono',
      monospace;
    border: 1px solid var(--axis);
    border-radius: 4px;
  }
  .launch kbd {
    margin-left: 24px;
  }
  dialog {
    z-index: 100;
    padding: 0;
    width: min(94vw, 540px);
    max-width: 94vw;
    border: 1px solid var(--axis);
    border-radius: 14px;
    background: var(--surface);
    color: var(--ink);
    box-shadow: 0 20px 100px #0005;
    margin: min(10vh, 90px) auto auto;
    max-height: 84dvh;
  }
  dialog::backdrop {
    background: #020816a8;
    backdrop-filter: blur(3px);
  }
  .field {
    padding: 10px 16px;
    border-bottom: 1px solid var(--line);
  }
  .field input {
    background: none;
    border: none;
    outline: none;
    font-size: 16px;
    flex: 1;
  }
  .field button {
    font-size: 24px;
  }
  #jump-list {
    max-height: min(54dvh, 470px);
    overflow: auto;
    padding: 7px;
  }
  #jump-list button {
    width: 100%;
    text-align: left;
    border-radius: 6px;
    padding: 9px 11px;
  }
  #jump-list button[aria-selected='true'] {
    color: var(--accent);
    background: var(--surface-2);
  }
  small {
    margin-left: auto;
    color: var(--muted);
  }
  .help,
  p {
    padding: 12px 18px;
    color: var(--muted);
    font-size: 13px;
  }
  .help {
    border-top: 1px solid var(--line);
    gap: 6px;
  }
  .help kbd:nth-child(n + 3) {
    margin-left: 10px;
  }
  @media (max-width: 980px) {
    .long,
    .launch kbd {
      display: none;
    }
  }
  @media (max-width: 550px) {
    .help {
      display: none;
    }
    .launch {
      font-size: 13px;
    }
    .field {
      gap: 2px;
      padding-inline: 10px;
    }
  }
</style>
