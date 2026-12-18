// Run against a seeded local demo with two or more published patches.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const url = process.env.DEMO_URL || 'http://127.0.0.1:5374';
(async () => {
  const b = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    for (const width of [390, 1440]) {
      const p = await b.newPage({ viewport: { width, height: 950 }, hasTouch: width === 390 });
      const errors = [];
      p.on('pageerror', (e) => errors.push(e.message));
      p.on('console', (e) => {
        if (e.type() === 'error') errors.push(e.text());
      });
      p.setDefaultTimeout(7000);
      const go = async (route) => p.goto(url + route, { waitUntil: 'networkidle' });
      await go('/');
      const spinner = p.locator('header [role=status][aria-label=Loading]');
      assert.equal(await spinner.count(), 0);
      if (width === 1440)
        assert.match(await p.locator('.launch').innerText(), /Search civilizations and maps/);
      const coffee = p.locator('header').getByRole('link', { name: 'Buy me a coffee' });
      assert(await coffee.isVisible());
      assert.equal(await coffee.getAttribute('href'), 'https://ko-fi.com/C0C212ZC4M');
      assert.equal(await coffee.getAttribute('target'), '_blank');
      assert(await p.getByLabel('By date').isChecked());
      assert.match(
        await p.locator('.notice .dates').innerText(),
        /^\w{3} \d+.* – \w{3} \d+, \d{4} UTC · by week$/,
      );
      assert.match(await p.locator('.health').innerText(), /matches in database.*|Stats updated/);
      assert.ok(await p.locator('.health time').getAttribute('datetime'));
      assert.match(await p.locator('.notice time').innerText(), /2025/);
      assert.match(await p.locator('.credits').innerText(), /Microsoft/);
      await p.locator('#rankings input[type=search]').fill('Britons');
      const count = await p.locator('#rankings tbody tr td').nth(1).innerText();
      let release;
      const pending = new Promise((resolve) => {
        release = resolve;
      });
      await p.route(
        '**/civs/britons/__data.json*',
        async (route) => {
          await pending;
          await route.continue();
        },
        { times: 1 },
      );
      const navigation = p.locator('#rankings a').first().click();
      try {
        await spinner.waitFor({ state: 'visible' });
        assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      } finally {
        release();
      }
      await navigation;
      await spinner.waitFor({ state: 'detached' });
      await p.waitForURL('**/civs/britons');
      assert.equal(await p.locator('.total strong').innerText(), count);
      assert.equal(
        await p.getByRole('link', { name: '95% confidence interval' }).getAttribute('href'),
        '/faq#confidence',
      );
      if (width === 390) await p.locator('.mobile-filter').click();
      assert.equal(await p.locator('input[name=cuts]').count(), 0);
      await p.locator('[name=mirrors]').check();
      await p.getByRole('button', { name: '1000–1300' }).click();
      await p.waitForURL('**/*min=1000*');
      const expectSelection = () => {
        const q = new URL(p.url()).searchParams;
        for (const key of ['patch', 'from', 'to', 'interval']) assert(!q.has(key));
        assert.equal(q.get('min'), '1000');
        assert.equal(q.get('max'), '1300');
        assert(!q.get('cuts'));
        assert(q.has('mirrors'));
      };
      expectSelection();
      const search = p.getByRole('combobox', { name: 'Find a civilization or map' });
      if (width === 390) await p.getByRole('button', { name: 'Search civilizations and maps' }).tap();
      else await p.keyboard.press('/');
      await search.fill('unfindable');
      await p.getByText('No matching civilizations or maps.').waitFor();
      await search.fill('arabia');
      await search.press('ArrowDown');
      await search.press('ArrowUp');
      assert.equal(await search.getAttribute('aria-activedescendant'), 'jump-0');
      await search.press('Enter');
      await p.waitForURL('**/maps/arabia?*');
      expectSelection();
      assert.match(await p.locator('section.metrics').innerText(), /Map play rate/);
      await p.keyboard.press('/');
      await search.fill('brit');
      await search.press('Escape');
      await p.locator('dialog').waitFor({ state: 'hidden' });
      await p.keyboard.press('/');
      await search.fill('britons');
      await p.locator('#jump-list button').first().click();
      await p.waitForURL('**/civs/britons?*');
      expectSelection();
      assert.equal(new URL(p.url()).searchParams.get('map'), 'arabia');
      assert.match(await p.locator('meta[name=description]').getAttribute('content'), /Britons/);
      assert.match(await p.locator('meta[property="og:image"]').getAttribute('content'), /social.png/);
      assert.equal(
        await p.locator('meta[name="twitter:card"]').getAttribute('content'),
        'summary_large_image',
      );
      assert.equal(
        await p.locator('link[rel=canonical]').getAttribute('href'),
        'https://aoestats.io/civs/britons',
      );
      assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      const xml = await (await p.request.get(url + '/sitemap.xml')).text();
      assert.match(xml, /aoestats.io\/civs\/britons/);
      assert.match(xml, /aoestats.io\/maps\/arabia/);
      assert(!xml.includes('api-info') && !xml.includes('tournament'));
      for (const route of ['/civs/not-a-civ', '/maps/not-a-map'])
        assert.equal((await p.request.get(url + route)).status(), 404);
      const normalized = await p.request.get(url + '/maps/arabia?map=arena&min=900');
      assert.equal(normalized.url(), url + '/maps/arabia?min=900');
      await go('/faq#confidence');
      assert.match(await p.locator('#confidence + p + p').innerText(), /Wilson score method/);
      assert.deepEqual(errors, []);
      console.log(width, 'search, filters, default date links, metadata and sitemap passed');
      await p.close();
    }
  } finally {
    await b.close();
  }
})();
