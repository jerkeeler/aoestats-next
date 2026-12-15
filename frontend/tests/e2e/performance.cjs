// Read-only browser benchmark against a running, populated public build.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
  const origin = process.env.PERF_URL || 'http://127.0.0.1:5375';
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  const routes = [
    '/',
    '/',
    '/?min=937&max=1567',
    '/?map=arabia&min=1137&max=1479',
    '/maps',
    '/insights',
    '/civs/britons',
    '/maps/arabia',
    '/?mode=team_random_map&patch=all&min=839&max=1749&cuts=1101,1257',
    '/?patch=all&cuts=937,1211,1567,1843',
    '/?mode=team_random_map&patch=all',
    '/?mode=team_random_map&patch=all&cuts=601,701,801,901,1001,1101,1201,1301,1401,1501,1601,1701',
  ];
  try {
    for (const route of routes) {
      const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
      const errors = [];
      page.on('pageerror', (e) => errors.push(e.message));
      const response = await page.goto(origin + route, { waitUntil: 'load' });
      assert.equal(response.status(), 200);
      await page.locator(route.startsWith('/insights') ? '.insights' : '#rankings').waitFor();
      if (route === '/' || route.startsWith('/?'))
        assert((await page.locator('.matrix [data-pos]').count()) > 0);
      await page.waitForFunction(() => performance.getEntriesByName('first-contentful-paint').length > 0);
      const timing = await page.evaluate(() => {
        const nav = performance.getEntriesByType('navigation')[0];
        return {
          firstByteMs: Math.round(nav.responseStart),
          paintMs: Math.round(performance.getEntriesByName('first-contentful-paint')[0].startTime),
          loadMs: Math.round(nav.loadEventEnd),
          bytes: nav.encodedBodySize,
        };
      });
      console.log(route, JSON.stringify(timing));
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally {
    await browser.close();
  }
})();
