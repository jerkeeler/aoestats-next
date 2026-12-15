import type { RequestEvent } from '@sveltejs/kit';
import { expect, test, vi } from 'vitest';
import { handleError } from '../src/lib/server/errors';

test('malformed Redis configuration drops the URL parser input', async () => {
  vi.doMock('$app/env/private', () => ({ REDIS_URL: 'redis://user:fixture-password@host:invalid' }));
  try {
    await expect(import('../src/lib/server/cache')).rejects.toThrow(/^Invalid REDIS_URL$/);
  } finally {
    vi.doUnmock('$app/env/private');
    vi.resetModules();
  }
});

test('server failures log only the route template and keep the safe response default', async () => {
  const event = {
    route: { id: '/[...path]' },
    url: new URL('https://fixture.invalid/private?state=private'),
  } as unknown as RequestEvent;
  const log = vi.spyOn(console, 'error').mockImplementation(() => {});
  try {
    const error = new Error('private message', { cause: new Error('private cause') });
    expect(await handleError({ kind: 'unknown', event, error })).toBeUndefined();
    await handleError({ kind: 'app', event, error: { status: 403, message: 'Forbidden' } });
    expect(log.mock.calls).toEqual([['Unexpected server error', '/[...path]']]);
  } finally {
    log.mockRestore();
  }
});
