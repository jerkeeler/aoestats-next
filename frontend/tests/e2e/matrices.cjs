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
      const mapToggle = p.locator('#rankings .expand');
      const mapTable = p.locator('#map-rows');
      const mapLinks = mapTable.locator('tbody a');
      const { rows } = await (await p.request.get(url + '/api/stats?patch=all&cuts=1300')).json();
      const bands = [0, 1].map((bucket) => rows.maps.filter((row) => row.bucket === bucket));
      const preview = bands.flatMap((band) => band.slice(0, 10));
      assert.equal(await mapLinks.count(), preview.length);
      assert.equal(await mapToggle.count(), Number(rows.maps.length > preview.length));
      if (rows.maps.length > preview.length) {
        await mapTable.getByRole('button', { name: 'Name' }).click();
        const names = await mapLinks.allTextContents();
        await mapToggle.press('Enter');
        assert.equal(await mapLinks.count(), rows.maps.length);
        assert.equal(await mapToggle.getAttribute('aria-expanded'), 'true');
        await mapToggle.click();
        assert.deepEqual(await mapLinks.allTextContents(), names);
        const search = p.getByLabel('Search Maps', { exact: true });
        await search.fill('Arabia');
        assert.equal(await mapLinks.count(), 2);
        assert.equal(await mapToggle.count(), 0);
        await search.fill('');
      }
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
      const opponents = p.locator('#matchups');
      const teams = p.locator('#synergies');
      assert(await opponents.isVisible());
      assert(await teams.isVisible());
      assert((await opponents.boundingBox()).y < (await teams.boundingBox()).y);
      await p.locator('a[href="#synergies"]').click();
      assert.equal(await measure.inputValue(), 'delta');
      const verifyTeamAxes = async () => {
        const rows = await teams.locator('tbody th a').evaluateAll((links) => links.map((a) => a.href));
        const columns = await teams.locator('thead th a').evaluateAll((links) => links.map((a) => a.href));
        assert.deepEqual(columns.reverse(), rows);
        return rows;
      };
      const order = await verifyTeamAxes();
      const pair = grid.locator('button[aria-label^="Britons with Franks"]');
      const label = await pair.getAttribute('aria-label');
      assert.equal(
        label.replace('Britons with Franks', 'Franks with Britons'),
        await grid.locator('button[aria-label^="Franks with Britons"]').getAttribute('aria-label'),
      );
      await pair.scrollIntoViewIfNeeded();
      if (width === 390) await pair.tap();
      else await pair.hover();
      await tip.getByText(/Expected/).waitFor();
      const synergy = label.split(', ')[1];
      assert.match(synergy, /^[+-]?\d+\.\d ±\d+\.\d pp$/);
      assert((await tip.innerText()).includes(synergy));
      assert((await teams.locator('.duel').innerText()).includes(synergy));
      assert.equal(await pair.getAttribute('aria-describedby'), await tip.getAttribute('id'));
      // Britons–Franks falls inside the margin. Britons–Mongols falls below it.
      const mongols = grid.locator('button[aria-label^="Britons with Mongols"]');
      assert.equal(await pair.evaluate((el) => el.style.getPropertyValue('--amount')), '0');
      assert.notEqual(await mongols.evaluate((el) => el.style.getPropertyValue('--amount')), '0');
      await layout();
      await measure.selectOption('rate');
      assert.notDeepEqual(await verifyTeamAxes(), order);
      assert.match(await pair.getAttribute('aria-label'), /%/);
      assert.notEqual(await pair.evaluate((el) => el.style.getPropertyValue('--amount')), '0');
      await measure.selectOption('delta');
      await teams.getByLabel('Matrix size').selectOption({ label: 'Top 10 by synergy' });
      assert.deepEqual(await verifyTeamAxes(), order.slice(0, 10));
      const last = new URL(order.at(-1)).pathname.split('/').pop();
      await teams.getByLabel('Focus civilization').selectOption(decodeURIComponent(last));
      assert.deepEqual(await verifyTeamAxes(), [...order.slice(0, 9), order.at(-1)]);
      assert.equal(await teams.locator('button.active').getAttribute('data-pos'), '9-1');
      await teams.getByLabel('Team Elo').selectOption('1');
      assert.equal(await opponents.getByLabel('Matchup Elo').inputValue(), '-1');
      assert.equal(await opponents.getByLabel('Matrix size').inputValue(), '0');
      assert(await opponents.locator('button[aria-label^="Britons vs Franks"]').isVisible());
      await go('/civs/britons?patch=all&mode=team_random_map&cuts=1200');
      const toggle = p.locator('#synergies .expand');
      const table = p.getByRole('table', { name: 'Teammates' });
      const teammates = table.locator('tbody a');
      assert.equal(await teammates.count(), 10);
      assert.equal(await toggle.getAttribute('aria-expanded'), 'false');
      await table.getByRole('button', { name: 'Synergy' }).click();
      const top = await teammates.allTextContents();
      if (width === 390) await toggle.tap();
      else await toggle.press('Space');
      const all = await teammates.allTextContents();
      assert(all.length > 10);
      assert.deepEqual(top, all.slice(0, 10));
      const franks = table.locator('tbody tr').filter({ hasText: 'Franks' });
      const scoreCell = franks.locator('td').last();
      assert.equal(await scoreCell.innerText(), synergy);
      assert.equal(await scoreCell.evaluate((el) => el.matches('.win, .loss')), false);
      assert(await table.locator('tbody tr').filter({ hasText: 'Mongols' }).locator('.loss').isVisible());
      assert(await table.evaluate((el) => el.scrollWidth <= el.parentElement.clientWidth));
      for (const [column, title] of ['Teammate', 'Teams', 'Together', 'Expected', 'Synergy'].entries()) {
        const header = table.locator('th').nth(column);
        const button = header.getByRole('button', { name: new RegExp('^' + title) });
        for (const ascending of [column === 0, column !== 0]) {
          await button.click();
          assert.equal(await header.getAttribute('aria-sort'), ascending ? 'ascending' : 'descending');
          const values = await table
            .locator('tbody tr')
            .evaluateAll(
              (rows, index) =>
                rows.map((row) =>
                  index === 0
                    ? row.querySelector('a').lastChild.textContent.trim()
                    : row.cells[index].innerText.trim().replaceAll(',', ''),
                ),
              column,
            );
          const measured = values.filter((value) => value !== '—');
          assert.deepEqual(values.slice(0, measured.length), measured);
          const expected = [...measured].sort(
            (a, b) =>
              (ascending ? 1 : -1) * (column === 0 ? a.localeCompare(b) : parseFloat(a) - parseFloat(b)),
          );
          assert.deepEqual(measured, expected);
        }
      }
      await table.getByRole('button', { name: 'Synergy' }).click();
      await toggle.click();
      assert.deepEqual(await teammates.allTextContents(), top);
      await p.getByLabel('Teammate Elo').selectOption('1');
      assert.equal(await teammates.count(), 10);
      assert(await table.getByText('Synergy ↓').isVisible());
      await p.getByLabel('Minimum teams').selectOption('500');
      await table.getByText('No teammates meet this minimum.').waitFor();
      assert.equal(await toggle.count(), 0);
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
