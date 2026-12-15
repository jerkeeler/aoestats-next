// Run after npm run build and npm run build:admin, with DATABASE_URL pointing at a dedicated *_test DB.
const assert = require('node:assert/strict');
const { createServer } = require('node:http');
const { readFileSync } = require('node:fs');
const { randomBytes } = require('node:crypto');
const { Client } = require('pg');
const { chromium } = require('playwright');

async function run() {
  const dbURL = new URL(process.env.DATABASE_URL);
  assert(dbURL.pathname.endsWith('_test'));
  const schema = 'admin_test_' + randomBytes(6).toString('hex');
  const db = new Client({ connectionString: dbURL.toString() });
  await db.connect();
  await db.query('create schema ' + schema);
  let browser, server, readerServer;
  try {
    await db.query('set search_path to ' + schema);
    await db.query(readFileSync('../backend/aoestats/db/admin.sql', 'utf8'));
    await db.query(`
      create table patch(number integer, started_at timestamptz,released date,published boolean,
                         gamemod_id integer,url text,description text,app_binary_checksum bigint,data_checksum bigint);
      create table stats_state(version text,game_count integer,updated_at timestamptz);
      insert into stats_state values('test',0);
      create table elo_stats(kind text,name text);
      create table catalog(id text,slug text);
      create table event(id text,name text,starts date,location text,prize int,main boolean,published boolean);
      create table news(id bigserial primary key,released date,changes jsonb);
      insert into patch values(188329,now()-interval '3 days',current_date-3,true,1824,
        'https://www.ageofempires.com/news/update-188329/','Age of Empires II – Update 188329');
      insert into patch_review(gamemod_id,match_id,first_seen) values (1825,12345,now()-interval '1 hour');
      insert into patch_suggestion(number,started_at,url,description) values
        (188330,now()-interval '90 minutes','https://www.ageofempires.com/news/update-188330/','Update 188330');
    `);
    dbURL.searchParams.set('options', '-c search_path=' + schema);
    const owner = '76561198000000001';
    server = createServer();
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
    const origin = 'http://localhost:' + server.address().port;
    Object.assign(process.env, {
      DATABASE_URL: dbURL.toString(),
      REDIS_URL: '',
      SITE_ORIGIN: origin,
      ORIGIN: origin,
      ADMIN_STEAM_ID: owner,
    });
    const realFetch = global.fetch;
    let verified = false;
    global.fetch = async (url, opts) => {
      if (String(url) !== 'https://steamcommunity.com/openid/login') return realFetch(url, opts);
      assert.equal(opts.body.get('openid.mode'), 'check_authentication');
      return new Response('is_valid:' + verified + '\n');
    };
    const { handler } = await import('../../build/admin/handler.js');
    server.on('request', handler);
    readerServer = createServer((await import('../../build/public/handler.js')).handler);
    await new Promise((resolve) => readerServer.listen(0, '127.0.0.1', resolve));
    const readerURL = 'http://localhost:' + readerServer.address().port;
    const request = (path, options = {}) => realFetch(origin + path, { redirect: 'manual', ...options });
    for (const cookie of ['', 'aoe_session=' + '0'.repeat(64)]) {
      const entry = await request('/admin', { headers: { cookie } });
      assert.equal(entry.status, 302);
      assert.equal(entry.headers.get('location'), '/login');
    }
    assert.equal((await request('/admin', { method: 'POST', headers: { origin } })).status, 403);
    for (const path of [
      '/admin/patches',
      '/admin/changelog',
      '/admin/patches/__data.json',
      '/admin/arbitrary/nested',
      '/admin/logout',
    ]) {
      assert.equal((await request(path)).status, 403, path);
      assert.equal((await request(path, { method: 'POST', headers: { origin } })).status, 403, path);
    }
    const start = await request('/login');
    assert.equal(start.status, 302);
    const steam = new URL(start.headers.get('location'));
    assert.equal(steam.origin, 'https://steamcommunity.com');
    const returnTo = steam.searchParams.get('openid.return_to');
    const callback = new URL(returnTo);
    const cookie = start.headers.get('set-cookie').split(';')[0];
    const fields = {
      ns: 'http://specs.openid.net/auth/2.0',
      mode: 'id_res',
      sig: 'sample',
      identity: 'https://steamcommunity.com/openid/id/' + owner,
      claimed_id: 'https://steamcommunity.com/openid/id/' + owner,
      op_endpoint: 'https://steamcommunity.com/openid/login',
      return_to: returnTo,
      response_nonce: new Date().toISOString().slice(0, 19) + 'Ztest',
      assoc_handle: 'sample',
      signed: 'op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle',
    };
    const signIn = (changes = {}) => {
      const url = new URL(callback);
      for (const [k, v] of Object.entries({ ...fields, ...changes })) url.searchParams.set('openid.' + k, v);
      return realFetch(url, { headers: { cookie }, redirect: 'manual' });
    };
    assert.equal((await signIn()).status, 403);
    verified = true;
    assert.equal(
      (
        await signIn({
          identity: fields.identity.slice(0, -1) + '2',
          claimed_id: fields.identity.slice(0, -1) + '2',
        })
      ).status,
      403,
    );
    assert.equal((await signIn({ return_to: 'https://example.com' })).status, 403);
    assert.equal((await signIn({ signed: 'identity' })).status, 403);
    assert.equal((await db.query('select * from users')).rowCount, 0);
    const signedIn = await signIn();
    assert.equal(signedIn.status, 303);
    assert.equal((await signIn()).status, 403);
    assert.deepEqual((await db.query('select steam_id from users')).rows, [{ steam_id: owner }]);
    const session = signedIn.headers.get('set-cookie').match(/aoe_session=([a-f0-9]+)/)[1];
    const headers = { cookie: 'aoe_session=' + session, origin };
    const entry = await request('/admin', { headers });
    assert.equal(entry.status, 302);
    assert.equal(entry.headers.get('location'), '/admin/patches');
    assert.equal((await request('/admin/patches', { headers })).status, 200);
    assert.equal(
      (
        await request('/admin/patches', {
          method: 'POST',
          headers: { ...headers, origin: 'https://example.com' },
        })
      ).status,
      403,
    );
    browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
    const page = await browser.newPage();
    page.setDefaultTimeout(6000);
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page
      .context()
      .addCookies([
        { name: 'aoe_session', value: session, domain: 'localhost', path: '/admin', httpOnly: true },
      ]);
    for (const width of [390, 1360]) {
      await page.setViewportSize({ width, height: 950 });
      const r = await page.goto(origin + '/admin/patches', { waitUntil: 'networkidle' });
      assert.equal(r.status(), 200);
      assert.match(await page.title(), /Patch review/);
      assert.match(await page.locator('meta[name=description]').getAttribute('content'), /patches/);
      assert.match(r.headers()['x-robots-tag'], /noindex/);
      assert.match(r.headers()['cache-control'], /no-store/);
      assert.doesNotMatch(r.headers()['content-security-policy'], /plausible/);
      assert.equal(await page.evaluate(() => typeof window.plausible), 'undefined');
      assert(await page.locator('link[href*="/_owner/"]').count());
      assert.equal(await page.locator('link[href*="/_app/"]').count(), 0);
      await page.getByText('Add a patch manually').click();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.SCREEN_DIR)
        await page.screenshot({ path: process.env.SCREEN_DIR + '/admin-' + width + '.png', fullPage: true });
    }
    await page.getByRole('button', { name: 'Approve patch' }).click();
    await page.getByText(/queued for publication/).waitFor();
    assert.equal(
      (await db.query('select status from patch_review where gamemod_id=1825')).rows[0].status,
      'approved',
    );
    await page.getByText('Add a patch manually').click();
    await page.locator('details[open] [name=number]').fill('188331');
    await page.locator('details[open] [name=url]').fill('https://www.ageofempires.com/news/update-188331/');
    await page.getByRole('button', { name: 'Add patch' }).click();
    await page.getByText(/188331 is queued/).waitFor();
    await page.getByText('Edit patch 188329').click();
    await page.locator('.release [name=description]').fill('Edited release');
    await page.locator('.release [name=binary]').fill('-51');
    await page.locator('.release [name=published]').uncheck();
    await page.getByRole('button', { name: 'Save changes' }).click();
    await page.getByText(/Changes queued for patch/).waitFor();
    assert.deepEqual(
      (await db.query('select description,app_binary_checksum,published from patch_edit')).rows,
      [{ description: 'Edited release', app_binary_checksum: '-51', published: false }],
    );
    await page.getByRole('link', { name: 'Changelog', exact: true }).click();
    await page.getByLabel('Release date').waitFor();
    assert.match(await page.title(), /Changelog/);
    assert.match(await page.locator('meta[name=description]').getAttribute('content'), /changelog/);
    assert.match(await page.locator('meta[name=robots]').getAttribute('content'), /noindex/);
    assert.equal(await page.locator('[name=version], [name=title]').count(), 0);
    const markdown = '**Updated** [maps](/maps)\n\n- First change\n  - Nested item\n- Second change';
    await page.getByLabel('Changes (Markdown)').fill(markdown);
    const preview = page.locator('section[aria-label="Preview"] .changelog-body');
    await preview.locator('ul ul li').waitFor();
    // Compare the rendered elements, excluding Svelte's server hydration comments.
    const markup = (body) => body.evaluate((el) => Array.from(el.children, (child) => child.outerHTML));
    const expected = await markup(preview);
    await page.getByRole('button', { name: 'Publish entry' }).click();
    await page.getByText('Entry published.').waitFor();
    assert.equal((await db.query('select changes from news')).rows[0].changes.markdown, markdown);
    assert.equal(await page.locator('details textarea').inputValue(), markdown);
    await preview.locator('strong').waitFor();
    const reader = await browser.newPage();
    reader.setDefaultTimeout(6000);
    await reader.goto(readerURL + '/changelog');
    const published = reader.locator('.changelog-body');
    assert.deepEqual(await markup(published), expected);
    assert.equal(await published.locator('a').getAttribute('href'), '/maps');
    for (const width of [390, 1360]) {
      await page.setViewportSize({ width, height: 1550 });
      await reader.setViewportSize({ width, height: 900 });
      assert(await reader.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.SCREEN_DIR)
        await reader.screenshot({ path: process.env.SCREEN_DIR + '/published-' + width + '.png' });
      assert.equal(await page.locator('header').count(), 1);
      assert.equal(await page.locator('[name=version], [name=title]').count(), 0);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.SCREEN_DIR)
        await page.screenshot({
          path: process.env.SCREEN_DIR + '/changelog-' + width + '.png',
          fullPage: true,
        });
    }
    await page.locator('details textarea').fill('Corrected');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await page.getByText('Entry updated.').waitFor();
    assert.equal((await db.query('select changes from news')).rows[0].changes.markdown, 'Corrected');
    await reader.reload();
    assert.equal(await published.innerText(), 'Corrected');
    await reader.close();
    await page.getByText('Remove entry').click();
    await page.getByRole('checkbox').check();
    await page.getByRole('button', { name: 'Confirm removal' }).click();
    await page.getByText('Entry removed.').waitFor();
    assert.equal((await db.query('select * from news')).rowCount, 0);
    assert.deepEqual(errors, []);
    await request('/admin/logout', { method: 'POST', headers });
    assert.equal((await request('/admin/patches', { headers })).status, 403);
    assert.equal((await signIn()).status, 403);
    const peer = { 'x-owner-peer': 'fixture' };
    for (let i = 0; i < 30; i++) assert.equal((await request('/login', { headers: peer })).status, 302);
    assert.equal((await request('/login', { headers: peer })).status, 429);
    assert.equal((await request('/login/callback', { headers: peer })).status, 429);
    assert.equal((await request('/login')).status, 302);
    console.log(
      'Admin guard, Steam verification, session, approval, manual add, patch editing, changelog CRUD, logout and responsive layouts passed',
    );
  } finally {
    await browser?.close();
    server?.close();
    readerServer?.close();
    await db.query('drop schema ' + schema + ' cascade');
    await db.end();
  }
}
run().then(
  () => process.exit(0),
  (e) => {
    console.error(e);
    process.exit(1);
  },
);
