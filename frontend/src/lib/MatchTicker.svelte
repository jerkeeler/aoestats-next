<script lang="ts">
  import { onMount, untrack } from 'svelte';

  let { initial }: { initial: number } = $props();
  const seed = untrack(() => initial);
  let total = $state(seed);
  let previous = $state(seed);
  let live = $state(false);
  let digits = $derived(total.toLocaleString('en-US'));
  let oldDigits = $derived(previous.toLocaleString('en-US'));

  onMount(() => {
    let timer: ReturnType<typeof setInterval>;
    let request: AbortController | undefined;

    async function poll() {
      if (request) return;
      const controller = new AbortController();
      request = controller;
      const timeout = setTimeout(() => controller.abort(), 4500);
      try {
        const response = await fetch('/api/match-count', { signal: controller.signal });
        if (!response.ok) throw new Error();
        const next = (await response.json()).total;
        if (!Number.isSafeInteger(next) || next < 0) throw new Error();
        if (request !== controller) return;
        live = true;
        if (next !== total) {
          previous = total;
          total = next;
        }
      } catch {
        // Keep the last valid reading while the service recovers.
        if (request === controller) live = false;
      } finally {
        clearTimeout(timeout);
        if (request === controller) request = undefined;
      }
    }

    function stop() {
      clearInterval(timer);
      request?.abort();
      request = undefined;
    }

    function resume() {
      stop();
      if (!document.hidden) {
        void poll();
        timer = setInterval(poll, 5000);
      }
    }

    resume();
    document.addEventListener('visibilitychange', resume);
    return () => {
      document.removeEventListener('visibilitychange', resume);
      stop();
    };
  });
</script>

<div class="ticker" title="All matches stored across patches and modes, regardless of filters">
  <strong>
    <span class="reading">{digits}</span>
    <span class="reels" aria-hidden="true" class:down={total < previous}>
      {#key total}
        {#each digits.split('') as digit, i}
          {@const place = digits.length - 1 - i}
          {@const old = oldDigits.at(-1 - place)}
          <span
            class:roll={digit !== ',' && old !== digit}
            data-old={old}
            style:animation-delay={Math.min(place, 5) * 40 + 'ms'}
          >
            {digit}
          </span>
        {/each}
      {/key}
    </span>
  </strong>
  <span class="label" class:live>total {total === 1 ? 'match' : 'matches'}</span>
</div>

<style>
  .ticker strong {
    position: relative;
    color: var(--accent);
    font-variant-numeric: tabular-nums;
  }
  .reading {
    position: absolute;
    inset: 0;
    clip-path: inset(50%);
    user-select: none;
  }
  .reels {
    --from: 100%;
    display: flex;
    min-width: 10ch;
    justify-content: flex-end;
    overflow: hidden;
    mask-image: linear-gradient(transparent, black 18% 82%, transparent);
  }
  .reels.down {
    --from: -100%;
  }
  .label {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
  }
  .label::before {
    content: '';
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--axis);
  }
  .label.live::before {
    background: var(--win);
    box-shadow: 0 0 0 3px rgb(var(--c-win) / 0.13);
  }
  @media (prefers-reduced-motion: no-preference) {
    .roll {
      position: relative;
      animation: roll 520ms cubic-bezier(0.22, 0.8, 0.22, 1) backwards;
    }
    .roll::before {
      content: attr(data-old);
      position: absolute;
      left: 0;
      top: calc(-1 * var(--from));
    }
  }
  @keyframes roll {
    from {
      transform: translateY(var(--from));
    }
    to {
      transform: translateY(0);
    }
  }
</style>
