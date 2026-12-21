// Run against a production build serving the isolated *_demo fixture.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFile } = require('node:fs/promises');
const { chromium } = require('playwright');

async function checkPreviews(browser, origin) {
  const site = 'https://aoestats.io';
  const bot = await browser.newPage({ javaScriptEnabled: false, userAgent: 'Discordbot/2.0' });
  bot.setDefaultTimeout(5000);
  const robots = await bot.request.get(origin + '/robots.txt');
  assert.match(robots.headers()['content-type'], /text\/plain/);
  assert((await robots.text()).includes('Sitemap: ' + site + '/sitemap.xml'));
  const sitemap = await bot.request.get(origin + '/sitemap.xml');
  assert.match(sitemap.headers()['content-type'], /application\/xml/);
  const urls = await bot.evaluate(
    (xml) => {
      const doc = new DOMParser().parseFromString(xml, 'application/xml');
      return [...doc.querySelectorAll('urlset > url > loc')].map((loc) => loc.textContent);
    },
    await sitemap.text(),
  );
  assert.equal(new Set(urls).size, urls.length);
  assert(urls.every((url) => url.startsWith(site + '/') && !/[?#]|\/api|\/tournaments|\/admin/.test(url)));

  const image = await bot.request.get(origin + '/social.png');
  assert.equal(image.headers()['content-type'], 'image/png');
  const png = await image.body();
  function meta(key) {
    const attr = key.startsWith('og:') ? 'property' : 'name';
    return bot.locator(`head meta[${attr}="${key}"]`).getAttribute('content');
  }
  for (const [path, expected] of [
    ['/', /head-to-head/],
    ['/maps', /play rates/],
    ['/insights', /change over time.*Last 90 days/],
    ['/civs/britons?map=arabia&min=1000', /Britons.*[\d.]+% win rate.*pick rate.*Arabia.*Elo > 1000/],
    ['/maps/arabia', /Arabia.*[\d.]+% play rate/],
    ['/faq', /confidence intervals/],
    ['/backups', /Parquet/],
    ['/changelog', /fixes/],
    ['/api-info', /API/],
    ['/tournaments', /prize pool/],
    ['/tournaments/cup', /Showcase Cup/],
    ['/tournaments/cup/players/Robin?stage=knockout', /Robin.*Showcase Cup/],
  ]) {
    assert.equal((await bot.goto(origin + path)).status(), 200, path);
    const canonical = site + path.split('?')[0];
    assert.equal(urls.includes(canonical), !/^\/(api-info|tournaments)/.test(path), path);
    assert.equal(await bot.locator('link[rel=canonical]').getAttribute('href'), canonical);
    assert.equal(await meta('og:url'), site + path);
    assert.match(await bot.title(), /.+ · aoestats$/);
    assert.match(await meta('description'), expected, path);
    assert.match(await meta('robots'), /noindex/); // The demo is always unlisted.
    for (const prefix of ['og:', 'twitter:']) {
      assert.equal(await meta(prefix + 'title'), await bot.title());
      assert.equal(await meta(prefix + 'description'), await meta('description'));
      assert.equal(await meta(prefix + 'image'), site + '/social.png');
      assert(await meta(prefix + 'image:alt'));
    }
    assert.equal(await meta('twitter:card'), 'summary_large_image');
    assert.equal(await meta('og:image:type'), 'image/png');
    assert.equal(Number(await meta('og:image:width')), png.readUInt32BE(16));
    assert.equal(Number(await meta('og:image:height')), png.readUInt32BE(20));
  }
  for (const path of ['/missing', '/maps/not-a-map']) {
    assert.equal((await bot.goto(origin + path)).status(), 404);
    assert.match(await bot.title(), /404/);
    assert(await meta('description'));
    assert.match(await meta('robots'), /noindex/);
  }
  await bot.close();
  console.log('Robots, sitemap and server-rendered social previews passed');
}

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
    await page
      .getByText(/Sample data/i)
      .first()
      .waitFor();
    const repo = page.locator('footer').getByRole('link', { name: 'View on GitHub' });
    assert.equal(await repo.getAttribute('href'), 'https://github.com/jerkeeler/aoestats-next');
    assert(await repo.locator('svg[aria-hidden=true]').isVisible());
    const creator = page.locator('footer').getByRole('link', { name: 'jerbot' });
    assert.equal(await creator.getAttribute('href'), 'https://jerbot.games');
    assert.match(await page.locator('.highlights').innerText(), /Most played map[\s\S]*\d+\.\d% of games/);
    const csp = response.headers()['content-security-policy'];
    assert.match(csp, /frame-ancestors 'none'/);
    assert.match(csp, /script-src [^;]*'nonce-/);
    assert.match(csp, /script-src [^;]*https:\/\/stats\.aoestats\.io\/js\/script\.js/);
    assert.match(csp, /connect-src [^;]*https:\/\/stats\.aoestats\.io\/api\/event/);
    assert.equal(await page.locator('script[src^="https://stats.aoestats.io/"]').count(), 0);
    assert.equal(await page.evaluate(() => typeof window.plausible), 'undefined');
    assert(scripts.length > 0);
    const privateData =
      /\/(admin|login)\b|aoe_session|steamcommunity\.com|ADMIN_STEAM_ID|DATABASE_URL|patch_review|profile_id|source_fields|replay_summary_raw/i;
    for (const body of [await response.text(), ...(await Promise.all(scripts))])
      assert(!privateData.test(body), 'Private names in public HTML or browser bundle');
    for (const route of [
      '/admin',
      '/admin/patches',
      '/admin/changelog',
      '/admin/patches/__data.json',
      '/admin/logout',
      '/login',
      '/login/callback',
    ]) {
      for (const method of ['GET', 'POST']) {
        const result = await page.request.fetch(origin + route, {
          method,
          maxRedirects: 0,
          headers: { origin, cookie: 'aoe_session=' + '0'.repeat(64) },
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
    await checkPreviews(browser, origin);
    console.log('Public bundle, anonymous requests, CSP, API and archive checks passed');
  } finally {
    await browser.close();
  }
})();
