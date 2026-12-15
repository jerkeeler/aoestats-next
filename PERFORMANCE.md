# Ranked page performance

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

The fast path covers ranked lists and overview, custom Elo bands and unfiltered patch comparisons. The civilization list can also use `matchup_stats` for opponent pairs when every Elo boundary aligns with a 100-point cell and no map filter is active. Other matchup queries, map-filtered civilization statistics and tournaments use match rows. See [statistics and counts](docs/ARCHITECTURE.md#statistics-and-counts) for the query rules.

The Node pool has a 30-second query timeout. Use `uv run python -m aoestats.db.summary` after bulk corrections to existing games. It locks game against writes for the rebuild. Plan disk space for indexes, sort spill, WAL and backups. The local benchmark database is aoe_bench.

### Reproduce the SQL benchmark in a fresh database

Run in backend with DATABASE_URL pointing at an empty database ending in _bench. The input tables are unlogged and only contain columns needed by this benchmark. Do not point a collector here.

```sh
psql "$DATABASE_URL" -f scripts/benchmarks/bench.sql
uv run python -m scripts.benchmarks.bench
uv run python -m aoestats.db.schema
psql "$DATABASE_URL" -c 'insert into patch select i,current_date-(10-i),true from generate_series(1,10)i'
(cd ../frontend && npm run build && HOST=127.0.0.1 PORT=5276 REDIS_URL=redis://127.0.0.1:56382 node build/public)
```

In another terminal run `cd backend && uv run python -m scripts.benchmarks.bench_http`. Use a fresh stats_state version for a cache miss. The SQL script seeds its random generator. Timings vary with host load.
