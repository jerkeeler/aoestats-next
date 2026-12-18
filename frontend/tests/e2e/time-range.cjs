// Run against the dated demo fixture. Use raw matches to verify the chart and API.
const { chromium } = require('playwright');
const { Client } = require('pg');
const assert = require('node:assert/strict');

(async () => {
  const base = process.env.DEMO_URL || 'http://127.0.0.1:5274';
  const db = new Client({ connectionString: process.env.DATABASE_URL });
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    await db.connect();
    assert.match((await db.query('select current_database() name')).rows[0].name, /_demo$/);
    const { rows: months } = await db.query(`
      with counts as (
        select date_trunc('month',g.started at time zone 'UTC') as month,
               coalesce(c.slug,'unknown-'||s.civ) as name, count(*)::int as picks,
               count(*) filter(where s.won)::int as wins
        from game g join seat s on s.game=g.id left join catalog c on c.id=s.civ
        where g.mode='random_map' and not g.mirror and g.size>1 and g.seconds between 300 and 10800
          and g.started >= '2025-01-17T00:00Z' and g.started < '2025-09-15T00:00Z'
        group by 1,2
      ), ranked as (
        select *,row_number() over(partition by month order by wins::float8/picks desc,name) as rank,
          100*picks::float8/sum(picks) over(partition by month) as share
        from counts
      ) select * from ranked where name='britons' order by month`);
    assert.equal(months.length, 9);
    for (const width of [1440, 390]) {
      const p = await browser.newPage({ viewport: { width, height: 950 } });
      const errors = [];
      p.on('pageerror', (e) => errors.push(e.message));
      p.setDefaultTimeout(6000);
      await p.clock.setFixedTime(new Date('2025-10-01T01:00:00Z'));
      await p.goto(base, { waitUntil: 'networkidle' });
      const byDate = p.getByLabel('By date');
      const byPatch = p.getByLabel('By patch');
      const quick = p.getByRole('combobox', { name: 'Dates (UTC)' });
      const openFilters = async () => {
        if (!(await byDate.isVisible())) await p.locator('.mobile-filter').click();
      };
      const bare = () => {
        for (const key of ['patch', 'from', 'to', 'interval'])
          assert(!new URL(p.url()).searchParams.has(key));
      };
      const checkDates = (interval = 'month') => {
        const q = new URL(p.url()).searchParams;
        assert(!q.has('patch'));
        assert.equal(q.get('from'), '2025-01-17');
        assert.equal(q.get('to'), '2025-09-14');
        assert.equal(q.get('interval'), interval);
      };
      await openFilters();
      const from = p.locator('[name=from]');
      const to = p.locator('[name=to]');
      const group = p.getByLabel('Group by');
      // The default follows today. It submits no dates until a preset or the grouping changes.
      assert(await byDate.isChecked());
      assert.equal(await quick.inputValue(), '90');
      assert.deepEqual(await group.locator('option').allTextContents(), ['Week', 'Month', 'Quarter', 'Year']);
      assert.equal(await group.inputValue(), 'week');
      assert.equal(await p.locator('[name=from], [name=to], [name=interval], [name=patch]').count(), 0);
      assert.match(await p.locator('.notice .dates').innerText(), / UTC · by week$/);
      await p.locator('.apply').click();
      await p.waitForLoadState('networkidle');
      bare();
      await openFilters();
      await quick.selectOption('month');
      assert.equal(await from.inputValue(), '2025-09-01');
      assert.equal(await to.inputValue(), '2025-09-30');
      await quick.selectOption('180');
      assert.equal(await from.inputValue(), '2025-04-05');
      assert.equal(await to.inputValue(), '2025-10-01');
      assert(await from.isHidden());
      // Custom dates start from the preset on screen. The close button returns to the default.
      await quick.selectOption('');
      assert(await from.isVisible());
      assert.equal(await from.inputValue(), '2025-04-05');
      await p.getByRole('button', { name: 'Back to quick dates' }).click();
      assert.equal(await quick.inputValue(), '90');
      assert.equal(await from.count(), 0);
      await quick.selectOption('');
      await from.fill('2025-01-17');
      await to.fill('2025-09-14');
      await group.selectOption('month');
      await p.locator('.apply').click();
      await p.waitForURL('**/*interval=month*');
      checkDates();
      const query = new URL(p.url()).search;
      const api = await (await p.request.get(base + '/api/stats' + query)).json();
      assert.equal(
        api.rows.civs.find((r) => r.name === 'britons').picks,
        months.reduce((n, m) => n + m.picks, 0),
      );
      assert.equal((await p.request.get(base + '/api/stats' + query + '&patch=all')).status(), 400);
      assert.equal((await p.request.get(base + '/api/stats?from=2025-02-29&to=2025-03-02')).status(), 400);
      await p.locator('#rankings input[type=search]').fill('Britons');
      await p.locator('#rankings tbody a').first().click();
      await p.waitForURL('**/civs/britons?*');
      checkDates();
      const history = p.locator('#history');
      const metrics = p.locator('.companion section');
      assert.equal(await history.locator('h2').innerText(), 'Win rate by month');
      assert.deepEqual(await metrics.locator('h2').allInnerTexts(), ['Rank by month', 'Pick rate by month']);
      assert.equal(await history.locator('button').count(), 9);
      for (const [i, m] of months.entries()) {
        await history.locator('button').nth(i).focus();
        assert.equal(
          await history.locator('.readout strong').innerText(),
          ((100 * m.wins) / m.picks).toFixed(1) + '%',
        );
        assert.equal(await metrics.first().locator('strong').innerText(), '#' + m.rank);
        assert.equal(await metrics.last().locator('strong').innerText(), m.share.toFixed(2) + '%');
      }
      for (const chart of ['.elo:not(.pick-chart)', '.pick-chart']) {
        const labels = await p.locator(chart + ' .row:not(.axis) > span:first-child').allInnerTexts();
        assert.deepEqual(labels, [
          '≤ 1000',
          '> 1000–1100',
          '> 1100–1200',
          '> 1200–1400',
          '> 1400–2000',
          '> 2000',
        ]);
      }
      assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await p.locator('header nav a[href^="/maps"]').click();
      await p.locator('a[href^="/maps/arabia"]').first().click();
      await p.waitForURL('**/maps/arabia?*');
      checkDates();
      assert.equal(
        await p.locator('.metrics strong').innerText(),
        api.rows.maps.find((r) => r.name === 'arabia').share.toFixed(2) + '%',
      );
      await p.locator('header nav a[href^="/insights"]').click();
      await p.getByLabel('Show period').selectOption('2');
      assert.equal(await p.locator('.axis strong').innerText(), '2025-03-01 – 2025-03-31');
      await p.locator('.insights .detail').click();
      await p.waitForURL('**/civs/*?*');
      checkDates();
      await openFilters();
      await group.selectOption('quarter');
      await p.getByRole('button', { name: '> 2000', exact: true }).click();
      await p.waitForURL('**/*min=2000*');
      checkDates('quarter');
      await openFilters();
      assert.equal(await quick.count(), 0);
      await byPatch.check();
      assert.equal(await from.count(), 0);
      const latest = await p.locator('[name=patch] option').nth(1).getAttribute('value');
      assert.equal(await p.locator('[name=patch]').inputValue(), latest);
      await byDate.check();
      assert.equal(await from.inputValue(), '2025-01-17');
      await byPatch.check();
      await p.locator('[name=patch]').selectOption('all');
      await p.locator('.apply').click();
      await p.waitForURL('**/*patch=all*');
      for (const key of ['from', 'to', 'interval']) assert(!new URL(p.url()).searchParams.has(key));
      assert.equal(await history.locator('h2').innerText(), 'Win rate by patch');
      assert.equal(await p.locator('.notice .dates').count(), 0);
      // A preset with another grouping pins the dates it resolved to.
      await openFilters();
      await byDate.check();
      assert.equal(await quick.inputValue(), '90');
      await group.selectOption('month');
      await p.locator('.apply').click();
      await p.waitForURL('**/*interval=month*');
      const pinned = new URL(p.url()).searchParams;
      assert.deepEqual([pinned.get('from'), pinned.get('to')], ['2025-07-04', '2025-10-01']);
      assert.equal(await history.locator('h2').innerText(), 'Win rate by month');
      await openFilters();
      assert.equal(await quick.inputValue(), '90');
      await p.getByText('Reset', { exact: true }).click();
      await p.waitForURL(/\/civs\/[a-z_]+$/);
      bare();
      assert.equal(await history.locator('h2').innerText(), 'Win rate by week');
      const weeks = await history.locator('button').count();
      assert(weeks > 1 && weeks <= 13);
      const queries = [(await p.request.get(base + '/api/stats')).json()];
      queries.push((await p.request.get(base + '/api/stats?grouping=random_map')).json());
      const [modern, redux] = await Promise.all(queries);
      assert(modern.filters.rolling && modern.filters.range.interval === 'week' && !modern.filters.patch);
      assert.equal(String(redux[0].patch), latest);
      assert.deepEqual(errors, []);
      console.log(
        width,
        'default dates, presets, raw monthly rankings, Elo, map share and navigation passed',
      );
      await p.close();
    }
  } finally {
    await db.end();
    await browser.close();
  }
})();
