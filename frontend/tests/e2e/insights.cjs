// Use the seeded demo database and the demo web server. No data is modified.
const { chromium } = require('playwright');
const { Client } = require('pg');
const assert = require('node:assert/strict');

async function checkActivity(page, db, touch) {
  const activity = page.locator('.activity');
  const {
    rows: [expected],
  } = await db.query(`
    with matches as (
      select (started at time zone 'UTC')::date as day, size, seconds, mode
      from game where started is not null
    ), bounds as (select (now() at time zone 'UTC')::date as today)
    select count(*) filter (where day between today-89 and today)::int as hours,
           count(*) filter (where mode <> 'tournament' and size>1 and seconds between 300 and 10800
             and day between greatest('2026-11-01', (today-interval '2 years')::date+1) and today)::int as days
    from matches,bounds`);
  const charts = activity.locator('.panel');
  assert.deepEqual(
    await charts.locator('.total strong').allTextContents(),
    [expected.hours, expected.days].map((n) => n.toLocaleString('en-US')),
  );
  for (const [i, count] of [expected.hours, expected.days].entries()) {
    const chart = charts.nth(i);
    if (!count) {
      await chart.getByText('No games recorded in this period.').waitFor();
      continue;
    }
    const slider = chart.getByRole('slider');
    const last = await slider.getAttribute('max');
    if (i === 0) assert.equal(await chart.locator('.column').count(), 24);
    else
      assert.equal(
        (await chart.locator('polyline').getAttribute('points')).split(' ').length,
        Number(last) + 1,
      );
    const position = { x: 1, y: 20 };
    if (touch) await slider.tap({ position });
    else await slider.hover({ position });
    assert.equal(await slider.inputValue(), '0');
    await slider.press('End');
    assert.equal(await slider.inputValue(), last);
    assert(
      (await chart.locator('.readout').innerText()).includes(await slider.getAttribute('aria-valuetext')),
    );
  }
}

