import { REDIS_URL } from '$app/env/private';
import { createHash } from 'node:crypto';
import { createClient } from 'redis';

function cacheClient(url: string | undefined) {
  if (!url) return null;
  try {
    return createClient({
      url,
      disableOfflineQueue: true,
      socket: { connectTimeout: 350, reconnectStrategy: false },
    });
  } catch {
    // Node's URL parser includes the entire input on the thrown error.
    throw new Error('Invalid REDIS_URL');
  }
}

const client = cacheClient(REDIS_URL);
client?.on('error', () => {});
let retryAt = 0;

export async function readCache(key: string) {
  if (!client || Date.now() < retryAt) return null;
  try {
    if (!client.isOpen) await client.connect();
    return client.isReady ? await client.get(key) : null;
  } catch {
    retryAt = Date.now() + 10000;
    return null;
  }
}

export async function cached<T>(
  version: string | undefined,
  values: unknown[],
  load: () => Promise<T>,
): Promise<T> {
  if (!version || !client || Date.now() < retryAt) return load();
  const key = 'aoe:v2:' + version + ':' + createHash('sha256').update(JSON.stringify(values)).digest('hex');
  try {
    const hit = await readCache(key);
    if (hit) return JSON.parse(hit);
  } catch {
    retryAt = Date.now() + 10000;
    return load();
  }
  const result = await load();
  if (!client.isReady || Date.now() < retryAt) return result;
  try {
    await client.set(key, JSON.stringify(result), { EX: 300 });
  } catch {
    retryAt = Date.now() + 10000;
  }
  return result;
}
