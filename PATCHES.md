# Age II patch assignment

## First setup or upgrade

Run the following commands from `backend` with `DATABASE_URL` set to the application database. Use the maintenance account. The web login only needs permission to read the patch calendar.

```sh
uv run python -m aoestats.db.schema
uv run python -m scripts.patches --discover --backfill
```

In Docker, the init service upgrades the schema. Use the same Compose files as the application to run `age2_stack exec -T maintenance /app/.venv/bin/python -m scripts.patches --discover --backfill` after initialization.

For a historical restore, load the PostgreSQL dump and run the migration before discovery. The migration preserves the assigned patch number and publication status, and projects the old notes link and description. Redux did not retain the Relic game mod ID in its raw match model. Carry over the recent collector's inbox and matches before the final backfill. Keep the historical Parquet archive separate.

The first backfill reads game mods from the existing inbox. It can rewrite many rows and rebuild summaries, so schedule it off peak. Verify a backup and allow for table and index growth. Stop collection during a large historical cutover. Readers see the previous committed data until the transaction completes. Add `--dry-run` to execute the same database work and roll it back. A dry run can still take locks and consume disk space.

## What happens after an update

- Beat schedules `jobs.detect_patches` at 00:10, 06:10, 12:10 and 18:10 UTC on the maintenance queue. It checks the [official Age of Empires news feed](https://www.ageofempires.com/wp-json/wp/v2/posts?search=Age+of+Empires+II&search_columns%5B%5D=post_title&per_page=100&_fields=title%2Cdate_gmt%2Clink&page=1) for numbered Age II Definitive Edition updates, patches and hotfixes. Previews, franchise announcements and other games are ignored. The command-line `--discover` flag checks all pages.
- A new official release is staged with its notes URL, title, UTC publication time and date. Publication time is an estimate of the rollout unless an operator supplies an exact start. Existing release dates, links, descriptions, publication decisions and assigned game mods are retained.
- Every 15 minutes, `jobs.sync_patches` looks for newly observed builds in ranked games. It continues when the news feed is unavailable. The standalone ladder collector can use the same calendar, but only Beat schedules automatic checks. Run `uv run python -m scripts.patches` for a manual build check.
- Each patch can own one unique `gamemod_id`. The detector considers when each ID was first observed, excludes previously claimed IDs and uses the highest candidate during the release window. This follows AoM's default when several IDs are available. The UTC release day accommodates notes appearing a little after the new build. A release may include several unannounced hotfix builds. Review the assignments below after a historical import, especially for sparse periods.
- A known game mod takes precedence over the calendar. For other matches, use the latest release whose start is at or before match start. Date-only entries fall back to 00:00 UTC, with the next release as the exclusive end. New matches without a covering release remain unassigned. A later calendar update reconciles them. Historical matches marked `patch_locked` retain their imported assignment.
- Newly discovered official releases publish when their build has an eligible ranked game. A single game is evidence of a build, not a statistically strong sample. The frontend can warn about small samples. Explicitly staged or unpublished manual releases stay under operator control.
- Routine rollovers rebuild affected summary groups, retain unrelated history and change the cache version. Full backfills rebuild the summaries when assignments change. No manual cache flush is needed.

## Inspect and correct

```sql
select p.number, p.released, p.started_at, p.gamemod_id, p.published,
       p.url, count(g.id) as games
from patch p left join game g on g.patch = p.number
group by p.number order by p.released desc, p.number desc;

select g.gamemod_id, g.patch, min(g.started), max(g.started), count(*) as games
from game g
left join patch p on p.gamemod_id = g.gamemod_id
where g.mode not in ('custom','unclassified','tournament')
  and (p.number is null or g.patch is distinct from p.number)
group by g.gamemod_id, g.patch order by max(g.started) desc;
```

The second query includes timestamp fallbacks. Check unannounced hotfixes and locked historical assignments before changing anything. Use a reviewed build ID and exact UTC time if available. To create or change an entry, supply the corresponding values in the environment and run the following command.

```sh
uv run python -m scripts.patches --number "$PATCH_NUMBER" --start "$START_UTC" \
  --url "$OFFICIAL_NEWS_URL" --description "$TITLE" --gamemod-id "$GAME_MOD" --published
```

The start time requires an ISO 8601 timezone. Use `--no-published` to keep the release unpublished. Supplying just the patch number and the desired fields edits an existing release. Only HTTPS links under the official Age of Empires news path are accepted. If Relic changes the advertised build checksums, use `--app-binary-checksum` and `--data-checksum` on the corresponding patch. The lobby poller reads the latest active release's checksums at the start of each scan. Explicit non-placeholder values in `AGE2_APP_BINARY_CHECKSUM` or `AGE2_DATA_CHECKSUM` take priority. The public notes feed does not provide these checksums.

Controller-only ranked Random Map and Team Random Map are included in the reconciliation sweep as ladder IDs 15 and 16. If `LADDERS` is overridden, include both IDs explicitly.