(async () => {
  const base = process.env.DEMO_URL || 'http://127.0.0.1:5374';
  const db = new Client({ connectionString: process.env.DATABASE_URL });
  await db.connect();
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    for (const width of [1440, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 1000 }, hasTouch: width === 390 });
      page.setDefaultTimeout(9000);
      const errors = [];
      page.on('pageerror', (e) => errors.push(e.message));
      page.on('console', (m) => {
        if (m.type() === 'error') errors.push(m.text());
      });
      const panel = page.locator('.insights');
      const verify = async (min, max, patch) => {
        const q = new URL(page.url()).searchParams;
        const { rows } = await db.query(
          `select coalesce(c.slug,'unknown-'||s.civ) as name, count(distinct g.id)::int games,
            count(*)::int picks, count(*) filter(where s.won)::int wins
           from game g join seat s on s.game=g.id left join catalog c on c.id=s.civ
           where g.mode=$1 and g.elo>$2 and g.elo<=$3 and ($4 or not g.mirror)
           and ($5::text is null or g.map=$5) and ($6::int is null or g.patch=$6)
           and (g.patch is null or exists(select from patch p where p.number=g.patch and published))
           and g.size>1 and g.seconds between 300 and 10800 group by 1`,
          [q.get('mode') || 'random_map', min, max, q.has('mirrors'), q.get('map'), patch],
        );
        const total = rows.reduce((sum, row) => sum + row.picks, 0);
        const eligible = rows.filter((row) => row.games >= 50);
        assert.equal(await panel.locator('.crest').count(), eligible.length);
        const { picks, wins } = eligible.find((row) => row.name === 'britons');
        const expected =
          'Britons, ' +
          ((100 * wins) / picks).toFixed(2) +
          '% win rate, ' +
          ((100 * picks) / total).toFixed(2) +
          '% pick rate, ' +
          picks +
          ' picks';
        assert.equal(
          await panel.locator('.crest[aria-label^="Britons,"]').getAttribute('aria-label'),
          expected,
        );
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      };
      await page.goto(base + '/insights?patch=all', { waitUntil: 'networkidle' });
      await checkActivity(page, db, width === 390);
      const first = panel.locator('.crest').first();
      await first.scrollIntoViewIfNeeded();
      await page.waitForTimeout(800);
      if (width === 390) await first.tap();
      else await first.click();
      assert.equal(await first.getAttribute('aria-pressed'), 'true');
      await panel.getByLabel('Compare civilization').selectOption('britons');
      assert.equal(await panel.locator('.detail').innerText(), 'Britons ↗');
      await verify(-1, 999999, null);
      const btn = (label) => panel.getByRole('button', { name: label, exact: true });
      const clock = panel.locator('.axis strong');
      const { rows: calendar } = await db.query(
        'select number::text, description from patch where published order by released desc, patch.number desc limit 5',
      );
      const patches = calendar.reverse().map((p) => p.number);
      const labels = calendar.map((p) => [p.number, p.description].filter(Boolean).join(' · '));
      assert.deepEqual(await panel.locator('.timeline [aria-label^="Show patch"]').allTextContents(), labels);
      for (const [i, id] of patches.entries()) {
        assert.equal(await page.locator(`[name=patch] option[value="${id}"]`).textContent(), labels[i]);
      }
      assert(patches.length > 1);
      await btn('Play patches').click();
      await btn('Pause patches').click();
      assert.equal(await clock.innerText(), 'Patch ' + labels[0]);
      await verify(-1, 999999, patches[0]);
      await btn('Show patch ' + labels.at(-2)).click();
      const position = await panel.locator('.crest.active').getAttribute('style');
      await btn('Play patches').click();
      await panel.getByText('Patch ' + labels.at(-1), { exact: true }).waitFor();
      assert.notEqual(await panel.locator('.crest.active').getAttribute('style'), position);
      await verify(-1, 999999, patches.at(-1));
      assert((await panel.locator('line').count()) > 0);
      assert((await panel.locator('.tracks g:not(.highlight)').count()) === 0);
      assert((await panel.locator('.tracks .highlight').count()) >= 1);
      await panel.getByLabel('Spread crests').uncheck();
      await panel.getByLabel('Trails').uncheck();
      assert.equal(await panel.locator('line').count(), 0);
      await panel.getByLabel('Trails').check();
      await panel.getByLabel('Spread crests').check();
      await panel.locator('.crest.active').press('Enter');
      assert.equal(await panel.getByLabel('Compare civilization').inputValue(), '');
      await page.goto(
        base + '/insights?mode=team_random_map&patch=all&min=900&max=1700&cuts=1200&map=arabia&mirrors=on',
        { waitUntil: 'networkidle' },
      );
      await verify(900, 1700, null);
      await checkActivity(page, db, width === 390);
      assert.equal(await panel.getByLabel('Min games per civ').count(), 0);
      await panel.getByText(/at least 50 games/).waitFor();
      await panel.getByLabel('Insights Elo').selectOption('0');
      await verify(900, 1200, null);
      await panel.getByLabel('Insights Elo').selectOption('1');
      await verify(1200, 1700, null);
      await panel.getByLabel('Compare civilization').selectOption('britons');
      await btn('Show patch ' + labels.at(-1)).click();
      await panel.getByText(/No civilization reached 50 games/).waitFor();
      assert.equal(await panel.locator('.crest').count(), 0);
      const link = new URL(await panel.locator('.detail').getAttribute('href'), base);
      assert.equal(link.pathname, '/civs/britons');
      for (const [key, value] of new URL(page.url()).searchParams) {
        assert.equal(link.searchParams.get(key), key === 'patch' ? patches.at(-1) : value);
      }
      await page.goto(base + '/insights?patch=' + patches[0], { waitUntil: 'networkidle' });
      assert.equal(await btn('Show patch ' + labels.at(-1)).count(), 0);
      assert.equal(await page.locator('#rankings').count(), 0);
      assert.deepEqual(errors, []);
      console.log(width, 'Insights patch playback, trails, navigation and filtered rates matched PostgreSQL');
      await page.close();
    }
  } finally {
    await db.end();
    await browser.close();
  }
})();
