# aoestats Next architecture and decisions

PostgreSQL owns the match history, processing state and published statistics. Python workers write them. SvelteKit reads them through a restricted login. A web restart can therefore leave collection running, and the site can serve the last committed statistics during an upstream outage.

The [deployment diagram](architecture.svg) shows the host and network boundaries. This diagram follows one ranked match through the standard live stack.

```mermaid
flowchart TD
    Session["Shared session producer"] -->|Age II file, read only| Lobby["Lobby poller"]
    Lobby -->|Complete snapshots| Live["PostgreSQL live_scan and live_match"]
    Live -->|Claim due IDs| Dispatch["Dispatch"]
    Beat["Celery Beat"] -->|Schedule recovery| Dispatch
    Dispatch --> Broker["Redis broker"]
    Broker --> Priority["Priority worker"]
    Beat -->|Schedule ladder sweep via broker| Maintenance["Maintenance worker"]
    Priority -->|History by match ID| Ingest["Validate and ingest"]
    Maintenance -->|Recent profile histories| Ingest
    Ingest --> Records["PostgreSQL game, seat and pending_game"]
    Records --> Refresh["Refresh summaries and stats_state"]
    Refresh --> Views["Published views"]
    Views --> Web["SvelteKit public site and API"]
    Refresh -->|After commit, publish total| Cache["Disposable Redis cache"]
    Web <-->|Read total and cache reports| Cache
```

## Discovery and delivery

**Death Match spans two matchmaking systems.** Relic assigns ranked custom lobbies to the same ladders as historical Death Match games. The [catalog](../backend/aoestats/matches/data/relic_match_types.toml) groups types 2 and 60 under `death_match` and types 3–5 and 61 under `team_death_match`. Players choose lobby titles, so [ranked detection](../backend/aoestats/matches/catalog.py) accepts types 60 and 61 regardless of the description. All other supported types still require `AUTOMATCH`.

**Two collectors cover different gaps.** [Lobby snapshots](../backend/aoestats/integrations/relic/lobbies.py) detect games quickly. The [poller](../backend/aoestats/workers/lobbies.py) compares complete scans because a missing page could otherwise make hundreds of games appear to end at once. A rejected, malformed, repeating or capped scan leaves the previous snapshot intact. A successful empty response can still be misleading. Check the build settings and session if a busy period suddenly shows zero lobbies.

The [ladder collector](../backend/aoestats/workers/collector.py) checks top profiles and advances saved pages across eight ladders. It fetches recent histories for changed or stale profiles. A 15-minute sweep can recover matches missed between scans or during outages. Its history window is finite, so collection cannot guarantee every ranked game. The [local lobby-only setup](LOCAL-LIVE.md) deliberately disables this sweep to measure the lobby path in isolation.

**PostgreSQL tracks outstanding work.** The [delivery code](../backend/aoestats/workers/jobs.py) can safely retry a task even if a broker message was lost or delivered twice.

| Transition in [live_match](../backend/aoestats/db/models.py) | Reason |
| --- | --- |
| `live` → `pending` | A complete scan no longer sees the ID. The same transaction records `missing_at` and advances `live_scan`. Results may still be unavailable. |
| `pending` with a lease | Dispatch claims up to ten IDs for 90 seconds. The priority worker fetches history outside the database transaction. Only the matching lease can finish the job. Beat checks for due work every five seconds. |
| `pending` or `failed` → `live` | The lobby reappeared. Clearing the lease prevents a late response from completing an obsolete request. |
| `pending` → `done` or `ignored` | A new or already stored game counts as done. Unsupported results are skipped. A done row can refer to a game the ladder sweep already stored. |
| `pending` → retry or `failed` | Missing results, lookup errors and invalid records retry with backoff from five seconds to five minutes. The ninth unsuccessful attempt ends automatic retry. |

Daily cleanup removes finished and ignored monitoring rows after one day and failed rows after 30 days. Use `game` for durable history. Use `live_match` to diagnose recent delivery. The Redis broker persists messages with eviction disabled. The separate web cache may evict entries under pressure.

## Writes and corrections

