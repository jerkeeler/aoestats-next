// Run against the local demo build. Simulate a carry, a correction and an outage.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
  const origin = process.env.DEMO_URL || 'http://127.0.0.1:5274';
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    const page = await browser.newPage({ viewport: { width: 1320, height: 800 } });
    page.setDefaultTimeout(7500);
    const response = await page.request.get(origin + '/api/match-count');
    assert.equal(response.status(), 200);
    const { total } = await response.json();
    assert(total > 0 && Number.isSafeInteger(total));

    const sequence = [9999999, 10000000, 9999999, null, 10000001];
    let polls = 0;
    await page.route('**/api/match-count', (route) => {
      const total = sequence[polls++];
      return route.fulfill({ status: total == null ? 503 : 200, json: { total } });
    });
    await page.goto(origin + '/?min=1000');
    const reading = page.locator('.ticker .reading');
    const reels = page.locator('.reels');
    const filtered = await page.locator('.total strong').innerText();
    const expectTotal = async (text) => {
      await reading.filter({ hasText: text }).waitFor({ state: 'attached' });
      assert.equal(await reels.textContent(), text);
      assert.equal(await page.locator('.total strong').innerText(), filtered);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    };
    await expectTotal('9,999,999');
    await page.evaluate(() => document.fonts.ready);
    const before = await page.locator('.total').boundingBox();
    await expectTotal('10,000,000');
    const after = await page.locator('.total').boundingBox();
    assert(Math.abs(before.x - after.x) < 1 && before.y === after.y);
    assert.equal(await reels.locator('.roll').count(), 8);
    assert.equal(await reels.locator('.roll').last().getAttribute('data-old'), '9');
    assert(await reels.evaluate((e) => e.getAnimations({ subtree: true }).length > 0));
    await page.setViewportSize({ width: 320, height: 800 });
    await expectTotal('9,999,999');
    assert(await reels.evaluate((e) => e.classList.contains('down')));
    await page.locator('.ticker .live').waitFor({ state: 'detached' });
    assert.equal(await reading.textContent(), '9,999,999');
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await expectTotal('10,000,001');
    assert.equal(await reels.evaluate((e) => e.getAnimations({ subtree: true }).length), 0);
    assert.equal(polls, sequence.length);
    console.log('Match count polling, carry, correction, outage recovery and reduced motion passed');
  } finally {
    await browser.close();
  }
})();
