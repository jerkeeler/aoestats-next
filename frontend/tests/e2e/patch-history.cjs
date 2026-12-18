// Run against a local demo seeded with python -m scripts.setup.demo from backend/.
const { chromium } = require('playwright');
const { Client } = require('pg');
const assert = require('node:assert/strict');
(async () => {
  const url = process.env.DEMO_URL || 'http://localhost:5274';
  const db = new Client({ connectionString: process.env.DATABASE_URL });
  await db.connect();
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    const errors = [];
    for (const width of [1440, 390]) {
      const p = await browser.newPage({ viewport: { width, height: 900 } });
      p.on('pageerror', (e) => errors.push(e.message));
      const chart = p.locator('#history');
      const check = async (min, max) => {
        const params = new URL(p.url()).searchParams;
        const { rows } = await db.query(
          `select p.number,p.description,count(s.id)::int picks,count(s.id) filter(where s.won)::int wins
 from patch p left join game g on g.patch=p.number and g.mode=$1 and ($2 or not g.mirror)
 and g.elo>$3 and g.elo<=$4 and ($5::text is null or g.map=$5)
 and g.size>1 and g.seconds between 300 and 10800
 left join seat s on s.game=g.id and s.civ='redux:5'
 where p.published and ($6::int is null or p.number=$6)
 group by p.number,p.released order by p.released,p.number`,
          [
            params.get('mode') || 'random_map',
            params.has('mirrors'),
            min,
            max,
            params.get('map') || null,
            params.get('patch') === 'all' ? null : params.get('patch'),
          ],
        );
        const labels = await chart
          .locator('button')
          .evaluateAll((buttons) => buttons.map((b) => b.getAttribute('aria-label')));
        assert.deepEqual(
          labels,
          rows
            .slice(-5)
            .map(
              (r) =>
                'Patch ' +
                r.number +
                (r.description ? ' · ' + r.description : '') +
                ', ' +
                (r.picks
                  ? ((100 * r.wins) / r.picks).toFixed(1) +
                    '% wins, ' +
                    r.picks +
                    (r.picks === 1 ? ' pick' : ' picks')
                  : 'no picks'),
            ),
        );
        assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      };
      await p.goto(url + '/civs/britons?patch=all', { waitUntil: 'networkidle' });
      await check(0, 999999);
      await chart.locator('button').first().click();
      assert.match(await chart.locator('.readout').innerText(), /100005/);
      if (width === 390) await p.locator('.mobile-filter').click();
      await p.getByRole('combobox', { name: 'Map', exact: true }).fill('arab');
      await p.getByRole('option', { name: 'Arabia', exact: true }).click();
      await p.getByLabel('Mirrors').check();
      await p.locator('[name=min]').fill('900');
      await p.locator('[name=max]').fill('1900');
      assert.equal(await p.locator('[name=cuts]').count(), 0);
      await p.locator('[name=patch]').selectOption('100002');
      await p.locator('.apply').click();
      await chart.getByText('All patches combined', { exact: false }).waitFor();
      const compare = chart.getByRole('checkbox', { name: /Compare 2 patches through 100002/ });
      assert(await compare.isChecked());
      assert.equal(await chart.locator('button').count(), 2);
      assert.match(await chart.locator('button').last().getAttribute('aria-label'), /Patch 100002/);
      await chart.locator('button').last().click();
      await compare.uncheck();
      await check(900, 1900);
      await compare.check();
      assert.equal(await chart.locator('button.active').count(), 1);
      await chart.getByRole('link').click();
      await p.waitForURL(/#history$/);
      await chart.locator('button').nth(1).waitFor();
      await check(900, 1900);
      assert.equal(await p.getByLabel('Patch history Elo').count(), 0);
      const grouped = new URL(p.url());
      grouped.searchParams.set('cuts', '1200,1550');
      await p.goto(grouped.href, { waitUntil: 'networkidle' });
      for (const [i, lo, hi] of [
        [1, 900, 1200],
        [2, 1200, 1550],
        [3, 1550, 1900],
      ]) {
        await p.getByLabel('Patch history Elo').selectOption({ index: i });
        await check(lo, hi);
      }
      await p.goto(url + '/civs/britons?patch=all&mode=team_random_map&min=980&max=1653', {
        waitUntil: 'networkidle',
      });
      await check(980, 1653);
      console.log(width, 'patch history matched PostgreSQL');
      await p.close();
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
    await db.end();
  }
})();
