<script lang="ts">
  import { tick, untrack } from 'svelte';
  import { label } from './filters';
  import Crest from './Crest.svelte';
  let { maps, value }: { maps: string[]; value: string } = $props();
  let input: HTMLInputElement;
  let list = $state<HTMLDivElement>();
  let open = $state(false),
    searching = $state(false),
    active = $state(0);
  let text = $state(untrack(() => label(value)));
  const normalize = (s: string) => s.toLowerCase().replace(/[\s_-]+/g, '');
  let match = $derived(
    maps.find((m) => label(m).toLowerCase() === text.trim().toLowerCase() || m === text.trim()) ?? '',
  );
  let filtered = $derived(
    searching && text.trim() ? maps.filter((m) => normalize(m).includes(normalize(text))) : ['', ...maps],
  );
  async function highlight(i: number) {
    active = i;
    await tick();
    list?.children[i]?.scrollIntoView({ block: 'nearest' });
  }
  function show() {
    if (open) return;
    open = true;
    searching = false;
    input.select();
    highlight(Math.max(0, maps.indexOf(match) + 1));
  }
  function choose(m: string) {
    text = label(m);
    input.setCustomValidity('');
    open = false;
    searching = false;
  }
  function key(e: KeyboardEvent) {
    if (e.isComposing) return;
    if (e.key === 'Escape' && open) {
      e.preventDefault();
      choose(value);
    }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!open) show();
      else if (filtered.length)
        highlight((active + (e.key === 'ArrowDown' ? 1 : -1) + filtered.length) % filtered.length);
    }
    if (e.key === 'Enter' && open && filtered[active] !== undefined) {
      e.preventDefault();
      choose(filtered[active]);
    }
  }
</script>

<div class="picker">
  <label for="map-filter">Map</label>
  <input type="hidden" name="map" value={match} />
  <div class="control">
    <span>
      {#if match}<Crest kind="maps" name={match} size={22} />{:else}
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          aria-hidden="true"
        >
          <path d="M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3zM9 2v17M15 5v17" />
        </svg>
      {/if}
    </span>
    <input
      id="map-filter"
      bind:this={input}
      role="combobox"
      autocomplete="off"
      placeholder="All maps"
      aria-expanded={open}
      aria-controls="map-list"
      aria-autocomplete="list"
      aria-activedescendant={open && filtered.length ? 'map-option-' + active : undefined}
      value={text}
      onfocus={show}
      onclick={show}
      onkeydown={key}
      onblur={() => {
        open = false;
        if (match || !text.trim()) choose(match);
      }}
      oninput={(e) => {
        text = e.currentTarget.value;
        searching = true;
        open = true;
        input.setCustomValidity(
          text.trim() && !match ? 'Choose a map from the list or clear the field.' : '',
        );
        highlight(Math.max(0, filtered.indexOf(match)));
      }}
    />
    <button
      type="button"
      tabindex="-1"
      aria-label={text ? 'Clear map' : 'Show maps'}
      onmousedown={(e) => e.preventDefault()}
      onclick={() => {
        if (text) choose('');
        input.focus();
        show();
      }}
    >
      {text ? '×' : '⌄'}
    </button>
  </div>
  {#if open}
    <div class="options" id="map-list" role="listbox" aria-label="Maps" bind:this={list}>
      {#each filtered as name, i}
        <button
          type="button"
          role="option"
          id={'map-option-' + i}
          tabindex="-1"
          aria-selected={i === active}
          aria-label={name ? label(name) : 'All maps'}
          onmousedown={(e) => e.preventDefault()}
          onclick={() => choose(name)}
        >
          {#if name}<Crest kind="maps" {name} size={28} />{label(name)}{:else}All maps{/if}
          {#if name === match}<b aria-hidden="true">✓</b>{/if}
        </button>
      {:else}<div role="status">No maps found</div>{/each}
    </div>
  {/if}
</div>

<style>
  .picker {
    position: relative;
    flex: 1.7;
    min-width: 0;
    display: grid;
    gap: 5px;
  }
  .control {
    position: relative;
    min-width: 0;
  }
  .control span,
  .control button {
    display: grid;
    place-items: center;
    position: absolute;
    top: 0;
    bottom: 0;
    color: var(--muted);
  }
  .control span {
    left: 8px;
    pointer-events: none;
  }
  .control input {
    padding: 0 25px 0 35px;
    text-overflow: ellipsis;
  }
  .control button {
    right: 0;
    width: 26px;
    font-size: 18px;
    border: 0;
    background: none;
  }
  .options {
    position: absolute;
    top: calc(100% + 5px);
    right: 0;
    z-index: 10;
    background: var(--surface);
    border: 1px solid var(--axis);
    border-radius: 9px;
    box-shadow: var(--shadow-pop);
    width: max(100%, 245px);
    padding: 4px;
    max-height: min(310px, 45dvh);
    overflow: auto;
    overscroll-behavior: contain;
  }
  .options button,
  .options div {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    min-height: 40px;
    padding: 5px 10px;
    text-align: left;
    background: none;
    border: none;
    border-radius: 5px;
    font-size: 14px;
    overflow-wrap: anywhere;
  }
  .options button[aria-selected='true'],
  .options button:hover {
    background: var(--surface-2);
    color: var(--accent);
  }
  .options b {
    margin-left: auto;
    color: var(--accent);
  }
  @media (max-width: 850px) {
    .picker {
      grid-column: 1/-1;
    }
    .options {
      width: 100%;
    }
    .control input {
      font-size: 16px;
    }
  }
  @media (min-width: 851px) and (max-width: 1150px) {
    .options {
      left: 0;
      right: auto;
    }
  }
</style>
