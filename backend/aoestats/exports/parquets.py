"""Stream weekly Redux matches.parquet + players.parquet pairs and export new ranked snapshots."""

import argparse
import hashlib
import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from aoestats.db.connection import engine
from aoestats.db.schema import init
from aoestats.db.summary import refresh
from aoestats.matches.catalog import modes

MATCH = "matches.parquet"
PLAYER = "players.parquet"
match_fields = {
    "game_id",
    "map",
    "started_timestamp",
    "duration",
    "num_players",
    "avg_elo",
    "mirror",
}
player_fields = {"game_id", "team", "winner", "old_rating"}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_pair(folder):
    result = {}
    for name, required in [(MATCH, match_fields), (PLAYER, player_fields)]:
        pf = pq.ParquetFile(folder / name)
        cols = set(pf.schema_arrow.names)
        missing = required - cols
        if missing:
            raise ValueError(f"{folder / name}: missing {sorted(missing)}")
        if name == MATCH and not cols.intersection(
            {"leaderboard", "grouping__name", "raw_match_type"}
        ):
            raise ValueError("Missing ladder")
        if name == PLAYER and not cols.intersection({"civ", "civ_val", "civ_key"}):
            raise ValueError("Missing civilization")
        result[name] = {
            "rows": pf.metadata.num_rows,
            "schema": {f.name: str(f.type) for f in pf.schema_arrow},
            "sha256": digest(folder / name),
        }
    manifest = folder / "manifest.json"
    if manifest.exists() and json.loads(manifest.read_text()) != result:
        raise ValueError("Snapshot manifest mismatch")
    return result


def rows(path):
    for batch in pq.ParquetFile(path).iter_batches(batch_size=8192):
        for row in batch.to_pylist():
            yield {
                k: None if isinstance(v, float) and math.isnan(v) else v
                for k, v in row.items()
            }


def integer(value):
    if value is None:
        return None
    if int(value) != float(value):
        raise ValueError("Expected integral value")
    return int(value)


def extras(r, fields):
    if r.get("source_fields"):
        return r["source_fields"]
    values = {key: r[key] for key in fields if r.get(key) is not None}
    if isinstance(values.get("irl_duration"), timedelta):
        values["irl_duration_seconds"] = values.pop("irl_duration").total_seconds()
    return json.dumps(values) if values else None


def match_row(r):
    mode = (
        r.get("leaderboard")
        or r.get("grouping__name")
        or modes.get(integer(r.get("raw_match_type")))
    )
    if mode not in modes.values():
        return None
    duration = r["duration"]
    if not isinstance(duration, timedelta):
        raise TypeError("Expected Parquet duration with units")
    started = r["started_timestamp"]
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    if any(r[k] is None for k in match_fields):
        raise ValueError("Missing match data")
    return (
        "r:" + str(r["game_id"]),
        mode,
        integer(r.get("patch", r.get("patch__number"))),
        started,
        r.get("duration_seconds", duration.total_seconds()),
        r["avg_elo"],
        r["map"],
        r["mirror"],
        r["num_players"],
        r.get("replay_enhanced"),
        extras(
            r,
            [
                "irl_duration",
                "raw_match_type",
                "game_type",
                "game_speed",
                "starting_age",
                "team_0_elo",
                "team_1_elo",
            ],
        ),
    )


def player_row(r):
    name = r.get("civ")
    key = r.get("civ_key")
    if not key and r.get("civ_val") is not None:
        key = "redux:" + str(integer(r["civ_val"]))
    if not key:
        key = "parquet:" + str(name or "missing")
    summary = r.get("replay_summary_raw")
    if summary is not None and not isinstance(summary, str):
        summary = json.dumps(summary)
    if r["game_id"] is None or r["winner"] is None or r["team"] is None:
        raise ValueError("Missing player data")
    return (
        "r:" + str(r["game_id"]),
        key,
        name,
        r["team"],
        r["winner"],
        integer(r["old_rating"]),
        integer(r.get("profile_id", r.get("raw_profile_id"))),
        summary,
        extras(
            r,
            [
                "new_rating",
                "match_rating_diff",
                "feudal_age_uptime",
                "castle_age_uptime",
                "imperial_age_uptime",
            ],
        ),
    )


