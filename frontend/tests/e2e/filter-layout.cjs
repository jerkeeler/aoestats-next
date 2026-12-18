// Filter fields keep their gaps and stay inside the panel in every state and layout.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

const problems = () => {
  const form = document.querySelector('form.filters');
  const label = (el) => (el.textContent || el.tagName).trim().replace(/\s+/g, ' ').slice(0, 16);
  const box = (el) => el.getBoundingClientRect();
  const fields = [...form.children]
    .flatMap((el) => (el.classList.contains('dates') ? [...el.children] : [el]))
    .filter((el) => el.getClientRects().length && el.type !== 'hidden');
  const found = [];
  fields.forEach((a, i) =>
    fields.slice(i + 1).forEach((b) => {
      const [A, B] = [box(a), box(b)];
      const apart = A.right <= B.left + 0.5 || B.right <= A.left + 0.5;
      const stacked = A.bottom <= B.top + 0.5 || B.bottom <= A.top + 0.5;
      if (!apart && !stacked) found.push(`${label(a)} overlaps ${label(b)}`);
    }),
  );
  const panel = box(form);
  const pad = parseFloat(getComputedStyle(form).paddingLeft);
  for (const el of fields) {
    const { left, right } = box(el);
    if (left < panel.left + pad - 0.5 || right > panel.right - pad + 0.5)
      found.push(`${label(el)} leaves the panel`);
  }
  for (const el of form.querySelectorAll('select, input[type=number], input[type=date]'))
    if (el.getClientRects().length && el.scrollWidth > el.clientWidth + 1)
      found.push(`${label(el)} is clipped`);
  if (document.documentElement.scrollWidth > innerWidth) found.push('the page scrolls sideways');
  return found;
};

(async () => {
  const base = process.env.DEMO_URL || 'http://127.0.0.1:5274';
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  try {
    const states = {
      'default dates': ['/', false],
      'custom dates': ['/', true],
      'all patches': ['/?patch=all', false],
      'pinned quarters': ['/?from=2025-01-01&to=2025-09-30&interval=quarter', false],
    };
    // Both sides of each breakpoint, plus common laptop and phone widths.
    for (const width of [1728, 1440, 1298, 1297, 1100, 851, 850, 390]) {
      const p = await browser.newPage({ viewport: { width, height: 900 } });
      for (const [state, [path, custom]] of Object.entries(states)) {
        await p.goto(base + path, { waitUntil: 'networkidle' });
        if (await p.locator('.mobile-filter').isVisible()) await p.locator('.mobile-filter').click();
        if (custom) {
          const quick = p.getByRole('combobox', { name: 'Dates (UTC)' });
          // Demo seeds without recent games open on a patch.
          if (!(await quick.isVisible())) await p.getByLabel('By date').check();
          await quick.selectOption('');
          await p.locator('[name=from]').waitFor();
        }
        assert.deepEqual(await p.evaluate(problems), [], `${width}px, ${state}`);
      }
      await p.close();
    }
    console.log('Filter fields keep their gaps at 8 widths in 4 states');
  } finally {
    await browser.close();
  }
})();
