const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  const url = process.env.DEMO_URL || 'http://localhost:5274';
  try {
    for (const width of [390, 1440]) {
      const p = await browser.newPage({ viewport: { width, height: 950 }, hasTouch: width === 390 });
      const errors = [];
      p.on('pageerror', (e) => errors.push(e.message));
      p.setDefaultTimeout(6000);
      const go = (path) => p.goto(url + path, { waitUntil: 'networkidle' });
      const layout = async () =>
        assert(
          await p.evaluate(
            () =>
              document.documentElement.scrollWidth <= innerWidth &&
              [...document.querySelectorAll('.panel')].every((el) => el.scrollWidth <= el.clientWidth + 1),
          ),
        );
      await go('/maps?patch=all&cuts=1300');
      const mapToggle = p.locator('#rankings summary');
      const mapTable = p.locator('#rankings table');
      assert(await mapTable.isHidden());
      assert(await p.locator('#map-matrix').isVisible());
      await mapToggle.press('Enter');
      await mapTable.getByRole('button', { name: 'Name' }).click();
      const firstMap = await mapTable.locator('tbody a').first().innerText();
      await mapToggle.click();
      assert(await mapTable.isHidden());
      await mapToggle.click();
      assert.equal(await mapTable.locator('tbody a').first().innerText(), firstMap);
      await mapToggle.click();
      const grid = p.locator('.matrix');
      const tip = p.getByRole('tooltip');
      const measure = p.getByLabel('Heatmap statistic');
      await p.getByRole('button', { name: 'Arena', exact: true }).click();
      assert.match(await p.locator('.duel').innerText(), /Arena/);
      const column = await grid
        .locator('thead button')
        .evaluateAll((buttons) => buttons.findIndex((b) => b.ariaPressed === 'true'));
      const rates = await grid
        .locator('tbody tr')
        .evaluateAll(
          (rows, i) => rows.map((r) => parseFloat(r.querySelectorAll('button')[i].textContent)),
          column,
        );
      assert.deepEqual(
        rates,
        [...rates].sort((a, b) => b - a),
      );
      const cell = grid.locator('button[aria-label^="Britons on Arabia"]');
      await cell.evaluate((el) => el.scrollIntoView({ block: 'center', inline: 'center' }));
      if (width === 390) await cell.tap();
      else await cell.hover();
      await tip.getByText(/95% CI/).waitFor();
      assert.match(await tip.innerText(), /Pick rate/);
      await p.keyboard.press('Escape');
      await measure.selectOption('share');
      const sum = await grid
        .locator('button[aria-label*=" on Arabia"]')
        .evaluateAll((buttons) => buttons.reduce((sum, b) => sum + parseFloat(b.textContent), 0));
      assert(Math.abs(sum - 100) < 1);
      await measure.selectOption('delta');
      assert.match(await cell.textContent(), /pp/);
      await p.getByLabel('Matchup Elo').selectOption('1');
      await layout();
      await cell.focus();
      await p.keyboard.press('ArrowRight');
      assert.match(await p.locator(':focus').getAttribute('aria-label'), /Britons on /);
      if (width === 390) await cell.press('Enter');
      else await cell.click();
      await p.waitForURL('**/civs/britons?*map=arabia*');
      assert.equal(new URL(p.url()).searchParams.get('cuts'), '1300');
      await go('/?patch=all&mode=team_random_map&cuts=1200');
      await p.getByRole('button', { name: 'Team synergies' }).click();
      assert.equal(await measure.inputValue(), 'delta');
      const pair = grid.locator('button[aria-label^="Britons with Franks"]');
      const label = await pair.getAttribute('aria-label');
      assert.equal(
        label.replace('Britons with Franks', 'Franks with Britons'),
        await grid.locator('button[aria-label^="Franks with Britons"]').getAttribute('aria-label'),
      );
      await pair.focus();
      await tip.getByText(/Apart/).waitFor();
      await layout();
      await measure.selectOption('rate');
      assert.match(await pair.getAttribute('aria-label'), /%/);
      await p.getByRole('button', { name: 'Head-to-head' }).click();
      assert(await grid.locator('button[aria-label^="Britons vs Franks"]').count());
      await go('/civs/britons?patch=all&mode=team_random_map&cuts=1200');
      const toggle = p.locator('#synergies summary');
      const table = p.getByRole('table', { name: 'Teammates' });
      assert(await p.locator('#synergies table').isHidden());
      if (width === 390) await toggle.tap();
      else await toggle.press('Space');
      await table.getByRole('button', { name: 'Synergy' }).click();
      const franks = table.locator('tbody tr').filter({ hasText: 'Franks' });
      assert.equal(await franks.locator('td').last().innerText(), label.split(', ')[1]);
      await p.getByLabel('Teammate Elo').selectOption('1');
      await toggle.click();
      assert(await p.locator('#synergies table').isHidden());
      await toggle.click();
      assert.equal(await p.getByLabel('Teammate Elo').inputValue(), '1');
      assert(await table.getByText('Synergy ↓').isVisible());
      await p.getByLabel('Minimum teams').selectOption('500');
      await table.getByText('No teammates meet this minimum.').waitFor();
      await layout();
      await go('/civs/britons?patch=all');
      assert.equal(await table.count(), 0);
      assert.deepEqual(errors, []);
      await p.close();
      console.log(width, 'map sorting, pick rates, drilldown and teammate comparisons passed');
    }
  } finally {
    await browser.close();
  }
})();