def require_recovery_target(c):
    if c.exec_driver_sql("select to_regclass('legacy.web_match')").scalar():
        raise ValueError(
            "PostgreSQL migration detected. Preserve original files with python -m scripts.migration.archive_dumps."
        )


def load_pair(c, folder):
    require_recovery_target(c)
    manifest = inspect_pair(folder)
    run = c.exec_driver_sql
    run(
        """create table if not exists imported_pair(fingerprint text primary key,manifest jsonb,imported timestamptz default now())"""
    )
    fingerprint = manifest[MATCH]["sha256"] + manifest[PLAYER]["sha256"]
    if not run(
        "insert into imported_pair(fingerprint,manifest) values(%s,%s) on conflict do nothing returning fingerprint",
        (fingerprint, json.dumps(manifest)),
    ).scalar():
        return {"already_imported": True}
    run(
        """create temporary table incoming(id text primary key,mode text,patch int,started timestamptz,seconds float8,elo float8,map text,mirror bool,size int,replay_enhanced bool,source_fields jsonb) on commit drop"""
    )
    run(
        """create temporary table members(game text,civ text,slug text,team int,won bool,rating int,profile_id bigint,replay_summary text,source_fields jsonb) on commit drop"""
    )
    for name, table, convert in [
        (MATCH, "incoming", match_row),
        (PLAYER, "members", player_row),
    ]:
        with (
            c.connection.driver_connection.cursor() as cur,
            cur.copy(f"copy {table} from stdin") as stream,
        ):
            for r in rows(folder / name):
                values = convert(r)
                if values:
                    stream.write_row(values)
    run("analyze incoming")
    run("analyze members")
    run("create index on members(game)")
    counted = run("select count(*) from incoming").scalar()
    ignored = run(
        "select count(*) from members m where not exists(select from incoming where id=m.game)"
    ).scalar()
    # Redux used <= end for players and < end for matches. Only take players belonging to this week's games.
    if run(
        """select exists(select i.id from incoming i left join members m on i.id=m.game group by i.id
      having count(m.game)<>i.size or count(distinct m.profile_id)<>count(m.profile_id) or i.size<2)"""
    ).scalar():
        raise ValueError("Missing or duplicate players")
    run(
        """insert into catalog select distinct m.civ,m.slug from members m join incoming i on m.game=i.id
      where m.civ like 'parquet:%%' and m.slug is not null and m.slug<>'' on conflict do nothing"""
    )
    run(
        """insert into patch(number,released,published) select patch,min(started at time zone 'UTC')::date,true from incoming where patch is not null group by patch on conflict do nothing"""
    )
    run(
        """create temporary table added on commit drop as with ids as (
      insert into game(id,mode,patch,started,seconds,elo,map,mirror,size,replay_enhanced,source_fields,patch_locked)
      select *,patch is not null from incoming on conflict do nothing returning id) select id from ids"""
    )
    added = run("select count(*) from added").scalar()
    run(
        """insert into seat(game,civ,team,won,rating,profile_id,replay_summary,source_fields)
      select game,civ,team,won,rating,profile_id,replay_summary,source_fields from members join added on id=game"""
    )
    if added < counted:
        run(
            """update seat s set replay_summary=m.replay_summary from members m join incoming i on i.id=m.game
        where s.game=m.game and s.profile_id=m.profile_id and s.replay_summary is null and m.replay_summary is not null"""
        )
        run(
            """update game g set replay_enhanced=true from incoming i where g.id=i.id and i.replay_enhanced and g.replay_enhanced is not true"""
        )
    run("insert into pending_game select id from added")
    run("analyze pending_game")
    if added and not run("select exists(select from stats_state)").scalar():
        run("analyze seat")
        run("analyze game")
    refresh(c)
    run("drop table pg_temp.incoming,pg_temp.members,pg_temp.added")
    return {
        "added": added,
        "overlap": counted - added,
        "excluded": manifest[MATCH]["rows"] - counted,
        "unpaired_players": ignored,
    }