1. [Parsing](../backend/aoestats/matches/parsing.py) chooses dated civilization mappings, validates both teams and computes game duration and average pregame Elo. The [provider contract](../backend/aoestats/integrations/relic/provider.py) keeps private decoding and session handling outside this repository. [Ingestion](../backend/aoestats/matches/ingest.py) keeps a sanitized problem and at most a validated build ID in new inbox payloads. Recovery fetches a fresh record by ID.
2. A Relic game uses the key `r:<match ID>`. Only a successful insert adds seats and a `pending_game` row, in the same transaction. This protects both paths against duplicates. The web cache can disappear without losing pending work.
3. [Summary refresh](../backend/aoestats/db/summary.py) consumes pending IDs, updates the aggregate tables and ranked blocks, and changes the count, timestamp and revision in `stats_state` atomically. A rollback preserves pending work. Existing game corrections require rebuilding the affected groups because the incremental path only adds new games.
4. [Patch assignment](../backend/aoestats/patches.py) prefers the matching game mod ID. Otherwise it uses the latest release effective at game start. A date-only release starts at midnight UTC. [Owner approvals](../backend/aoestats/patch_review.py) queue work for maintenance so reassignment and summary changes share a transaction. Preserve locked historical assignments. See [patch operations](../PATCHES.md) for exceptions such as renumbering.

When changing transactions, preserve the PostgreSQL advisory lock order. Ingestion takes the calendar lock (`491725`) shared and calendar changes take it exclusively before summary refresh (`491721`). The collector (`491722`) and lobby poller (`491723`) each hold a separate session lock to prevent overlapping runs. These locks do not prevent duplicate scheduling.

## Statistics and counts

The public page loader and [stats API](../frontend/src/routes/api/stats/+server.ts) share [report()](../frontend/src/lib/server/stats.ts). The API also adapts older Redux parameters through [legacy.ts](../frontend/src/lib/legacy.ts). Preserve the same filter meaning across both entry points and [Insights](../frontend/src/lib/server/insights.ts).

| Reading | Scope and freshness |
| --- | --- |
| `live_scan.ranked_count` | Ranked lobbies visible in the last complete scan. Games can still be in progress. |
| Homepage ticker and `/api/match-count` | All stored games across modes and patches. The [ticker](../frontend/src/lib/MatchTicker.svelte) polls every five seconds while visible and retains its last good value on errors. |
| Footer | The same database total and summary time, cached for one minute by [siteData()](../frontend/src/lib/server/site.ts). |
| Ranked page and `/api/stats` | Eligible published results for the selected mode, patch or dates, map, mirrors and Elo range. The ticker can advance without changing a filtered report. |

**Game modes change on the catch-up schedule.** A backfill seeds `stats_state.ranked_modes`. The [ladder collector](../backend/aoestats/workers/collector.py) refreshes it once at the end of each 15-minute sweep, including idle sweeps. Lobby batches leave it alone. A lobby-only stack keeps its seeded list until the next sweep or full rebuild. Page and API requests read the saved list with the statistics revision. Older schemas cache a fallback list in the web process for 15 minutes.

**Civilization comparisons respect the current filters.** Insights and the civilization win rate, rank and pick rate charts compare up to five published patches ending at the selected release. “All patches” uses the latest five for comparisons and the full selection for combined statistics. Patch selectors display the calendar description alongside the number and keep the number as the URL value.

**Game activity ignores page filters.** [Insights](../frontend/src/lib/server/activity.ts) counts each game once by UTC start time, including mirrors and all ladders. The histogram covers the last 90 UTC dates and includes all public games, even short games and public tournament results. The daily line uses ranked size and duration rules and starts on November 1, 2026 or the first day of the trailing two years, whichever comes later. Both windows include today. A zero means we recorded no qualifying games, which can also reflect a collection gap.

Summary refresh updates `game_hour` with all non-event ladder starts and the eligible ranked subset in the same transaction as ranked blocks. The patch key lets the published view hide private releases and lets corrections replace affected counts. The histogram adds tournament starts from the published game and event views so changes to stage visibility take effect without a rebuild.

**Reports default to recent dates.** A ranked page or `/api/stats` request without a patch or dates covers the last 90 UTC days including today, grouped by week. [The report](../frontend/src/lib/server/stats.ts) resolves the window on each request and marks the filters as rolling. Links and the filter form leave rolling dates out of the URL, so a shared link keeps following today. A ladder with no visible daily blocks in the window, or a schema without daily blocks, starts on its latest published patch as before. Civilization profiles then start on all patches. Redux-format API requests keep the latest patch so existing consumers see the same population.

