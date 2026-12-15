"""Exact integer-boundary Elo statistics, rebuilt on import and extended on collection."""

from pathlib import Path

from aoestats.db import ranked
from aoestats.db.connection import engine

aggregate = (Path(__file__).with_name("aggregate.sql")).read_text()


def setup(c):
    c.exec_driver_sql("""create table if not exists elo_stats(
    mode text, patch int, mirror boolean, elo int, kind text, name text,
    games bigint, picks bigint, wins bigint,
    unique nulls not distinct(mode,patch,kind,mirror,elo,name))""")
    c.exec_driver_sql(
        "create table if not exists stats_state(singleton boolean primary key default true check(singleton),version uuid default gen_random_uuid())"
    )
    # A NULL count marks an old installation awaiting the first full rollup.
    c.exec_driver_sql(
        "alter table elo_stats add column if not exists duration_sum float8"
    )
    c.exec_driver_sql("""alter table stats_state
        add column if not exists game_count bigint,
        add column if not exists updated_at timestamptz""")
    c.exec_driver_sql("create table if not exists pending_game(id text primary key)")


def refresh(c, full=False, *, affected=None):
    """Return whether this transaction updated the rollup."""
    c.exec_driver_sql("select pg_advisory_xact_lock(491721)")
    # A standalone pre-upgrade collector can enter refresh without calling init.
    if not c.exec_driver_sql(
        "select exists(select from pg_attribute where attrelid='stats_state'::regclass and attname='game_count' and not attisdropped)"
    ).scalar():
        setup(c)
    if c.exec_driver_sql("select game_count from stats_state").scalar() is None:
        full = True
    if not c.exec_driver_sql("select to_regclass('matchup_stats')").scalar():
        # Publish the table and its historical backfill atomically.
        c.exec_driver_sql("""create table if not exists matchup_stats(
    mode text, patch int, mirror boolean, elo int, civ text, opponent text,
    pairs bigint, wins bigint,
    unique nulls not distinct(mode,patch,mirror,elo,civ,opponent))""")
        full = True
    # A patch rollover changes only the previous and new release in the
    # usual case. Rebuild those groups, retaining all unrelated history.
    scope = ""
    params = ()
    if affected and not full:
        c.exec_driver_sql("lock table game in share mode")
        # Apply pending IDs once before replacing affected groups.
        refresh(c)
        scope = " where (patch=any(%s::int[]) or (patch is null and %s))"
        params = ([p for p in affected if p is not None], None in affected)
        full = True
    blocks = c.exec_driver_sql("select to_regclass('ranked_block')").scalar()
    if full:
        c.exec_driver_sql("lock table game in share mode")
        c.exec_driver_sql("delete from matchup_stats" + scope, params)
        c.exec_driver_sql("delete from elo_stats" + scope, params)
        c.exec_driver_sql("delete from pending_game")
    elif not c.exec_driver_sql("select exists(select from pending_game)").scalar():
        return False
    pending = "" if full else "batch as (delete from pending_game returning id),"
    source = "game" if full else "game join batch using(id)"
    if scope:
        source = f"(select * from game{scope}) scoped"
    # Count every stored game, including those outside the ranked statistics
    # window. Incremental refreshes count just the IDs consumed by this batch.
    count_source = "game" if full else "batch"
    count_update = (
        "excluded.game_count" if full else "stats_state.game_count+excluded.game_count"
    )
    # Return the exact IDs consumed by the rollup. A concurrent insert into
    # pending_game must only appear in the next revision.
    incremental = blocks and not full
    result = c.exec_driver_sql(
        f"""with {pending} eligible as not materialized (
       select id,mode,patch,mirror,elo,map,size,seconds from {source}
       where mode not in ('tournament','unclassified','custom') and size>1 and seconds between 300 and 10800)
       , pairs as (
         insert into matchup_stats
         select g.mode,g.patch,g.mirror,(ceil(g.elo/100.0)*100)::int,s.civ,o.civ,
                count(*),count(*) filter(where s.won)
         from eligible g join seat s on s.game=g.id
         join seat o on o.game=g.id and o.team<>s.team
         group by 1,2,3,4,5,6
         on conflict(mode,patch,mirror,elo,civ,opponent) do update
           set pairs=matchup_stats.pairs+excluded.pairs,wins=matchup_stats.wins+excluded.wins
       ), rollup as (
       insert into elo_stats {aggregate}
       on conflict(mode,patch,kind,mirror,elo,name) do update set games=elo_stats.games+excluded.games,
       wins=elo_stats.wins+excluded.wins,picks=elo_stats.picks+excluded.picks,
       duration_sum=elo_stats.duration_sum+excluded.duration_sum)
       , published as (insert into stats_state(game_count,updated_at)
       select count(*),clock_timestamp() from {count_source}
       on conflict(singleton) do update set version=excluded.version,
       updated_at=excluded.updated_at, game_count={count_update})
       {"select id from batch" if incremental else "select 1"}""",
        params,
    )
    if incremental:
        while rows := result.fetchmany(8192):
            ranked.write_blocks(c, "g.id=any(%s)", ([r.id for r in rows],), append=True)
    elif blocks:
        c.exec_driver_sql("delete from ranked_block" + scope, params)
        ranked.write_blocks(c, scope.removeprefix(" where ") or "true", params)
        if not scope:
            ranked.refresh_modes(c)
    if full and not scope:
        c.exec_driver_sql("analyze matchup_stats")
        c.exec_driver_sql("analyze elo_stats")
    return True


if __name__ == "__main__":
    with engine().begin() as c:
        setup(c)
        refresh(c, True)
