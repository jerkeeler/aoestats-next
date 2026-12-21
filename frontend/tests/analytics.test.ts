import { render } from 'svelte/server';
import { createRawSnippet } from 'svelte';
import { expect, test, vi } from 'vitest';
import Layout from '../src/routes/+layout.svelte';

vi.mock('$app/state', () => ({ page: { url: new URL('https://aoestats.io/maps') } }));

test('the production head uses the aoestats proxy for the Plausible script and events', async () => {
  const children = createRawSnippet(() => ({ render: () => '<main></main>' }));
  const { head } = await render(Layout, { props: { children } });
  expect(head).toContain('src="https://stats.aoestats.io/js/script.js"');
  expect(head).toContain('data-plausible-endpoint="https://stats.aoestats.io/api/event"');
});