**Date ranges replace patch selection.** [Time filters](../frontend/src/lib/time.ts) use the UTC start day of each match. Include both endpoints. Exclude undated games and private patches. Games without an assigned patch count when they have a start date. Every other preset resolves to fixed dates before navigation. Weeks start on the first selected day. Calendar months, quarters and years clip to the range. The 520-period limit bounds the size of the timeline.

Rankings, map shares, matchup counts and Elo charts use the combined population. Each period recomputes win rate, rank and share from its own counts. Rank movement compares the final two periods even when a period has no games. Missing observations leave a gap. Insights keeps the entire range when opening a civilization from a single frame.

All ladders share the same default chart bands. A December 2026 sample of published non-mirror picks put about 21%, 17%, 17%, 25% and 20% into bands split at 1000, 1100, 1200 and 1400. Splitting the last band at 2000 isolates the top 1.5% overall. Individual modes can differ substantially. Custom cutoffs and Quick Elo remain independent.

- Insights hides civilizations with fewer than 50 distinct games. The cutoff applies separately to each frame after combining the selected Elo bands. Hidden points do not affect the axes, quadrant averages or trails. All eligible picks still count toward pick rate.
- Both head-to-head axes use overall wins divided by picks for the selected filters and Elo band, highest first. Equal rates use alphabetical order. Each cell still measures the row civilization against that opponent.

**Map and teammate comparisons use the same ranked filters.** The Maps grid counts individual picks and wins for each civilization on each map. Pick rate uses all picks on that map. The win rate difference uses the civilization's combined win rate across the filtered maps, including maps outside the ten visible columns. Combine counts before computing rates across Elo bands.

Team ladders compare 2v2, 3v3 and 4v4 separately. [TeamCounts](../frontend/src/lib/server/teams.ts) counts each distinct civ and each unordered pair of different civs once per side, after resolving aliases. A side with two Britons and one Frank contributes one Britons–Franks observation. Both sides can contribute when filters allow mirrors. The diagonal stores individual totals for the baseline. A civilization profile retains all individual totals and only pairs involving that civilization.

[Synergy](../frontend/src/lib/matrix.ts) subtracts the expected win rate from the pair’s win rate together. Subtract shared teams from each civ’s totals to get A’s win rate without B and B’s without A. Add those rates and subtract 50 percentage points, then clamp the result to 0–100%. This accounts for both civs’ individual advantages over 50%. Omit the expectation, synergy and margin when either civ never played apart. Flag samples below 20 teams together or for either civ apart.

For each of the three rates p (in percent) from n teams, estimate the 95% margin in percentage points as `1.96 × √(p × (100 − p) / n)`. At 0% or 100%, use the [Wilson interval](../frontend/src/lib/interval.ts) width to avoid a zero margin. Combine the three margins by taking the square root of the sum of their squares. Only color a synergy when its absolute value exceeds that margin. This approximation treats outcomes as independent even when teams share a game or players return. Map preferences, other teammates and player skill can also explain differences.

On team ladders, the Team synergies matrix sits below Head-to-head with independent controls. For each civilization, count positive partners minus negative partners across the selected team size and Elo band. Ignore neutral, faded and missing cells. Break ties by team win rate, then name. The Win rate view uses team win rate alone, with alphabetical ties. Because both teammates share the same result, the highest ranks appear at the top of the rows and the right of the columns. Apply the top 10 or 20 limit before reversing the columns.

**Mastery compares groups of players.** [The daily worker](../backend/aoestats/db/mastery.py) counts earlier eligible 1v1 Random Map games by profile and canonical civilization. Equal start times have the same prior count. We include mirrors in experience and exclude pending games, private patches, events, missing times and picks without a known civilization, positive profile ID or result. Collection gaps mean zero prior games indicates a first observation. Selective retention, map choice and matchmaking can all change win rates across groups.

The private `mastery_pick` snapshot caps prior counts at 51. The [aggregate function](../backend/migrations/versions/0006_mastery_reports.py) applies date or patch, map, Elo bounds and mirror filters to outcomes. It combines Elo splits and groups by player within each band before counting players. The web role can read grouped results only. Three unfiltered non-mirror reports use `mastery_summary`: the latest patch, all patches and the default dates. The worker stores the default dates for the current UTC day and the next, so the report stays stored after midnight. The snapshot only changes in a rebuild, which replaces the summary in the same transaction, so a stored report always equals the aggregate function for the same dates. Other date reports, and default dates the worker has not stored, call the aggregate function. Both paths use the same calculation. Cache keys use `mastery_at` so daily changes invalidate reports independently of the live game count.

