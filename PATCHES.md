# Age II patch assignment

## Owner administration

Open [aoestats.io/admin](https://aoestats.io/admin) to sign in through Steam. The public build has no owner or login routes. Caddy serves those paths from the separate owner build, which connects as `aoestats_admin` and has no shared Redis cache. Steam OpenID verifies one configured owner. Sessions last one day and logout revokes them.

For a server configured by the [agent runbook](docs/AGENT-ROLLOUT.md), set `ADMIN_STEAM_ID` to the owner's 17-digit SteamID64 and `ADMIN_DB_PASSWORD` to a distinct URL-safe random value in the protected `aoe.env`. Leave the password absent for a disabled login. The optional `DISCORD_WEBHOOK_URL` goes only to maintenance. Leave it blank to disable delivery.

Provision roles during bootstrap. When changing credentials later, stop the owner process first and rerun bootstrap in the maintenance window. Use the same RELEASE and STATS_CONFIG as the public stack.

```sh
ops/stack owner pull admin
# Only if initial provisioning or changed credentials require it
ops/stack aoe run --rm --no-deps init
ops/stack owner up -d --no-build --no-deps --pull never admin
```

For an image-only update with unchanged credentials, pull and verify the approved admin image, then run only the admin up command. The container has no published host port. Caddy needs the external `aoestats-owner-proxy` network and the current active AoE route. After changing the route template, run `ops/edge publish` and `ops/smoke aoe`. Verify that `/admin` leads to Steam while signed out, that unauthenticated patch and changelog requests return 403 and that signing out invalidates the session. To disable owner access stop the service, remove the owner credentials and rerun bootstrap in the maintenance window. Previously established database sessions survive a role login change.

- `/admin/patches` lists new builds, accepts manual additions and lets the owner edit existing releases. Times are UTC. Unchecking **Published** hides a patch from ranked statistics and keeps the calendar record. Patch changes take effect when the maintenance worker runs. Refresh the page to check completion.
- `/admin/changelog` publishes, edits and removes public changelog entries immediately. Write entries in Markdown. A preview above the save button uses the same renderer as the public page. Removal requires confirmation.

## Setup and operation

On first install, [Compose bootstrap](backend/scripts/setup/bootstrap.py) publishes [Update 188329](https://www.ageofempires.com/news/age-of-empires-ii-definitive-edition-update-188329/) before collection starts. It seeds only when both `patch` and `game` are empty. The release boundary uses the official news timestamp, 2026-10-27 17:04:41 UTC. The saved calendar and ranked histories identify Relic game mod `1824`. The verified lobby request uses `appBinaryChecksum=188329` and `dataChecksum=0`. The provider supplies `versionFlags` separately. Recheck the release and request settings before a later fresh install.

Run the Compose init service on upgrade to create the tables and grant public view access and separate operator and worker privileges. For standalone development, run `uv run python -m aoestats.db.schema` from `backend` with the maintenance database URL. Use the normal Celery Beat and maintenance services or run `uv run --env-file ../.env python -m scripts.patch_watch` with `DATABASE_URL` set for a standalone collector. The optional command `uv run --env-file ../.env python -m aoestats.integrations.discord` sends a real test message.

1. Every minute, the maintenance worker checks ranked games from the last 24 hours for unrecognized game mod IDs since the latest patch. It keeps one pending review per build and records the earliest observed game time. Older, custom and tournament games do not trigger alerts.
2. A match can supply binary and data checksums when its match ID and build agree. The worker also tries the Relic history lookup. Age II responses can omit these values. The owner can still review a build and supply checksums manually.
3. The worker posts the candidate to Discord, then edits that message when the decision changes. An unavailable webhook does not block publication. The official news task runs at 00:10, 06:10, 12:10 and 18:10 UTC. It suggests the newest numbered Age II update as form defaults without changing the calendar.
4. Review the number, start and official news link. Replace the suggested article title with two or three words describing the main change, such as “Naval overhaul”. The site displays this description beside the patch number in selectors. Approving a build records its game mod ID. Dismissing it suppresses further alerts for that ID. A manual patch can use a date alone for assignment if its game mod ID is unknown.
5. A known build takes precedence over the latest release at or before match start. Changing the start or mod reassigns unlocked games and refreshes affected summaries. Renumbering also carries locked historical associations forward. The statistics cache version changes atomically. Site metadata can take another minute to refresh.

## Historical imports

Only use `uv run python -m scripts.patches --discover --backfill` for an intentional archive import. This operator command imports the full official calendar and can automatically publish releases based on ranked game evidence. It bypasses the normal review queue. Verify a backup, stop collection during a large cutover and allow space for rebuilding summaries. Use `--dry-run` to roll back the work after reporting counts. Dry runs still take locks.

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