matches_schema = pa.schema(
    [
        ("game_id", pa.string()),
        ("leaderboard", pa.string()),
        ("patch", pa.int32()),
        ("started_timestamp", pa.timestamp("us", tz="UTC")),
        ("duration", pa.duration("us")),
        ("duration_seconds", pa.float64()),
        ("avg_elo", pa.float64()),
        ("map", pa.string()),
        ("mirror", pa.bool_()),
        ("num_players", pa.int32()),
        ("replay_enhanced", pa.bool_()),
        ("source_fields", pa.string()),
    ]
)
players_schema = pa.schema(
    [
        ("game_id", pa.string()),
        ("civ_key", pa.string()),
        ("civ", pa.string()),
        ("team", pa.int32()),
        ("winner", pa.bool_()),
        ("old_rating", pa.int32()),
        ("profile_id", pa.int64()),
        ("replay_summary_raw", pa.string()),
        ("source_fields", pa.string()),
    ]
)


def dump(c, folder, start=None, end=None, *, public=False):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    where = "g.mode=any(%s) and g.id like 'r:%%'"
    if public:
        where += """ and g.event is null and (g.patch is null or exists(
            select from patch p where p.number=g.patch and p.published))"""
    args = [list(set(modes.values()))]
    for sign, value in [(">=", start), ("<", end)]:
        if value:
            where += f" and g.started{sign}%s"
            args.append(value)
    for name, schema, sql in [
        (
            MATCH,
            matches_schema,
            """select substr(g.id,3),g.mode,g.patch,g.started,g.seconds*interval '1 second',g.seconds,g.elo,g.map,g.mirror,g.size,g.replay_enhanced,g.source_fields::text from game g""",
        ),
        (
            PLAYER,
            players_schema,
            """select substr(g.id,3),s.civ,c.slug,s.team,s.won,s.rating,s.profile_id,s.replay_summary,s.source_fields::text from game g join seat s on s.game=g.id left join catalog c on s.civ=c.id""",
        ),
    ]:
        if public:
            # Keep recovery-only fields out of the public query and its schema.
            if name == MATCH:
                schema = pa.schema(
                    [
                        matches_schema.field(k)
                        for k in (
                            "game_id",
                            "leaderboard",
                            "patch",
                            "started_timestamp",
                            "duration",
                            "duration_seconds",
                            "avg_elo",
                            "map",
                            "mirror",
                            "num_players",
                            "replay_enhanced",
                        )
                    ]
                )
                sql = "select substr(g.id,3),g.mode,g.patch,g.started,g.seconds*interval '1 second',g.seconds,g.elo,g.map,g.mirror,g.size,g.replay_enhanced from game g"
            else:
                schema = pa.schema(
                    [
                        players_schema.field(k)
                        for k in (
                            "game_id",
                            "civ_key",
                            "civ",
                            "team",
                            "winner",
                            "old_rating",
                        )
                    ]
                )
                sql = "select substr(g.id,3),s.civ,c.slug,s.team,s.won,s.rating from game g join seat s on s.game=g.id left join catalog c on s.civ=c.id"
        with (
            pq.ParquetWriter(folder / name, schema, compression="zstd") as writer,
            c.connection.driver_connection.cursor(name="dump_rows") as cur,
        ):
            cur.execute(sql + " where " + where, args)
            while batch := cur.fetchmany(8192):
                writer.write_table(
                    pa.Table.from_arrays(
                        [
                            pa.array(col, type=f.type)
                            for col, f in zip(zip(*batch), schema, strict=True)
                        ],
                        schema=schema,
                    )
                )
    manifest = inspect_pair(folder)
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["inspect", "import", "dump"])
    cli.add_argument("folder", type=Path)
    cli.add_argument("--start", type=datetime.fromisoformat)
    cli.add_argument("--end", type=datetime.fromisoformat)
    a = cli.parse_args()
    if a.action == "dump":
        with engine().begin() as c:
            c.exec_driver_sql(
                "set transaction isolation level repeatable read read only"
            )
            c.exec_driver_sql("set local timezone='UTC'")
            print(dump(c, a.folder, a.start, a.end))
    else:
        pairs = sorted(
            {p.parent for p in a.folder.rglob("*.parquet") if p.name in (MATCH, PLAYER)}
        )
        if not pairs:
            cli.error("No matches.parquet or players.parquet found")
        if a.action == "import":
            db = engine()
            with db.begin() as c:
                require_recovery_target(c)
                init(c)
        for folder in pairs:
            if a.action == "inspect":
                print(folder, inspect_pair(folder))
            else:
                with db.begin() as c:
                    print(folder, load_pair(c, folder), flush=True)
