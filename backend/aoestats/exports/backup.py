"""Local Compose snapshot with a separate ranked Parquet export."""

import argparse
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from aoestats.db.connection import engine
from aoestats.exports.parquets import MATCH, PLAYER, digest, dump, inspect_pair

PROJECT = Path(__file__).resolve().parents[3]


def closed_week(now):
    sunday = (now - timedelta(days=(now.weekday() + 1) % 7)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return sunday - timedelta(days=7), sunday


def publish_week(c, parent, start, end):
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / start.date().isoformat()
    if target.exists():
        return inspect_pair(target)
    with TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp) / "ranked"
        manifest = dump(c, stage, start, end, public=True)
        for filename in [MATCH, PLAYER, "manifest.json"]:
            (stage / filename).chmod(0o644)
        stage.chmod(0o755)
        stage.rename(target)
        return manifest


def weekly_export(db, parent, now=None):
    start, end = closed_week(now or datetime.now(UTC))
    with db.begin() as c:
        c.exec_driver_sql("set transaction isolation level repeatable read read only")
        if not c.exec_driver_sql("select pg_try_advisory_xact_lock(491724)").scalar():
            return "already running"
        manifest = publish_week(c, parent, start, end)
        return {name: metadata["rows"] for name, metadata in manifest.items()}


def snapshot(parent, weekly, public=None):
    db = engine()
    if (db.url.host, db.url.port, db.url.database) != ("127.0.0.1", 55438, "aoe"):
        raise ValueError("backup.py targets the local Compose aoe database")
    now = datetime.now(UTC)
    start, end = closed_week(now) if weekly else (None, None)
    name = (
        "week-" + start.date().isoformat()
        if weekly
        else now.strftime("snapshot-%Y%m%dT%H%M%SZ")
    )
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = parent / name
    if weekly:
        weekly_export(db, public or parent / "public", now)
        if target.exists():
            return
    stage = parent / (name + ".partial-" + str(os.getpid()))
    stage.mkdir(mode=0o700)
    with db.begin() as c:
        c.exec_driver_sql("set transaction isolation level repeatable read read only")
        snap = c.exec_driver_sql("select pg_export_snapshot()").scalar_one()
        if not weekly:
            path = stage / "database.dump"
            cmd = ["docker", "compose", "exec", "-T", "postgres"]
            with path.open("xb") as stream:
                subprocess.run(
                    cmd
                    + ["pg_dump", "-U", "postgres", "-Fc", "--snapshot", snap, "aoe"],
                    stdout=stream,
                    check=True,
                    cwd=PROJECT,
                )
            with path.open("rb") as stream:
                subprocess.run(
                    cmd + ["pg_restore", "-l"],
                    stdin=stream,
                    stdout=subprocess.DEVNULL,
                    check=True,
                    cwd=PROJECT,
                )
            (stage / "database.sha256").write_text(digest(path) + "  database.dump\n")
        manifest = dump(c, stage / "ranked", start, end)
    stage.rename(target)
    print(target, {k: v["rows"] for k, v in manifest.items()}, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--weekly", action="store_true")
    parser.add_argument("--directory", type=Path)
    args = parser.parse_args()
    if args.directory:
        snapshot(args.directory, args.weekly)
    else:
        snapshot(
            PROJECT.with_name(PROJECT.name + "-backups"),
            args.weekly,
            PROJECT / "backups/public",
        )


if __name__ == "__main__":
    main()
