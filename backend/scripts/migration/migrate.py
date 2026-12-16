"""Import an offline Redux snapshot. Archive and projections commit together."""

import os

import psycopg
from psycopg import sql

from aoestats.db.connection import engine
from aoestats.db.schema import init
from aoestats.db.summary import refresh


def archive(src, dst):
    src.execute("set transaction isolation level repeatable read read only")
    src.execute("set local datestyle='ISO, YMD'")
    src.execute("set local intervalstyle='postgres'")
    if (
        src.info.dbname == dst.info.dbname
        and src.info.host == dst.info.host
        and src.info.port == dst.info.port
    ):
        raise ValueError("Source and destination must differ")
    dst.execute("create schema legacy")
    dst.execute("revoke all on schema legacy from public")
    names = src.execute(
        "select tablename from pg_tables where schemaname='public' order by tablename"
    ).fetchall()
    if not {"web_match", "web_matchplayer", "web_tournament"} <= {n for (n,) in names}:
        raise ValueError("Expected Redux public tables")
    for (name,) in names:
        columns = src.execute(
            """select a.attname,format_type(a.atttypid,a.atttypmod)
            from pg_attribute a join pg_class t on t.oid=a.attrelid
            join pg_namespace n on n.oid=t.relnamespace
            where n.nspname='public' and t.relname=%s and a.attnum>0 and not a.attisdropped order by a.attnum""",
            (name,),
        ).fetchall()
        target = sql.Identifier("legacy", name)
        defs = sql.SQL(",").join(
            sql.SQL("{} {}").format(sql.Identifier(k), sql.SQL(t)) for k, t in columns
        )
        dst.execute(sql.SQL("create table {} ({})").format(target, defs))
        with src.cursor() as a, dst.cursor() as b:
            with (
                a.copy(
                    sql.SQL("copy {} to stdout").format(sql.Identifier("public", name))
                ) as reader,
                b.copy(sql.SQL("copy {} from stdin").format(target)) as writer,
            ):
                buf = bytearray()
                for block in reader:
                    buf.extend(block)
                    if len(buf) >= 1048576:
                        writer.write(buf)
                        buf.clear()
                if buf:
                    writer.write(buf)
            if a.rowcount != b.rowcount:
                raise ValueError(name)
            print(name, b.rowcount, flush=True)


def project(c):
    def run(query):
        return c.exec_driver_sql(query)

    if run("select exists(select from game) or exists(select from event)").scalar():
        raise ValueError("Import into a fresh database")
    run("""insert into patch(number,released,published,url,description)
        select number,release_date,published,coalesce(to_jsonb(p)->>'url',''),
          coalesce(to_jsonb(p)->>'description','') from legacy.web_patch p""")
    run(
        "insert into news(id,released,changes) select id,change_time::date,changes_raw from legacy.web_changelogitem"
    )
    run(
        "select setval(pg_get_serial_sequence('news','id'),max(id)) from news having max(id)>0"
    )
    run(
        "insert into event select slug,name,start_date,location,prize_pool,published,published_main_event from legacy.web_tournament"
    )
    run(
        """insert into draft select t.slug,s.stage,s.civ_picks_raw,s.map_picks_raw
    from legacy.web_tournamentstats s join legacy.web_tournament t on t.id=s.tournament_id"""
    )
    # Inspect once per restore. Avoid serializing every player to JSON just
    # to probe for fields absent from older Django dumps.
    columns = set(
        run(
            """select table_name,column_name from information_schema.columns
                         where table_schema='legacy' and table_name in ('web_match','web_matchplayer')"""
        ).all()
    )
    enhanced = (
        "m.replay_enhanced" if ("web_match", "replay_enhanced") in columns else "null"
    )
    profile = (
        "s.raw_profile_id"
        if ("web_matchplayer", "raw_profile_id") in columns
        else "null"
    )
    replay = (
        "s.replay_summary_raw::text"
        if ("web_matchplayer", "replay_summary_raw") in columns
        else "null"
    )
    run(
        f"""insert into game(id,mode,patch,patch_locked,started,seconds,elo,map,mirror,size,event,stage,series,replay_enhanced)
    select 'r:'||m.game_id,coalesce(g.name,'unclassified'),p.number,p.number is not null,m.started_timestamp,
    extract(epoch from m.duration),m.avg_elo,m.map,m.mirror,m.num_players,null,null,null,{enhanced}
    from legacy.web_match m left join legacy.web_patch p on m.patch_id=p.id
    left join legacy.web_grouping g on g.id=m.grouping_id"""
    )
    run(
        """insert into game(id,mode,patch,started,seconds,elo,map,mirror,size,event,stage,series,replay_enhanced)
    select 't:'||m.game_id,'tournament',t.patch_number,s.started_timestamp,null,null,m.map,false,m.num_players,t.slug,s.stage,s.name,null
    from legacy.web_tournamentmatch m left join legacy.web_series s on s.id=m.series_id
    left join legacy.web_tournament t on t.id=s.tournament_id"""
    )
    run("create unique index on legacy.web_match(id)")
    c.exec_driver_sql(
        f"""insert into seat(game,civ,team,won,rating,profile_id,replay_summary)
    select 'r:'||m.game_id,'redux:'||s.civ_val,s.team,s.winner,s.old_rating,{profile},{replay}
    from legacy.web_matchplayer s join legacy.web_match m on s.match_id=m.id""",
    )
    run("""insert into seat(game,civ,team,won,participant)
    select 't:'||m.game_id,'redux:'||s.civ_val,s.team,s.winner,coalesce(p.name,s.name)
    from legacy.web_tournamentmatchplayer s join legacy.web_tournamentmatch m on s.match_id=m.id
    left join legacy.web_tournamentparticipant p on s.tournament_participant_id=p.id""")
    for table, target in [("match", "game"), ("matchplayer", "seat")]:
        if not run(
            f"""select (select count(*) from legacy.web_{table})+
        (select count(*) from legacy.web_tournament{table})=(select count(*) from {target})"""
        ).scalar():
            raise ValueError("Failed reconciliation: " + table)
    run("analyze game")
    run("analyze seat")
    refresh(c, True)


if __name__ == "__main__":
    with psycopg.connect(os.environ["REDUX_URL"]) as src, engine().begin() as c:
        init(c)
        archive(src, c.connection.driver_connection)
        project(c)
