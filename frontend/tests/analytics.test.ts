import { render } from 'svelte/server';
import { createRawSnippet } from 'svelte';
import { expect, test, vi } from 'vitest';
import Layout from '../src/routes/+layout.svelte';

vi.mock('$app/state', () => ({ page: { url: new URL('https://aoestats.io/maps') } }));

test('the production head pairs the aoestats tracker with the AoMStats event proxy', async () => {
  const children = createRawSnippet(() => ({ render: () => '<main></main>' }));
  const { head } = await render(Layout, { props: { children } });
  expect(head).toContain('src="https://plausible.io/js/pa-uQEnV_XpTcvavrTxfoYm9.js"');
  expect(head).toContain('data-plausible-endpoint="https://plausible.aomstats.io/api/event"');
});