**Specialization measures recent concentration.** For a pick at time T, count the same player's eligible games in [T − 90 days, T) across all civilizations before applying page filters. With fewer than 20 earlier games, leave the pick unclassified. Otherwise mark it as a specialist pick if at least half used this civilization. Report specialist picks divided by classified picks for that civilization. Require at least 200 classified picks from 50 distinct players across all bands. Coverage divides classified picks by all filtered picks, including those without enough history. The query repeats the civilization totals on each band. Read them once.

The [curve](../frontend/src/lib/mastery.ts) groups picks into 0, 1–20, 21–50 and more than 50 prior games. Each displayed point requires 200 picks and 50 players. For the approximate 95% interval around pooled win rate p, sum the squared residuals (wins − p × picks) across players, multiply by k/(k−1) for k players, then divide the square root by total picks and multiply by 1.96. This allows correlated outcomes within a player. The baseline includes all snapshot picks for that civilization under the filters. Insights requires the first two groups. It subtracts first-game win rate from the 1–20 and 21–50 rates independently, before rounding. The 1–20 share uses all the civilization’s filtered picks as its denominator. The table shows the two later groups independently and sorts missing rates last. The Insights chart holds first-game win rate constant on the horizontal axis and draws a vertical trail from 1–20 to 21–50 when both qualify. Only the table and civilization curve include 50+. The curve keeps counts visible when a group falls below either minimum.

For a win rate gap, calculate each player's residual for each group as (wins − p × picks) / total group picks. Use zero when a player only appears in the other group. Sum the squared differences between the two residuals and apply the same correction over distinct players in either group. This accounts for players contributing to both rates. Show gaps in neutral text when the approximate 95% interval includes zero. These intervals describe individual comparisons and do not adjust for ranking many civilizations.

At 04:25 UTC Beat schedules a full replacement so late arrivals correct later observations. The task takes the shared calendar lock then the mastery lock (`491726`). Full and affected summary rebuilds take the statistics lock before the mastery lock. Ordinary pending batches skip mastery. Calendar edits that change the latest public patch, visibility changes, reassignment and catalog remapping also rebuild experience because an older result can change a later band. Readers retain the previous snapshot until commit.

**Keep the fast and detailed queries equivalent.** Ranked summaries include games with more than one seat and durations from 300 to 10,800 seconds inclusive. Map share counts games, civilization share counts selections, and opponent comparisons pair seats on opposite teams. A team game contributes multiple pairs.

