import { createHash, randomBytes } from 'node:crypto';

const endpoint = 'https://steamcommunity.com/openid/login';
const ns = 'http://specs.openid.net/auth/2.0';
const identifier = ns + '/identifier_select';
export const token = () => randomBytes(32).toString('hex');
export const hash = (value: string) => createHash('sha256').update(value).digest('hex');

function callback(origin: string, state: string) {
  return origin + '/login/callback?state=' + hash(state);
}

export function steamLogin(origin: string, state: string) {
  return (
    endpoint +
    '?' +
    new URLSearchParams({
      'openid.ns': ns,
      'openid.mode': 'checkid_setup',
      'openid.identity': identifier,
      'openid.claimed_id': identifier,
      'openid.realm': origin + '/',
      'openid.return_to': callback(origin, state),
    })
  );
}

export async function verifySteam(url: URL, state: string, origin: string, owner: string) {
  const q = url.searchParams;
  const get = (field: string) => q.get('openid.' + field);
  const nonce = get('response_nonce') ?? '';
  const timestamp = Date.parse(nonce.slice(0, 20));
  const signed = new Set(get('signed')?.split(','));
  if (
    !/^\d{17}$/.test(owner) ||
    !/^[a-f0-9]{64}$/.test(state) ||
    url.origin !== origin ||
    q.get('state') !== hash(state) ||
    new Set(q.keys()).size !== q.size ||
    get('mode') !== 'id_res' ||
    get('ns') !== ns ||
    get('op_endpoint') !== endpoint ||
    get('return_to') !== callback(origin, state) ||
    get('claimed_id') !== 'https://steamcommunity.com/openid/id/' + owner ||
    get('identity') !== get('claimed_id') ||
    !get('sig') ||
    !Number.isFinite(timestamp) ||
    Math.abs(Date.now() - timestamp) > 300000 ||
    !['op_endpoint', 'claimed_id', 'identity', 'return_to', 'response_nonce', 'assoc_handle'].every(
      (key) => signed.has(key) && get(key),
    )
  )
    return null;
  const body = new URLSearchParams();
  for (const [name, value] of q) if (name.startsWith('openid.')) body.set(name, value);
  body.set('openid.mode', 'check_authentication');
  const response = await fetch(endpoint, {
    method: 'POST',
    body,
    redirect: 'error',
    signal: AbortSignal.timeout(8000),
  });
  return response.ok && /^is_valid:true\r?$/m.test(await response.text()) ? hash(nonce) : null;
}
