const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  const base = process.env.DEMO_URL || 'http://localhost:5274';
  try {
    for (const width of [390, 1440]) {
      const page = await browser.newPage({ viewport: { width, height: 960 }, hasTouch: width === 390 });
      const errors = [];
      page.on('pageerror', (e) => errors.push(e.message));
      page.setDefaultTimeout(6000);
      const go = (path) => page.goto(base + path, { waitUntil: 'networkidle' });
      const panel = page.locator('#mastery');
      const fits = async () =>
        assert(
          await panel.evaluate(
            (el) =>
              el.scrollWidth <= el.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth,
          ),
        );
      await go('/insights?patch=all&cuts=1200#mastery');
      const rows = panel.locator('tbody tr');
      const marks = panel.locator('.mark');
      const count = await marks.count();
      assert(count > 10);
      assert.equal(await rows.count(), 10);
      await fits();
      const spread = panel.getByLabel('Spread mastery crests');
      await spread.uncheck();
      assert.equal(await panel.locator('.plot circle').count(), 0);
      await spread.check();
      const sort = panel.getByRole('button', { name: /^Gap/ });
      await sort.click();
      assert.equal(await panel.locator('th[aria-sort=ascending]').count(), 1);
      const toggle = panel.locator('.expand');
      await toggle.press('Enter');
      assert.equal(await rows.count(), count);
      const gaps = await rows
        .locator('td:nth-child(4)')
        .evaluateAll((cells) => cells.map((c) => parseFloat(c.textContent)));
      assert.deepEqual(
        gaps,
        [...gaps].sort((a, b) => a - b),
      );
      await toggle.click();
      assert.equal(await rows.count(), 10);
      const britons = panel.locator('.mark[aria-label^="Britons,"]');
      if (width === 390) await britons.tap();
      else await britons.press('Enter');
      assert.equal(await britons.getAttribute('aria-pressed'), 'true');
      await panel.getByLabel('Mastery civilization').selectOption('franks');
      await panel.getByRole('link', { name: 'Franks curve →' }).click();
      await page.waitForURL('**/civs/franks?patch=all&cuts=1200#mastery');
      await panel.locator('.curve').waitFor();
      assert(await page.locator('.jump a[href="#mastery"]').isVisible());
      assert.equal(await rows.count(), 4);
      assert.equal(await panel.locator('circle').count(), 4);
      await fits();
      await go('/insights?patch=all&min=2200&map=arena#mastery');
      await panel.getByText(/Too few games/).waitFor();
      await go('/civs/britons?mode=team_random_map&patch=all');
      assert.equal(await panel.count(), 0);
      assert.deepEqual(errors, []);
      await page.close();
    }
    console.log('PASS mastery desktop and touch controls, filters, sparse results and layout');
  } finally {
    await browser.close();
  }
})();
