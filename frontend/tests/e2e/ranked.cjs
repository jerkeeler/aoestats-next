// Run against the demo DB. Cross-check the rendered data with raw seats,
// independent of the summary tables, SQL rollups and the chart helper.
const { chromium } = require('playwright');
const { Client } = require('pg');
const assert = require('node:assert/strict');
(async () => {
  const db = new Client({ connectionString: process.env.DATABASE_URL });
  const url = process.env.DEMO_URL || 'http://localhost:5274';
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  const errors = [];
  await db.connect();
  try {
    const { rows: patches } = await db.query(
      'select number from patch where published order by released, number',
    );
    const current = patches.at(-1).number;
    const prior = patches.at(-2).number;
    const slug = 'britons';
    async function population(patch = null, map = null, low = 0, high = 999999, mode = 'random_map') {
      const { rows } = await db.query(
        `with counts as (
 select coalesce(c.slug,'unknown-'||s.civ) as name,count(distinct g.id)::int games,
 count(*)::int picks, sum(s.won::int)::int wins, avg(g.seconds)::float8 mean
 from game g join seat s on g.id=s.game left join catalog c on c.id=s.civ
 where g.mode=$1 and not g.mirror and g.size>1 and g.seconds between 300 and 10800
 and ($2::int is null or g.patch=$2) and ($3::text is null or g.map=$3)
 and g.elo>$4 and g.elo<=$5 group by 1)
 select *,row_number() over(order by wins::float8/picks desc,name)::int pos,
 100*picks::float8/sum(picks) over() as share from counts`,
        [mode, patch, map, low, high],
      );
      return rows.sort((a, b) => a.pos - b.pos);
    }
    const samples = async (...args) => (await population(...args)).find((r) => r.name === slug);
    const curr = await samples(current),
      prev = await samples(prior);
    const clock = (n) => Math.floor(Math.round(n) / 60) + ':' + String(Math.round(n) % 60).padStart(2, '0');
    for (const width of [1440, 840, 390]) {
      const p = await browser.newPage({ viewport: { width, height: 950 }, hasTouch: width === 390 });
      p.setDefaultTimeout(9000);
      p.on('pageerror', (e) => errors.push(e.message));
      p.on('console', (m) => {
        if (m.type() === 'error') errors.push(m.text());
      });
      const go = (route) => p.goto(url + route, { waitUntil: 'networkidle' });
      const layout = async () =>
        assert.deepEqual(
          await p.evaluate(() => [
            document.documentElement.scrollWidth > innerWidth,
            [...document.querySelectorAll('.ranking,.panel')]
              .filter((el) => el.scrollWidth > el.clientWidth + 1)
              .map((el) => el.className),
          ]),
          [false, []],
        );
      const table = p.locator('#rankings');
      const verifyMatrix = async (expected) => {
        for (const group of ['thead', 'tbody']) {
          const axis = await p
            .locator('#matchups .matrix ' + group + ' th a')
            .evaluateAll((links) => links.map((a) => decodeURIComponent(a.pathname.split('/').pop())));
          assert.deepEqual(
            axis,
            expected.map((r) => r.name),
          );
        }
      };
      await go('/?patch=' + current);
      assert.equal(await p.locator('#synergies, a[href="#synergies"]').count(), 0);
      await layout();
      await verifyMatrix(await population(current));
      const all = table.locator('tbody tr');
      if (width > 700) {
        await table.getByText('Avg. length', { exact: true }).click();
        const lengths = await all.locator('td[title*="in-game"]').allInnerTexts();
        const seconds = lengths.map((d) => d.split(':').reduce((a, b) => a * 60 + Number(b), 0));
        assert.equal(lengths.length, 10);
        assert.deepEqual(
          seconds,
          [...seconds].sort((a, b) => b - a),
        );
        await table.getByText('Rank Δ', { exact: true }).click();
      }
      await table.locator('input[type=search]').fill('Britons');
      assert.equal(await all.count(), 1);
      assert.equal(await all.locator('.position').innerText(), String(curr.pos));
      assert.equal(await all.locator('td[title*="in-game"]').textContent(), clock(curr.mean));
      const change = prev.pos - curr.pos;
      assert.equal(
        (await all.locator('td').nth(4).textContent()).trim(),
        change === 0 ? '0' : (change > 0 ? '↑ ' : '↓ ') + Math.abs(change),
      );
      await all.locator('a').click();
      await p.waitForURL('**/civs/britons*');
      assert.equal(new URL(p.url()).searchParams.get('patch'), String(current));
      const summary = p.locator('.metrics');
      assert.equal(await summary.locator('strong').first().innerText(), curr.share.toFixed(2) + '%');
      assert.equal(await summary.locator('strong').nth(1).innerText(), '#' + curr.pos);
      assert.equal(await summary.locator('strong').last().innerText(), clock(curr.mean));
      assert.equal(await summary.locator('a').getAttribute('href'), 'https://aoe2techtree.net/#Britons');
      await p.locator('#history a').click();
      await p.waitForURL('**#history');
      const charts = p.locator('.companion section');
      const count = Math.min(5, patches.length);
      assert.equal(await charts.first().locator('button').count(), count);
      assert.equal(await charts.last().locator('button').count(), count);
      for (const [i, r] of [
        [count - 2, prev],
        [count - 1, curr],
      ]) {
        await charts.first().locator('button').nth(i).click();
        assert.equal(await charts.first().locator('strong').innerText(), '#' + r.pos);
        assert.equal(await charts.last().locator('strong').innerText(), r.share.toFixed(2) + '%');
      }
      await layout();
      await go('/maps/arabia?patch=all&min=901&max=1851&cuts=1393');
      const {
        rows: [counts],
      } = await db.query(
        `select count(*)::int n,count(*) filter(where map='arabia')::int m from game where mode='random_map' and size>1 and not mirror and seconds between 300 and 10800 and elo>901 and elo<=1851`,
      );
      assert.equal(
        await summary.locator('strong').innerText(),
        ((100 * counts.m) / counts.n).toFixed(2) + '%',
      );
      await layout();
      await table.locator('a[href^="/civs/britons"]').first().click();
      await p.waitForURL('**/civs/britons*');
      assert.equal(new URL(p.url()).searchParams.get('map'), 'arabia');
      for (const [i, lo, hi] of [
        [0, 901, 1393],
        [1, 1393, 1851],
      ]) {
        const r = await samples(null, 'arabia', lo, hi);
        assert.equal(
          await p.locator('.pick-chart .pick strong').nth(i).innerText(),
          r.share.toFixed(2) + '%',
        );
        await p.getByLabel('Patch history Elo').selectOption({ index: i + 1 });
        const latest = await samples(current, 'arabia', lo, hi);
        await charts.last().locator('button').last().click();
        assert.equal(await charts.first().locator('strong').innerText(), '#' + latest.pos);
        assert.equal(await charts.last().locator('strong').innerText(), latest.share.toFixed(2) + '%');
      }
      await go('/?mode=team_random_map&patch=all');
      await layout();
      await table.locator('input[type=search]').fill('Britons');
      const team = await samples(null, null, 0, 999999, 'team_random_map');
      assert.equal((await all.locator('td').nth(2).textContent()).trim(), team.picks.toLocaleString('en-US'));
      await go('/?mode=team_random_map&patch=all&map=arabia&min=900&max=1700&cuts=1200');
      await verifyMatrix(await population(null, 'arabia', 900, 1700, 'team_random_map'));
      await p.getByLabel('Matchup Elo').selectOption('1');
      const upper = await population(null, 'arabia', 1200, 1700, 'team_random_map');
      await verifyMatrix(upper);
      await p.locator('#matchups').getByLabel('Matrix size').selectOption('10');
      await verifyMatrix(upper.slice(0, 10));
      console.log(
        width,
        'rank, rank change, duration, pick rates, team samples, navigation and custom Elo charts verified',
      );
      await p.close();
    }
    assert.deepEqual(errors, []);
  } finally {
    await db.end();
    await browser.close();
  }
})();
