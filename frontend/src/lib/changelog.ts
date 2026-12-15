import { micromark } from 'micromark';

export type ChangelogText = { markdown?: string; changes?: string[] };

// Older entries stored each paragraph separately. Keep them editable without a backfill.
export function markdownSource(entry: ChangelogText | null) {
  return entry?.markdown ?? entry?.changes?.join('\n\n') ?? '';
}

export function renderChangelog(markdown: string) {
  // Keep micromark's raw HTML and dangerous protocol protections enabled.
  return micromark(markdown);
}
