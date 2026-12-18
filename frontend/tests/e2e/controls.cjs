const { chromium } = require('playwright'),
  assert = require('node:assert/strict');
(async () => {
  const errors = [];
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    for (const width of [390, 1440]) {
      const p = await browser.newPage({ viewport: { width, height: 950 }, colorScheme: 'light' });
      p.setDefaultTimeout(5000);
      p.on('pageerror', (e) => errors.push(e.message));
      p.on('console', (m) => {
        if (m.type() === 'error') errors.push(m.text());
      });
      const url = process.env.DEMO_URL || 'http://localhost:5274';
      await p.goto(url);
      assert.equal((await p.request.get(url + '/preview')).status(), 404);
      assert.equal(await p.locator('a[href="/preview"], a[href="/api-info"]').count(), 0);
      assert.deepEqual(await p.locator('footer > a').allInnerTexts(), ['FAQ', 'Changelog', 'Weekly backups']);
      assert(await p.locator('header .brand img').evaluate((img) => img.complete && img.naturalWidth > 0));
      await p.waitForLoadState('networkidle');
      const theme = async (t) =>
        await p.waitForFunction((t) => document.documentElement.dataset.theme === t, t);
      await theme('dark');
      assert.equal(await p.getByLabel('Theme').inputValue(), 'dark');
      await p.emulateMedia({ colorScheme: 'dark' });
      await theme('dark');
      await p.getByLabel('Theme').selectOption('light');
      await theme('light');
      await p.reload({ waitUntil: 'networkidle' });
      await theme('light');
      await p.getByLabel('Theme').selectOption('system');
      await theme('dark');
      await p.emulateMedia({ colorScheme: 'light' });
      await theme('light');
      await p.reload({ waitUntil: 'networkidle' });
      assert.equal(await p.getByLabel('Theme').inputValue(), 'system');
      await theme('light');
      // The default dates follow today, so links leave them out.
      assert(await p.getByLabel('By date').isChecked());
      assert.equal(await p.locator('[name=patch], [name=from], [name=interval]').count(), 0);
      await p.getByText('Civilizations', { exact: true }).first().click();
      await p.waitForURL(url + '/');
      const grid = p.locator('.matrix');
      const ranking = p.locator('#rankings');
      const results = ranking.locator('tbody tr');
      const size = await grid.locator('tbody tr').count();
      assert.equal(await results.count(), Math.min(size, 10));
      assert.equal(await grid.locator('button').count(), size * size);
      assert((await ranking.boundingBox()).y < (await grid.boundingBox()).y);
      if (size > 10) {
        assert(
          await grid.evaluate((el) => el.scrollWidth <= el.clientWidth && el.scrollHeight <= el.clientHeight),
        );
        await ranking.getByText('Games', { exact: true }).click();
        await ranking.locator('.expand').click();
        assert.equal(await results.count(), size);
        const counts = (await results.locator('td:nth-child(2)').allInnerTexts()).map((t) =>
          Number(t.replaceAll(',', '')),
        );
        assert.deepEqual(
          counts,
          [...counts].sort((a, b) => b - a),
        );
        await ranking.locator('.expand').click();
        assert.equal(await results.count(), 10);
        await p.getByText('Show percentages', { exact: true }).click();
        await p.getByText('Fit matrix', { exact: true }).click();
        await p.getByLabel('Matrix size').selectOption({ label: 'Top 10 by win rate' });
        assert.equal(await grid.locator('button').count(), 100);
      }
      await p.getByLabel('Matrix size').selectOption({ label: 'All civilizations' });
      const order = await grid.locator('tbody th a').allTextContents();
      await p.getByLabel('Focus civilization').selectOption('britons');
      await p
        .locator('.duel')
        .getByText(/Britons/)
        .first()
        .waitFor();
      assert.deepEqual(await grid.locator('tbody th a').allTextContents(), order);
      await grid.locator('button').first().focus();
      await p.keyboard.press('ArrowRight');
      assert.equal(await p.locator(':focus').getAttribute('data-pos'), '0-1');
      await p.keyboard.press('ArrowDown');
      assert.equal(await p.locator(':focus').getAttribute('data-pos'), '1-1');
      await grid.locator('button').first().click();
      assert.equal(await grid.locator('.active').getAttribute('data-pos'), '0-0');
      if (width === 390) await p.locator('.mobile-filter').click();
      await p.locator('[name=mode]').selectOption('team_random_map');
      await p.getByLabel('By patch').check();
      assert.notEqual(await p.locator('[name=patch]').inputValue(), 'all');
      await p.locator('[name=patch]').selectOption('all');
      await p.getByLabel('Elo above').fill('900');
      await p.getByLabel('Up to').fill('1900');
      assert.equal(await p.getByLabel('Split Elo').count(), 0);
      await p.getByLabel('Mirrors').check();
      await p.getByText('Apply', { exact: true }).click();
      await p.waitForURL('**/*min=900*max=1900*');
      assert.equal(await p.locator('.band').count(), 0);
      await p.getByText('Games', { exact: true }).first().click();
      await p.locator('input[type=search]').fill('Britons');
      await p.locator('td a').first().click();
      await p.waitForURL('**/civs/britons?**');
      assert.equal(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      assert.equal(await p.getByLabel('Game length Elo').count(), 0);
      // Team Random Map civ pages split game length at 30, 40, 50 and 60 minutes.
      assert.equal(await p.locator('.duration .plot button').count(), 5);
      await p.locator('.duration .plot button').nth(2).click();
      assert.match(await p.locator('.duration .readout').innerText(), /40–50/);
      if (width === 390 && !(await p.locator('.apply').isVisible()))
        await p.locator('.mobile-filter').click();
      await p.getByLabel('Up to').fill('800');
      await p.locator('.apply').click();
      await p.getByRole('alert').waitFor();
      await p.getByText('Reset', { exact: true }).click();
      await p.waitForURL('**/civs/britons');
      assert.deepEqual(await p.locator('header nav a').allInnerTexts(), [
        'Civilizations',
        'Maps',
        'Insights',
      ]);
      await p.locator('header nav a[href^="/maps"]').click();
      await p.locator('a[href^="/maps/arabia"]').first().click();
      await p.waitForURL('**/maps/arabia');
      assert(
        await p
          .locator('#rankings .ranking')
          .evaluate((el) => el.offsetWidth === el.parentElement.clientWidth),
      );
      await p.goto(url + '/insights', { waitUntil: 'networkidle' });
      await p.getByLabel('Compare civilization').selectOption('britons');
      if (width === 390) await p.locator('.mobile-filter').click();
      await p.getByRole('combobox', { name: 'Map', exact: true }).fill('arab');
      await p.getByRole('option', { name: 'Arabia', exact: true }).click();
      await p.locator('.apply').click();
      await p.waitForURL('**/*map=arabia*');
      await p.goto(url + '/tournaments', { waitUntil: 'networkidle' });
      await p.locator('.event').click();
      await p.getByLabel('Tournament stage').selectOption('knockout');
      await p.locator('.apply').click();
      await p.waitForURL('**/*stage=knockout*');
      assert.equal(await p.locator('.match').count(), 5);
      await p.locator('.tabs').getByText('Players').click();
      await p.getByText('Robin', { exact: true }).first().click();
      await p.waitForURL('**/players/Robin?**');
      console.log(width, 'passed');
      await p.close();
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})();
