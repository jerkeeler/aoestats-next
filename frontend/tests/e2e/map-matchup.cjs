const { chromium } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    const url = process.env.DEMO_URL || 'http://localhost:5274';
    for (const width of [390, 1440]) {
      const p = await browser.newPage({ viewport: { width, height: 950 }, hasTouch: width === 390 });
      const errors = [];
      p.on('pageerror', (e) => errors.push(e.message));
      p.setDefaultTimeout(6000);
      await p.goto(url + '/', { waitUntil: 'networkidle' });
      if (width === 390) await p.locator('.mobile-filter').click();
      const input = p.getByRole('combobox', { name: 'Map', exact: true });
      await input.click();
      const options = p.locator('#map-list [role=option]');
      const count = await options.count();
      assert(count > 50);
      assert.equal(await options.locator('img,svg').count(), count - 1);
      await input.fill('no such map');
      await p.getByText('No maps found').waitFor();
      await input.press('Escape');
      await input.fill('black for');
      await input.press('Enter');
      assert.equal(await p.locator('[name=map]').inputValue(), 'black_forest');
      await p.getByLabel('Clear map').click();
      await input.fill('arab');
      const arabia = p.getByRole('option', { name: 'Arabia', exact: true });
      if (width === 390) await arabia.tap();
      else await arabia.click();
      await p.locator('.filters .apply').click();
      await p.waitForURL('**/*map=arabia*');
      await input.click();
      assert.equal(await options.count(), count);
      await input.press('Escape');
      await p.locator('#matchups').evaluate((el) => el.scrollIntoView());
      const tip = p.getByRole('tooltip');
      const cell = p.locator('.matrix button[aria-label*="pairings"]').first();
      if (width === 390) await cell.tap();
      else await cell.hover();
      await tip.waitFor();
      assert.match(await tip.innerText(), /\d+W · \d+L/);
      assert.equal(await tip.locator('strong').count(), 2);
      const rect = await tip.boundingBox();
      assert(rect.x >= 0 && rect.x + rect.width <= width && rect.y >= 0 && rect.y + rect.height <= 950);
      await p.keyboard.press('Escape');
      await tip.waitFor({ state: 'hidden' });
      const mirror = p.locator('[data-pos="0-0"]');
      await mirror.focus();
      await tip.getByText('No pairings for these filters').waitFor();
      await p.keyboard.press('ArrowRight');
      assert.equal(await p.locator(':focus').getAttribute('data-pos'), '0-1');
      assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      assert.deepEqual(errors, []);
      console.log(width, count - 1, 'maps, tooltip and keyboard checks passed');
      await p.close();
    }
  } finally {
    await browser.close();
  }
})();
