"""Reconcile a newer AoE Stats collector database after restoring Redux."""

import argparse
import os

import psycopg
from psycopg import sql

from aoestats.db.connection import engine
from aoestats.db.summary import refresh
from aoestats.patches import reconcile

# List columns explicitly so pre-upgrade collectors can be used. Recompute
# collector patch assignments from archived payloads and the target calendar.
COLUMNS = {
    "game": "id,mode,started,seconds,elo,map,mirror,size,replay_enhanced,source_fields",
    "seat": "game,civ,team,won,rating,profile_id,replay_summary,source_fields",
    "inbox": "id,payload,problem",
    "catalog": "id,slug",
}


def stage(source, dest):
    source.execute("set transaction isolation level repeatable read read only")
    if source.execute("select to_regclass('legacy.web_match')").fetchone()[0]:
        raise ValueError("Expected a collector database, not a Redux import")
    counts = {}
    has_mod = source.execute(
        """select exists(select from information_schema.columns
        where table_schema='public' and table_name='game' and column_name='gamemod_id')"""
    ).fetchone()[0]
    for name, columns in COLUMNS.items():
        if name == "game":
            columns += ",gamemod_id" if has_mod else ",null::integer as gamemod_id"
        where = {"game": " where id like 'r:%'", "seat": " where game like 'r:%'"}.get(
            name, ""
        )
        select = sql.SQL("select {} from public.{}").format(
            sql.SQL(columns), sql.Identifier(name)
        )
        table = sql.Identifier("carry_" + name)
        dest.execute(
            sql.SQL(
                "create temporary table {} on commit drop as {} with no data"
            ).format(table, select)
        )
        with source.cursor() as a, dest.cursor() as b:
            with (
                a.copy(
                    sql.SQL("copy ({}{}) to stdout (format binary)").format(
                        select, sql.SQL(where)
                    )
                ) as reader,
                b.copy(
                    sql.SQL("copy {} from stdin (format binary)").format(table)
                ) as writer,
            ):
                for block in reader:
                    writer.write(block)
            if a.rowcount != b.rowcount:
                raise ValueError("Copy count mismatch for " + name)
            counts[name] = b.rowcount
        dest.execute(sql.SQL("analyze {}").format(table))
    return counts


def merge(c):
    run = c.exec_driver_sql
    if not run("select to_regclass('legacy.web_match')").scalar():
        raise ValueError("Run the PostgreSQL Redux migration before carryover")
    run("select pg_advisory_xact_lock(491725)")
    run("lock table game, seat, inbox in share row exclusive mode")
    # Redux wins an overlap. Its original classification and replay information
    # remain intact. Keep the raw response even when a projection already exists.
    run("delete from carry_game using game where carry_game.id=game.id")
    run("create unique index on carry_game(id)")
    # Count all mismatches. EXISTS optimizes for an early exit and can scan
    # every staged seat once per game when the entire snapshot is valid.
    if run(
        """select count(*) from carry_game g left join
             (select game, count(*) n from carry_seat group by game) s on g.id=s.game
             where g.size is null or g.size<2 or s.n is distinct from g.size"""
    ).scalar():
        raise ValueError("Missing or mismatched player rows")
    run("insert into catalog select * from carry_catalog on conflict do nothing")
    raw = run("""insert into inbox select * from carry_inbox on conflict(id) do update
          set payload=excluded.payload,problem=null
          where inbox.problem is not null and excluded.problem is null""").rowcount
    games = run(
        f"insert into game ({COLUMNS['game']},gamemod_id) select * from carry_game"
    ).rowcount
    seats = run(f"""insert into seat ({COLUMNS["seat"]}) select s.* from carry_seat s
        join carry_game g on s.game=g.id""").rowcount
    run("insert into pending_game select id from carry_game on conflict do nothing")
    if seats != run("select coalesce(sum(size),0) from carry_game").scalar():
        raise ValueError("Target player count mismatch")
    patches = reconcile(c, backfill=True)
    refresh(c)
    return {
        "added_games": games,
        "added_seats": seats,
        "inserted_or_repaired_raw": raw,
        "patches": patches,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dry-run", action="store_true")
    args = cli.parse_args()
    with (
        psycopg.connect(os.environ["COLLECTED_URL"]) as source,
        engine().begin() as target,
    ):
        if not target.exec_driver_sql(
            "select to_regclass('legacy.web_match')"
        ).scalar():
            raise ValueError("Expected a restored Redux target")
        counts = stage(source, target.connection.driver_connection)
        result = merge(target)
        print(
            {
                "staged": counts,
                "overlap": counts["game"] - result["added_games"],
                **result,
                "dry_run": args.dry_run,
            }
        )
        if args.dry_run:
            target.rollback()


if __name__ == "__main__":
    main()
