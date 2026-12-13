"""Ranked ongoing games only. Never diff an incomplete Relic snapshot."""

import logging
import os
import sys
import time

import httpx
import sqlalchemy as sa

from aoestats.db.connection import engine
from aoestats.integrations.relic.lobbies import snapshot
from aoestats.integrations.relic.provider import require_provider

LOG = logging.getLogger("aoestats.lobbies")


def checksums(c):
    row = c.exec_driver_sql("""
        select app_binary_checksum,data_checksum from patch
        where coalesce(started_at,released::timestamp at time zone 'UTC')<=now()
        order by coalesce(started_at,released::timestamp at time zone 'UTC') desc,number desc limit 1
    """).first()
    return tuple(row) if row else (None, None)


def persist(c, live):
    # Unchanged lobbies need no writes. The previous complete scan supplies last_seen.
    ids = sorted(live)
    active = set(
        c.exec_driver_sql("select id from live_match where state='live'").scalars()
    )
    new = sorted(live.keys() - active)
    if new:
        c.execute(
            sa.text("""
            insert into live_match (id,match_type,profiles)
            values (:id,:kind,:profiles)
            on conflict (id) do update set state='live',lease=null,due=null,
              attempts=0,missing_at=null,last_seen=null,problem=null,
              profiles=excluded.profiles,match_type=excluded.match_type
            where live_match.state in ('pending','failed')
        """),
            [{"id": i, "kind": live[i][0], "profiles": live[i][1]} for i in new],
        )
    missing = c.execute(
        sa.text("""
        update live_match set state='pending',missing_at=now(),due=now(),
          last_seen=(select scanned_at from live_scan)
        where state='live' and not (id=any(cast(:ids as bigint[])))
    """),
        {"ids": ids},
    ).rowcount
    c.execute(
        sa.text("""
        insert into live_scan(scanned_at,ranked_count) values(now(),:size)
        on conflict(singleton) do update set scanned_at=now(),ranked_count=excluded.ranked_count
    """),
        {"size": len(ids)},
    )
    return missing


def run():
    from aoestats.workers.jobs import dispatch

    db = engine()
    require_provider()
    interval = max(1, float(os.getenv("LOBBY_POLL_SECONDS", "5")))
    with (
        db.connect() as c,
        httpx.Client(timeout=10, headers={"User-Agent": "aoestats.io bot"}) as client,
    ):
        if not c.exec_driver_sql("select pg_try_advisory_lock(491723)").scalar():
            raise SystemExit("Another lobby poller is active")
        c.commit()
        failures = 0
        while True:
            try:
                with c.begin():
                    patch_checksums = checksums(c)
                live = snapshot(
                    client,
                    int(os.getenv("LOBBY_PAGE_SIZE", "200")),
                    int(os.getenv("LOBBY_MAX_PAGES", "100")),
                    patch_checksums,
                )
            except (
                httpx.HTTPError,
                OSError,
                KeyError,
                ValueError,
                TypeError,
                IndexError,
                RuntimeError,
            ) as exc:
                failures += 1
                LOG.warning(
                    "Snapshot skipped (%s), keeping previous state", type(exc).__name__
                )
                time.sleep(min(60, interval * 2 ** min(5, failures - 1)))
                continue
            failures = 0
            # Use the lock-owning connection. A lost connection must terminate this process.
            with c.begin():
                missing = persist(c, live)
            if missing:
                LOG.info("%d ranked lobbies, %d missing IDs", len(live), missing)
                dispatch(db)
            time.sleep(interval)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if "--health" in sys.argv:
        with engine().connect() as c:
            ok = c.exec_driver_sql(
                "select scanned_at > now()-interval '90 seconds' from live_scan"
            ).scalar()
        sys.exit(0 if ok else 1)
    run()
