import { error, fail } from '@sveltejs/kit';
import { db } from '../../../lib/server/db';
import { write } from '../../../lib/server/admin';

type Review = {
  id: number;
  gamemod_id: number | null;
  match_id: string | null;
  first_seen: Date | null;
  status: string;
  number: number | null;
  started_at: Date | null;
  url: string | null;
  description: string | null;
  app_binary_checksum: string | null;
  data_checksum: string | null;
};
type Suggestion = Pick<Review, 'number' | 'started_at' | 'url' | 'description'>;
type Release = Suggestion &
  Pick<Review, 'gamemod_id' | 'app_binary_checksum' | 'data_checksum'> & {
    number: number;
    revision: string;
    published: boolean;
    conflict: boolean | null;
  };

export async function load({ locals }) {
  if (!locals.adminId) error(403);
  const [reviews, releases, suggestion] = await Promise.all([
    db.query<Review>(`select id,gamemod_id,match_id,first_seen,status,number,started_at,url,description,
      app_binary_checksum,data_checksum from patch_review
      where status in ('pending','approved','conflict') order by first_seen desc`),
    db.query<Release>(`select p.number, coalesce(p.started_at,p.released::timestamp at time zone 'UTC') started_at,
      p.gamemod_id,p.url,p.description,p.published,p.app_binary_checksum,p.data_checksum,
      p.xmin::text as revision,e.conflict from patch p left join patch_edit e on e.original_number=p.number
      order by 2 desc nulls last,p.number desc`),
    db.query<Suggestion>(`select number,started_at,url,description from patch_suggestion s
      where not exists(select from patch where number=s.number or
      coalesce(started_at,released::timestamp at time zone 'UTC')>=s.started_at)`),
  ]);
  return {
    reviews: reviews.rows,
    releases: releases.rows,
    current: releases.rows.find((p) => p.published),
    suggestion: suggestion.rows[0],
  };
}

function notesLink(value: string) {
  try {
    const url = new URL(value);
    if (
      url.protocol === 'https:' &&
      ['www.ageofempires.com', 'ageofempires.com'].includes(url.host) &&
      !url.username &&
      !url.password &&
      /^\/news\/[a-z0-9-]+\/?$/i.test(url.pathname)
    )
      return url.origin + url.pathname;
  } catch {
    /* Show the validation message below. */
  }
}

export const actions = {
  default: async ({ request, locals }) => {
    if (!locals.adminId) error(403);
    const form = await request.formData();
    const field = (name: string) => String(form.get(name) ?? '').trim();
    const id = field('id');
    const action = field('decision');
    if (id && !/^[1-9]\d{0,8}$/.test(id)) error(400);
    const stale = () => fail(409, { message: 'This build has already been reviewed. Refresh the page.' });
    if (action === 'dismiss' && id) {
      const result = await write((client) =>
        client.query(
          "update patch_review set status='dismissed',reviewed_at=now(),reviewed_by=$2 where id=$1 and status in ('pending','conflict')",
          [id, locals.adminId],
        ),
      );
      return result.rowCount ? { message: 'Build dismissed.' } : stale();
    }
    const original = field('original');
    if (original && !/^[1-9]\d{0,8}$/.test(original)) error(400);
    if ((id && original) || action !== (original ? 'edit' : id ? 'approve' : 'add')) error(400);
    const number = field('number');
    const url = original && !field('url') ? '' : notesLink(field('url'));
    const start = field('start');
    const timestamp = new Date(start + 'Z');
    const description =
      field('description') || (original ? '' : 'Age of Empires II: Definitive Edition – Update ' + number);
    const mod = field('mod');
    if (
      !/^[1-9]\d{3,8}$/.test(number) ||
      url === undefined ||
      description.length > 300 ||
      !/^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?$/.test(start) ||
      !Number.isFinite(timestamp.getTime()) ||
      timestamp.toISOString().slice(0, start.length) !== start ||
      timestamp.getTime() > Date.now() ||
      (mod && !/^[1-9]\d{0,8}$/.test(mod))
    )
      return fail(400, {
        message: 'Enter a patch number, a valid past UTC time and an official Age of Empires news link.',
      });
    const binary = field('binary'),
      data = field('data');
    if (
      [binary, data].some(
        (v) => v && (!/^-?\d{1,19}$/.test(v) || BigInt(v) < -(2n ** 63n) || BigInt(v) >= 2n ** 63n),
      )
    )
      return fail(400, { message: 'Checksums must be signed 64-bit integers or blank.' });
    try {
      return await write(async (client) => {
        if (original) {
          const source = await client.query('select 1 from patch where number=$1 and xmin::text=$2', [
            original,
            field('revision'),
          ]);
          if (!source.rowCount)
            return fail(409, { message: 'This patch has changed. Reload before editing.' });
          const collision = await client.query(
            `select 1 from patch where number<>$1 and
            (number=$2 or gamemod_id=$3 or coalesce(started_at,released::timestamp at time zone 'UTC')=$4)`,
            [original, number, mod || null, timestamp],
          );
          if (collision.rowCount)
            return fail(409, {
              message: 'Another patch already uses this number, game mod ID or release time.',
            });
          await client.query('delete from patch_edit where original_number=$1 and conflict', [original]);
          await client.query(
            `insert into patch_edit(original_number,revision,number,started_at,url,description,
            gamemod_id,app_binary_checksum,data_checksum,published,reviewed_by)
            values($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)`,
            [
              original,
              field('revision'),
              number,
              timestamp,
              url,
              description,
              mod || null,
              binary || null,
              data || null,
              field('published') === 'on',
              locals.adminId,
            ],
          );
          return {
            message:
              'Changes queued for patch ' +
              original +
              '. The maintenance worker will update affected matches.',
          };
        }
        const duplicate = await client.query(
          `select 1 from patch where number=$1
          or coalesce(started_at,released::timestamp at time zone 'UTC') >= $2 or gamemod_id=$3`,
          [number, timestamp, mod || null],
        );
        if (duplicate.rowCount)
          return fail(409, {
            message: 'Use a new patch number and build, with a start after the current patch.',
          });
        const values = [number, timestamp, url, description, locals.adminId];
        const result = id
          ? await client.query(
              `update patch_review set number=$1,started_at=$2,url=$3,description=$4,reviewed_by=$5,
           reviewed_at=now(),status='approved' where id=$6 and status in ('pending','conflict')`,
              [...values, id],
            )
          : await client.query(
              `insert into patch_review(number,started_at,url,description,reviewed_by,reviewed_at,status,gamemod_id,app_binary_checksum,data_checksum)
           values($1,$2,$3,$4,$5,now(),'approved',$6,$7,$8)`,
              [...values, mod || null, binary || null, data || null],
            );
        if (!result.rowCount) return stale();
        return {
          message:
            'Patch ' +
            number +
            ' approved. The maintenance worker will publish it and refresh match statistics.',
        };
      });
    } catch (e) {
      if ((e as { code?: string }).code === '23505')
        return fail(409, { message: 'This patch or build is already in the review queue.' });
      throw e;
    }
  },
};
