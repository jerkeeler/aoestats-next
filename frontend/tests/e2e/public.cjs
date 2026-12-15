// Run against a production build serving the isolated *_demo fixture.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFile } = require('node:fs/promises');
const { chromium } = require('playwright');

(async () => {
  const origin = process.env.DEMO_URL || 'http://127.0.0.1:5274';
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    const page = await browser.newPage({ viewport: { width: 1360, height: 900 } });
    page.setDefaultTimeout(8000);
    const failures = [];
    page.on('pageerror', (e) => failures.push(e.message));
    const scripts = [];
    page.on('response', (response) => {
      if (response.request().resourceType() === 'script') scripts.push(response.text());
    });
    const response = await page.goto(origin, { waitUntil: 'networkidle' });
    assert.equal(response.status(), 200);
    await page.getByText(/Sample data/i).first().waitFor();
    assert.match(response.headers()['content-security-policy'], /frame-ancestors 'none'/);
    assert.match(response.headers()['content-security-policy'], /script-src [^;]*'nonce-/);
    assert(scripts.length > 0);
    const privateData = /\/(admin|login)\b|aoe_session|steamcommunity\.com|ADMIN_STEAM_ID|DATABASE_URL|patch_review|profile_id|source_fields|replay_summary_raw/i;
    for (const body of [await response.text(), ...(await Promise.all(scripts))])
      assert(!privateData.test(body), 'Private names in public HTML or browser bundle');
    for (const route of [
      '/admin', '/admin/patches', '/admin/changelog', '/admin/patches/__data.json',
      '/admin/logout', '/login', '/login/callback',
    ]) {
      for (const method of ['GET', 'POST']) {
        const result = await page.request.fetch(origin + route, {
          method, maxRedirects: 0, headers: { origin, cookie: 'aoe_session=' + '0'.repeat(64) },
        });
        assert.equal(result.status(), 404, method + ' ' + route);
        assert(!result.headers()['set-cookie'] && !result.headers().location);
      }
    }
    const stats = await page.request.get(origin + '/api/stats');
    assert.equal(stats.status(), 200);
    assert(!privateData.test(await stats.text()));
    assert.equal((await page.request.get(origin + '/api/stats?min=bad')).status(), 400);
    assert.equal((await page.request.get(origin + '/api/stats?map=%00')).status(), 400);
    await page.goto(origin + '/api-info', { waitUntil: 'networkidle' });
    const api = page.waitForResponse((r) => r.url().startsWith(origin + '/api/stats?'));
    await page.locator('a[href^="/api/stats"]').click();
    const sample = await (await api).json();
    assert(sample.matches > 0 && sample.rows.civs.length && sample.rows.maps.length);
    await page.goto(origin + '/backups', { waitUntil: 'networkidle' });
    const archive = page.locator('.archive').first();
    if (await archive.count()) {
      for (const name of ['matches.parquet', 'players.parquet']) {
        const download = page.waitForEvent('download');
        await archive.locator('a[href$="' + name + '"]').click();
        const bytes = await readFile(await (await download).path());
        assert.equal(bytes.subarray(0, 4).toString(), 'PAR1');
        await archive.getByText(createHash('sha256').update(bytes).digest('hex'), { exact: true }).waitFor();
      }
      console.log('Both weekly Parquet downloads matched the displayed SHA-256 digests');
    } else {
      assert(!process.env.QA_REQUIRE_DOWNLOADS, 'No weekly export fixture');
      await page.getByText('No completed weekly exports yet.').waitFor();
    }
    assert.deepEqual(failures, []);
    console.log('Public bundle, anonymous requests, CSP, API and archive checks passed');
  } finally {
    await browser.close();
  }
})();
