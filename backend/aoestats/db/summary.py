"""Exact integer-boundary Elo statistics, rebuilt on import and extended on collection."""

from pathlib import Path

from aoestats.db import mastery, ranked
from aoestats.db.connection import engine

aggregate = (Path(__file__).with_name("aggregate.sql")).read_text()


def refresh(c, full=False, *, affected=None):
    """Return whether this transaction updated the rollup."""
    c.exec_driver_sql("select pg_advisory_xact_lock(491721)")
    if c.exec_driver_sql("select game_count from stats_state").scalar() is None:
        full = True
    if full or affected:
        c.exec_driver_sql("select pg_advisory_xact_lock(491726)")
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
    if full:
        c.exec_driver_sql("lock table game in share mode")
        c.exec_driver_sql("delete from matchup_stats" + scope, params)
        c.exec_driver_sql("delete from elo_stats" + scope, params)
        c.exec_driver_sql("delete from game_hour" + scope, params)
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
    result = c.exec_driver_sql(
        f"""with {pending} matches as not materialized (
       select id,mode,patch,mirror,elo,map,size,seconds,started,event from {source}
       where mode not in ('tournament','unclassified','custom'))
       , hours as (
         insert into game_hour(day,hour,patch,games,ranked)
         select (started at time zone 'UTC')::date,extract(hour from started at time zone 'UTC'),
                patch,count(*),count(*) filter(where size>1 and seconds between 300 and 10800)
         from matches where started is not null and event is null group by 1,2,3
         on conflict(day,hour,patch) do update set games=game_hour.games+excluded.games,
            ranked=game_hour.ranked+excluded.ranked
       ), eligible as not materialized (
       select * from matches where size>1 and seconds between 300 and 10800)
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
       {"select id from batch" if not full else "select 1"}""",
        params,
    )
    if not full:
        while rows := result.fetchmany(8192):
            ranked.write_blocks(c, "g.id=any(%s)", ([r.id for r in rows],), append=True)
    else:
        c.exec_driver_sql("delete from ranked_block" + scope, params)
        ranked.write_blocks(c, scope.removeprefix(" where ") or "true", params)
        mastery.rebuild(c)
        if not scope:
            ranked.refresh_modes(c)
    if full and not scope:
        c.exec_driver_sql("analyze matchup_stats")
        c.exec_driver_sql("analyze elo_stats")
    return True


if __name__ == "__main__":
    with engine().begin() as c:
        refresh(c, True)
