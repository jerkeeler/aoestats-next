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
      assert.deepEqual(
        (await panel.locator('thead th').allTextContents()).slice(1, 5).map((t) => t.trim()),
        ['First observed WR', '1–20 WR', '21–50 WR', '50+ WR'],
      );
      const trails = panel.getByLabel('Show mastery trails');
      assert.equal(await panel.locator('.trails rect').count(), 2);
      await trails.uncheck();
      assert.equal(await panel.locator('.trails').count(), 0);
      await trails.check();
      const sort = panel.getByRole('button', { name: /^1–20 gap/ });
      await sort.click();
      assert.equal(await panel.locator('th[aria-sort=ascending]').count(), 1);
      const toggle = panel.locator('.expand');
      await toggle.press('Enter');
      assert.equal(await rows.count(), count);
      const gaps = await rows
        .locator('td:nth-child(6)')
        .evaluateAll((cells) => cells.map((c) => parseFloat(c.textContent)));
      assert.deepEqual(
        gaps,
        [...gaps].sort((a, b) => a - b),
      );
      await toggle.click();
      assert.equal(await rows.count(), 10);
      const laterGap = panel.getByRole('button', { name: /^21–50 gap/ });
      for (const direction of ['descending', 'ascending']) {
        await laterGap.click();
        assert.equal(await panel.locator('th').nth(6).getAttribute('aria-sort'), direction);
        const values = await rows.locator('td:nth-child(7)').allInnerTexts();
        assert.equal(values[2].trim(), '—');
        const [a, b] = values.map(parseFloat);
        assert(direction === 'ascending' ? a <= b : a >= b);
      }
      const late = rows.first().locator('td:nth-child(7) button');
      if (width === 390) await late.tap();
      else await late.hover();
      assert.match(await panel.getByRole('tooltip').innerText(), /95% CI .* pp to .* pp/);
      assert.equal(
        await late.evaluate((e) => e.classList.contains('positive') || e.classList.contains('negative')),
        false,
      );
      await late.press('Escape');
      assert.equal(await panel.getByRole('tooltip').count(), 0);
      await panel.getByRole('button', { name: /^Specialist share/ }).click();
      assert.match(await rows.first().locator('td').nth(7).innerText(), /% covered/);
      const shares = await rows.locator('td:nth-child(8)').allInnerTexts();
      assert(parseFloat(shares[0]) >= parseFloat(shares[1]) && parseFloat(shares[1]) > 0);
      await panel.getByLabel('Mastery civilization').selectOption('franks');
      assert.equal(await panel.locator('.trails rect').count(), 1);
      assert.doesNotMatch(await panel.locator('.compare').innerText(), /50\+/);
      const britons = panel.locator('.mark[aria-label^="Britons,"]');
      if (width === 390) await britons.tap();
      else await britons.press('Enter');
      assert.equal(await britons.getAttribute('aria-pressed'), 'true');
      await panel.getByLabel('Mastery civilization').selectOption('franks');
      await panel.getByRole('link', { name: 'Franks curve →' }).click();
      await page.waitForURL('**/civs/franks?patch=all&cuts=1200#mastery', { waitUntil: 'networkidle' });
      await panel.locator('.curve').waitFor();
      await page.evaluate(() => document.fonts.ready);
      await panel.locator('.plot').scrollIntoViewIfNeeded();
      assert(await page.locator('.jump a[href="#mastery"]').isVisible());
      assert.equal(await rows.count(), 4);
      assert.deepEqual(await rows.locator('td:first-child').allInnerTexts(), ['0', '1–20', '21–50', '50+']);
      assert.equal(await panel.locator('circle').count(), 4);
      const bands = panel.locator('.band');
      const tooltip = panel.getByRole('tooltip');
      assert.equal(await bands.count(), 4);
      for (const i of [0, 1, 2, 3]) {
        const band = bands.nth(i);
        if (width === 390) await band.tap();
        else await band.hover();
        const cell = rows.nth(i).locator('td').nth(1);
        const rate = await cell.locator('strong').innerText();
        const interval = await cell.locator('span').innerText();
        const { text, left, right } = await tooltip.evaluate((el) => {
          const { left, right } = el.getBoundingClientRect();
          return { text: el.innerText, left, right };
        });
        assert(text.includes(rate) && text.includes('95% CI ' + interval.replace('–', '%–')));
        assert(left >= 0 && left < right && right <= width);
      }
      await bands.first().focus();
      await page.mouse.move(0, 0);
      assert.match(await tooltip.innerText(), /^0 prior games/);
      await bands.first().press('Escape');
      assert.equal(await tooltip.count(), 0);
      await fits();
      await go('/civs/aztecs?patch=all#mastery');
      const sparse = rows.nth(2).locator('td');
      assert.equal(await sparse.nth(1).innerText(), '—');
      assert(Number(await sparse.nth(2).innerText()) > 0 && Number(await sparse.nth(3).innerText()) > 0);
      await go('/insights?patch=all&min=2200&map=arena#mastery');
      await panel.getByText(/Too few games/).waitFor();
      await go('/civs/britons?mode=team_random_map&patch=all');
      assert.equal(await panel.count(), 0);
      await go('/faq#specialist');
      assert(await page.getByRole('heading', { name: 'What makes a civilization specialist?' }).isVisible());
      assert.deepEqual(errors, []);
      await page.close();
    }
    console.log('PASS mastery desktop and touch controls, filters, sparse results and layout');
  } finally {
    await browser.close();
  }
})();
