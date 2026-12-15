import { error, fail } from '@sveltejs/kit';
import { markdownSource, type ChangelogText } from '../../../lib/changelog';
import { db } from '../../../lib/server/db';
import { write } from '../../../lib/server/admin';

type Entry = { id: string; revision: string; released: string; changes: ChangelogText };

export async function load({ locals }) {
  if (!locals.adminId) error(403);
  const entries = await db.query<Entry>(`select id::text,xmin::text revision,released::text,
    changes from news order by news.released desc, news.id desc`);
  return {
    entries: entries.rows.map(({ changes, ...entry }) => ({ ...entry, markdown: markdownSource(changes) })),
    today: new Date().toISOString().slice(0, 10),
  };
}

export const actions = {
  default: async ({ request, locals }) => {
    if (!locals.adminId) error(403);
    const form = await request.formData();
    const field = (name: string) => String(form.get(name) ?? '').trim();
    const id = field('id'),
      revision = field('revision'),
      decision = field('decision');
    if (id && (!/^[1-9]\d{0,18}$/.test(id) || BigInt(id) > 9223372036854775807n)) error(400);
    const stale = () => fail(409, { message: 'This entry has changed. Reload before trying again.' });
    if (decision === 'remove') {
      if (!id || field('confirm') !== id) return fail(400, { message: 'Confirm removal first.' });
      const result = await write((client) =>
        client.query('delete from news where id=$1 and xmin::text=$2', [id, revision]),
      );
      return result.rowCount ? { message: 'Entry removed.' } : stale();
    }
    if (decision !== (id ? 'save' : 'publish')) error(400);
    const released = field('released');
    const markdown = String(form.get('changes') ?? '').replace(/\r\n?/g, '\n');
    const time = Date.parse(released);
    if (
      !markdown.trim() ||
      markdown.length > 20000 ||
      !/^\d{4}-\d\d-\d\d$/.test(released) ||
      !Number.isFinite(time) ||
      new Date(time).toISOString().slice(0, 10) !== released ||
      time > Date.now()
    )
      return fail(400, {
        message: 'Enter a valid release date through today and at least one change.',
      });
    const values = [released, JSON.stringify({ markdown })];
    const result = await write((client) =>
      id
        ? client.query(
            `update news set released=$1,changes=(coalesce(changes,'{}'::jsonb) - 'changes') || $2::jsonb
          where id=$3 and xmin::text=$4 returning id::text`,
            [...values, id, revision],
          )
        : client.query('insert into news(released,changes) values($1,$2) returning id::text', values),
    );
    return result.rowCount
      ? { savedId: String(result.rows[0].id), message: id ? 'Entry updated.' : 'Entry published.' }
      : stale();
  },
};
