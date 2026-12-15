import { expect, test } from 'vitest';
import { markdownSource, renderChangelog } from '../src/lib/changelog';

test('older paragraphs and lists still render without rewriting entries', () => {
  expect(renderChangelog(markdownSource({ changes: ['One', 'Two'] }))).toBe('<p>One</p>\n<p>Two</p>');
  expect(renderChangelog(markdownSource({ changes: ['- One', '- Two'] }))).toContain('<ul>');
});

test('keeps indentation and line breaks in saved Markdown', () => {
  const markdown = '    code\n\n**New**  \nNext line';
  expect(markdownSource({ markdown })).toBe(markdown);
  expect(renderChangelog(markdown)).toContain('<pre><code>code');
  expect(renderChangelog(markdown)).toContain('<strong>New</strong><br />');
});

test('escapes raw markup and filters dangerous URLs', () => {
  const html = renderChangelog('<script>alert(1)</script>\n\n[link](javascript:alert(1))');
  expect(html).toContain('&lt;script&gt;');
  expect(html).not.toContain('<script>');
  expect(html).not.toContain('javascript:');
});
