# Elo query benchmark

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

## Design

For integer boundaries, `low < elo <= high` is equivalent to `low < ceil(elo) <= high`. Store the original floating-point match Elo and summarize at that integer ceiling. This retains every requested integer split, including fractional team averages. The initial build took 141 seconds for 3,150,292 rows occupying 487 MB with the unique index. New matches enter pending_game atomically with their seats. A transaction consumes the queue, adds summary counts and changes the Redis key version. A failed refresh rolls back the queue deletion. Catalog changes invalidate cached data on the next schema initialization. The cache is optional, limited to 128 MB locally, with five-minute TTLs.

The fast path covers ranked lists and overview, custom Elo bands and unfiltered patch comparisons. The civilization list can also use `matchup_stats` for opponent pairs when every Elo boundary aligns with a 100-point cell and no map filter is active. Other matchup queries, map-filtered civilization statistics and tournaments use match rows. See [statistics and counts](docs/ARCHITECTURE.md#statistics-and-counts) for the query rules.

The first request for a complex detail page needs separate profiling on real history. The Node pool has a 30-second query timeout. Use `uv run python -m aoestats.db.summary` after bulk corrections to existing games. It locks game against writes for the rebuild. Plan disk space for indexes, sort spill, WAL and backups. The local benchmark database is aoe_bench.

## Reproduce in a fresh database

Run in backend with DATABASE_URL pointing at an empty database ending in _bench. The input tables are unlogged and only contain columns needed by this benchmark. Do not point a collector here.

```sh
psql "$DATABASE_URL" -f scripts/benchmarks/bench.sql
uv run python -m scripts.benchmarks.bench
uv run python -m aoestats.db.schema
psql "$DATABASE_URL" -c 'insert into patch select i,current_date-(10-i),true from generate_series(1,10)i'
(cd ../frontend && npm run build && HOST=127.0.0.1 PORT=5276 REDIS_URL=redis://127.0.0.1:56382 node build/public)
```

In another terminal run `cd backend && uv run python -m scripts.benchmarks.bench_http`. Use a fresh stats_state version for a cache miss. The SQL script seeds its random generator. Timings vary with host load.
