import statistics
import time

from aoestats.db.connection import engine
from aoestats.db.summary import refresh, setup

db = engine()
assert db.url.database.endswith("_bench")
with db.begin() as c:
    c.exec_driver_sql("set local work_mem='96MB'")
    setup(c)
    if not c.exec_driver_sql("select exists(select from stats_state)").scalar():
        start = time.perf_counter()
        refresh(c, True)
        print("build seconds", time.perf_counter() - start, flush=True)
with db.connect() as c:
    print(
        c.exec_driver_sql(
            "select count(*),pg_size_pretty(pg_total_relation_size('elo_stats')) from elo_stats"
        ).one()
    )
    for patch in ["and patch=7", ""]:
        expected = None
        for kind, n in [("raw", 1), ("exact", 7), ("hundreds", 7)]:
            cuts = (
                "array[900,1200,1500,1800]"
                if kind == "hundreds"
                else "array[937,1211,1567,1843]"
            )
            bucket = f"width_bucket(ceil(elo)::int-1,{cuts})"
            query = (
                f"""select {bucket},s.civ,count(distinct g.id),count(*),count(*) filter(where s.won)
              from game g join seat s on g.id=s.game where mode='random_map' {patch}
              and not mirror and size>1 and seconds between 300 and 10800 group by 1,2"""
                if kind == "raw"
                else f"""select {bucket},name,sum(games),sum(picks),sum(wins) from elo_stats
              where mode='random_map' {patch} and not mirror and kind='civs' group by 1,2"""
            )
            times = []
            for _ in range(n):
                start = time.perf_counter()
                result = sorted(c.exec_driver_sql(query).all())
                times.append(round(1000 * (time.perf_counter() - start), 1))
            if kind == "raw":
                expected = result
            if kind == "exact":
                assert expected == result
            print(patch or "all", kind, statistics.median(times), times, flush=True)