- [elo_stats](../backend/aoestats/db/aggregate.sql) stores the ceiling of average Elo. Integer bounds use `low < elo <= high`, so a game at 1199.5 and one at 1200 both belong in the band ending at 1200. The original average remains on `game`.
- [Ranked blocks](../backend/aoestats/db/ranked.py) group eligible games by mode, patch and UTC start day. The day counts days since 1970-01-01. Separate indexes on mode and day, and on mode and patch, let either filter skip unrelated blocks. Each game retains its Elo ceiling, duration, map, mirror flag and each seat's civilization ID, team and win flag. No player identifiers enter the blocks. The published view applies patch visibility. The [reader](../frontend/src/lib/server/blocks.ts) checks the current visible block IDs on a report miss and reuses up to 128 MiB of immutable game buffers per web process. Replacing a block assigns a new ID. The [aggregator](../frontend/src/lib/server/aggregate.ts) resolves catalog aliases at read time and applies filters before counting games, picks and opposite-team pairs.
- The first upgrade rebuilds blocks without pending IDs and sets `stats_state.ranked_days` in one transaction. See [upgrade and rollback](AGENT-ROLLOUT.md#daily-ranked-blocks). Date reports on earlier schemas and oversized selections read match rows with UTC timestamp bounds. The SQL path uses the same period starts as the block reader.
- Larger selections, a concurrent block replacement during a read and older schemas fall back to SQL. In that path, `matchup_stats` uses 100-point cells. A boundary at 1250 cuts a cell in half, so SQL uses game and seat rows for that comparison. Tournaments always use SQL. See the [benchmark](../PERFORMANCE.md).

**Cache invalidation follows commits.** [Report keys](../frontend/src/lib/server/cache.ts) include the statistics revision and a hash of query inputs. New revisions bypass old results. The [live total](../backend/aoestats/workers/match_count.py) instead publishes the absolute committed count under `aoe:match-count:<database>`. Redis WATCH guards concurrent publishers. A sweep republishes even on an idle cycle. The key expires after 15 minutes and the [endpoint](../frontend/src/routes/api/match-count/+server.ts) falls back to PostgreSQL on a miss or outage. A valid but stale cache value can survive until refresh or expiry.

## Publication and deployment

- The [theme selector](../frontend/src/routes/[...path]/+page.svelte) defaults to Dark. The HTML template applies saved preferences before the first paint. System follows changes to the device theme.
- The [public layout](../frontend/src/routes/+layout.svelte) loads Plausible only on `https://aoestats.io`. The Cloudflare Worker at `stats.aoestats.io` serves the site-specific tracker at `/js/script.js`. The [initializer](../frontend/src/app.html) directs the tracker to send events to the same Worker at `/api/event`. The public content security policy allows [both URLs](../frontend/src/lib/analytics.ts). The owner policy allows neither.
- [robots.txt](../frontend/static/robots.txt) points crawlers to the [sitemap](../frontend/src/routes/sitemap.xml/+server.ts), which includes maps and civilizations from published matches. Canonical URLs omit query strings. The server renders [link previews](../frontend/src/lib/server/metadata.ts) from the selected report so shared links retain their filters. Demo, unlisted, error and owner pages request `noindex`.
- [SQLAlchemy Core](../backend/aoestats/db/models.py) defines the application schema. [Alembic](../backend/migrations/env.py) takes the patch calendar lock followed by the statistics lock. It records completed revisions in `alembic_version`. [Revision 0001](../backend/migrations/versions/0001_baseline.py) creates missing tables and adopts existing installations. [Revision 0002](../backend/migrations/versions/0002_daily_blocks.py) splits patch blocks by UTC day. See [database migrations](../README.md#database-migrations) for the development workflow.
- [Bootstrap](../backend/scripts/setup/bootstrap.py) runs migrations, catalog sync, patch seeding, statistics refresh and role provisioning in one PostgreSQL transaction. A failure rolls back the revision and data together. Compose waits for init to succeed before starting web and workers. Standalone jobs assume an upgraded database.
- On a fresh live Compose database, bootstrap publishes the [initial patch](../PATCHES.md#setup-and-operation) before workers start. It leaves existing calendars and game history untouched. Later releases follow owner review.
- [Bootstrap](../backend/scripts/setup/bootstrap.py) provisions roles and [explicit views](../backend/aoestats/db/access.sql). The public login resolves unqualified tables in `published`. Worker grants cover ingestion and maintenance. The owner login can queue patch edits and manage news and sessions. For a new field, decide separately whether the public views, API and weekly downloads should expose it.
- [Vite](../frontend/vite.config.ts) selects separate public and owner routes and hooks at build time. Keep owner code in [src/owner](../frontend/src/owner) and its server hook. Exercise both builds and access denials when changing shared modules. Caddy sends `/admin`, its descendants, `/login`, `/login/callback` and `/_owner/*` to the separate owner service. Only the patch, changelog and logout endpoints accept POST. The owner hook checks session ownership and write origins, and limits login and callback traffic to 30 combined requests per minute per proxy peer. Cloudflare visitors can share a peer. Sign-in and administrative responses must bypass caches. Both builds share a browser origin, so scripts in the public site also need review for owner safety.
- [Weekly exports](../backend/aoestats/exports) publish selected fields from a consistent snapshot. Recovery needs a [private archive](../MIGRATION.md#backups-and-recovery). Historical import is a separate operation from starting collection on a fresh database.
- The [image workflow](../.github/workflows/images.yml) scans history before testing the data, public and owner images on pushes and pull requests. Only a push to upstream main grants the publishing job package write access. That job builds, tests and publishes the same SHA-tagged images. Deployment is a separate [operator action](AGENT-ROLLOUT.md). AoMStats shares Caddy and the session producer with AoE. It retains its own releases, data and queues.
- Both web builds log unexpected failures by route template. Provider and Discord calls suppress HTTP request logging and replace third-party exceptions with fixed messages. [Security guidance](../SECURITY.md) covers additional log sources outside these processes.
