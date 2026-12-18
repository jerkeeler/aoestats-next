# Ranked page performance

## Daily block benchmark

[The regression test](frontend/tests/performance.test.ts) times `rankedReport()` against temporary PostgreSQL tables. It covers block lookup, payload transfer, the Node block cache and aggregation. It bypasses Redis and excludes rendering and the SQL fallback.

Run in `frontend/` with the [demo test environment](README.md#verification). The test requires a database ending in `_test` or `_bench`. It sets the search path to `pg_temp` and drops the fixture on disconnect. Ordinary `npm test` skips this benchmark unless you set `PERF_DATABASE_URL`.

```sh
PERF_DATABASE_URL="$TEST_DATABASE_URL" npm test -- tests/performance.test.ts --disableConsoleIntercept
```

The fixture generates 2,190,000 ranked 1v1 games across 73 patches, 50 civilizations and 12 maps. Each UTC day contains 1,000 games. The test checks how many blocks PostgreSQL returns, replaces seven block IDs to force a fresh read and fails if a repeat fetches any payload. Warm medians must stay below 40 ms for ranges up to 365 days and 125 ms for the other cases. These limits catch large regressions on the development Mac. Set `PERF_BUDGET_SCALE` to a measured host speed ratio on different hardware. This scales only the time limits.

The default report reads the last 90 days of daily blocks. On December 17, 2026, the local lobby database held 1,427,430 games, 619,726 of them in that window. Those blocks total 5 MB for Random Map and 12 MB for Team Random Map, close to the latest patch (4.5 MB and 9.7 MB). Without Redis and with warm block buffers, the built site returned the default rankings in 27–48 ms against 25 ms for the latest patch. A default civilization profile took 39 ms. Computing default-date [mastery](docs/ARCHITECTURE.md#statistics-and-counts) with `published.mastery()` took about 435 ms for all civilizations and put default Insights at about 490 ms against 17 ms for the latest patch. The daily rebuild now stores that report in `mastery_summary` for the current and next UTC day, which adds two aggregate calls to each rebuild. Insights reads the stored rows and only calls the function for dates the worker has not stored. The lobby database has not run revision `0007`, so the stored path is not timed there.

On December 16, 2026, the development Mac ran three paired comparisons with Node 22.22 and PostgreSQL 17 in Docker. The baseline used commit `fdcf763` and split the same games at the previous 512 KiB block threshold within each patch (146 blocks). The new reader used 2,190 daily blocks. Each run timed 11 calls per selection in the order below. The table reports medians across runs for the first call and for the median of the last seven calls.

| Selection | Previous first | Daily first | Previous warm | Daily warm |
| --- | ---: | ---: | ---: | ---: |
| Latest patch overview | 37.2 ms | 32.8 ms | 3.0 ms | 2.6 ms |
| All patches overview | 357.7 ms | 362.5 ms | 50.8 ms | 49.9 ms |
| All patches, Elo (937, 1567], split at 1211 | 61.2 ms | 62.4 ms | 39.2 ms | 40.5 ms |
| All patches, Britons | 104.0 ms | 78.3 ms | 66.3 ms | 61.7 ms |
| All patches, Arabia | 45.9 ms | 41.6 ms | 27.9 ms | 25.4 ms |
| Last seven days, weekly overview | — | 7.1 ms | — | 3.2 ms |
| 2025, monthly overview | — | 34.6 ms | — | 11.3 ms |
| 2025, weekly Britons | — | 13.5 ms | — | 14.2 ms |
| 2025, quarterly Arabia | — | 7.4 ms | — | 5.9 ms |
| 2025, weekly Insights | — | 11.0 ms | — | 12.2 ms |

Weekly Insights uses the median of three additional runs with the same fixture. The latest patch started with an empty Node cache. Loading all patches next fetched the remaining blocks. That first all-patch request varied from 358 to 508 ms with daily blocks and 358 to 437 ms previously. Later selections reused the loaded buffers except for the week with replaced IDs. The custom Elo median increased by 1.3 ms. The fixture exercises a single reader on a local database and cannot establish production tail latency.

## Map and teammate comparisons

The benchmark also generates 300,000 4v4 games on a separate ladder. It checks the Maps grid against the 2.19 million 1v1 games and exercises both the full teammate matrix and the smaller civilization profile. The development Mac recorded these warm medians in one run on December 16, 2026. Each team overview includes both opponent and teammate counts.

| Report | Games scanned | Warm median |
| --- | ---: | ---: |
| Maps, all patches | 2,190,000 | 48.0 ms |
| Team overview, latest patch | 30,000 | 14.6 ms |
| Team overview, all patches | 300,000 | 105.9 ms |
| Team Britons, all patches | 300,000 | 58.9 ms |

These timings exclude Redis, SQL fallback, serialization and browser rendering. The [demo parity test](frontend/tests/date-reports.test.ts) compares both paths separately. The SQL fallback reads individual seats because the existing summaries do not retain map-by-civilization counts or same-side pairs.

## Local browser measurements

On December 15, 2026, the development Mac served the public Docker build from the `aoe` database with about 2.2 million matches. The Tailscale route connected directly to Node, bypassing Caddy and its gzip compression. Chrome used the Mac's own Tailscale hostname, a fresh browser context per navigation and a 1440 × 900 viewport. These are individual observations with the normal Redis cache enabled. The first visit followed a web restart. Redis and PostgreSQL were left running.

| Page or filters | First byte | First contentful paint | Load event |
| --- | ---: | ---: | ---: |
| Homepage | 210 ms | 376 ms | 352 ms |
| Homepage again | 53 ms | 148 ms | 155 ms |
| Elo (937, 1567] | 86 ms | 192 ms | 182 ms |
| Arabia, Elo (1137, 1479] | 87 ms | 192 ms | 185 ms |
| Maps | 24 ms | 80 ms | 76 ms |
| Insights | 50 ms | 128 ms | 116 ms |
| Britons | 92 ms | 168 ms | 177 ms |
| Arabia detail | 54 ms | 120 ms | 108 ms |
| Team random map, all patches, 12 custom splits | 379 ms | 492 ms | 556 ms |

The last row used splits from 601 to 1701 in steps of 100. Browser load and first paint can occur in either order. These figures describe one client on the host. Remote network conditions, concurrent traffic and larger histories can change them.

Before the change, local HTTP requests took 3.28–4.35 seconds for the homepage, 31.22 seconds for the custom Elo range and 18.92 seconds with the Arabia filter. The mode query repeatedly scanned the published game view. The filtered matchup query joined the published seats twice. The new reader uses [ranked blocks](docs/ARCHITECTURE.md#statistics-and-counts) and a saved list of modes. The initial blocks occupied 35 MiB on disk and about 68 MiB uncompressed. A separate local test with the staged `server-caddy` route reduced the homepage HTML transfer from 1,022,535 bytes to 109,608 bytes with gzip. Caddy handles compression and the `Vary: Accept-Encoding` response header.

To repeat the browser measurements, run the following in `frontend/` against a populated public build. Set `PERF_URL` to its origin. The script defaults to loopback on port 5375. It checks for rendered rankings or Insights and prints timings for each navigation.

```sh
CHROME_CHANNEL=chrome node tests/e2e/performance.cjs
```

Set `PERF_FROM` and `PERF_TO` to inclusive UTC dates with games on the default ladder to add browser checks for overview, Britons, Arabia and Insights. For the seeded demo, use `PERF_FROM=2025-01-01` and `PERF_TO=2025-09-30`.

## Synthetic SQL benchmark

Measured locally on PostgreSQL 17 in Docker on December 12, 2026. The AoM Stats db database occupied 2,175 MB. Its godmatch table contained 847,102 distinct matches and 2,166,423 rows. The synthetic fixture scales those counts by exactly 20 to 16,942,040 matches and 43,328,460 seats. It occupies about 5.4 GiB with indexes and summaries. It models query load only. It does not simulate the full archive, replay metadata, network traffic, or production concurrency.

The generator mixes two- and four-player games, half-point average Elo, 50 civilization IDs, 12 maps, 10 patches and a 2% mirror flag. The ranked random map queries exclude mirrors. The tested custom splits were 937, 1211, 1567 and 1843. Round splits used 900, 1200, 1500 and 1800.

| Local elapsed time | One patch | All patches |
|---|---:|---:|
| Direct PostgreSQL civilization aggregation, one run | 4,366 ms | 24,320 ms |
| Precomputed counts with exact custom cutoffs, median of 7 | 17.9 ms | 262.6 ms |
| Same counts with round cutoffs, median of 7 | 18.0 ms | 265.0 ms |
| First local HTTP overview request including maps and civilizations | 420 ms | 1,109 ms |
| Redis-backed HTTP repeats, median of 7 | 3.4 ms | 4.4 ms |

The direct and precomputed queries returned equal civilization counts, picks and wins in every custom band. The round-cutoff run changes the boundaries on the same summary table. It does not measure a separate coarse storage layout. First HTTP requests include connection and process warmup and use a populated PostgreSQL buffer cache. No load or tail latency claims are implied.

### SQL fallback design

For integer boundaries, `low < elo <= high` is equivalent to `low < ceil(elo) <= high`. Store the original floating-point match Elo and summarize at that integer ceiling. This retains every requested integer split, including fractional team averages. The initial build took 141 seconds for 3,150,292 rows occupying 487 MB with the unique index. New matches enter pending_game atomically with their seats. A transaction consumes the queue, adds summary counts and changes the Redis key version. A failed refresh rolls back the queue deletion. Catalog changes invalidate cached data on the next schema initialization. The cache is optional, limited to 128 MB locally, with five-minute TTLs.

The SQL summaries cover ranked lists and overview, custom Elo bands and unfiltered patch comparisons. The civilization list can also use `matchup_stats` for opponent pairs when every Elo boundary aligns with a 100-point cell and no map filter is active. The SQL fallback uses match rows for date ranges, other matchup queries, map-filtered civilization statistics and tournaments. See [statistics and counts](docs/ARCHITECTURE.md#statistics-and-counts) for the query rules.

The Node pool has a 30-second query timeout. Use `uv run python -m aoestats.db.summary` after bulk corrections to existing games. It locks game against writes for the rebuild. Plan disk space for indexes, sort spill, WAL and backups. The local benchmark database is aoe_bench.

### Reproduce the SQL benchmark in a fresh database

Run in `backend/` with `DATABASE_URL` pointing at a new database ending in `_bench`. Alembic creates the application tables and indexes. The fixture switches game and seat to unlogged storage for this disposable dataset. Keep collectors off this database.

```sh
uv run python -m aoestats.db.schema
psql "$DATABASE_URL" -f scripts/benchmarks/bench.sql
psql "$DATABASE_URL" -c 'insert into patch(number,released,published) select i,current_date-(10-i),true from generate_series(1,10)i'
uv run python -m scripts.benchmarks.bench
(cd ../frontend && npm run build && HOST=127.0.0.1 PORT=5276 REDIS_URL=redis://127.0.0.1:56382 node build/public)
```

In another terminal run `cd backend && uv run python -m scripts.benchmarks.bench_http`. Use a fresh stats_state version for a cache miss. The SQL script seeds its random generator. Timings vary with host load.
