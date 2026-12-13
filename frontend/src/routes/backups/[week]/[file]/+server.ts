import { error } from '@sveltejs/kit';
import { createReadStream } from 'node:fs';
import { join } from 'node:path';
import { Readable } from 'node:stream';
import { directory, readWeek } from '../../../../lib/server/backups';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ params, request }) => {
  const week = await readWeek(params.week);
  const file = week?.files.find((f) => f.name === params.file);
  if (!week || !file) error(404, 'Export unavailable');
  const path = join(directory, week.week, file.name);
  const body =
    request.method === 'HEAD' ? null : (Readable.toWeb(createReadStream(path)) as ReadableStream<Uint8Array>);
  return new Response(body, {
    headers: {
      'Content-Type': 'application/vnd.apache.parquet',
      'Content-Length': String(file.size),
      'Content-Disposition': 'attachment; filename="aoestats-' + week.week + '-' + file.name + '"',
      ETag: '"' + file.sha256 + '"',
      'Cache-Control': 'public, max-age=3600',
    },
  });
};
