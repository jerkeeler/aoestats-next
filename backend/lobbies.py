"""Ranked ongoing games only. Never diff an incomplete Relic snapshot."""

import logging
import os
import sys
import time

import httpx
import sqlalchemy as sa

from db import engine
from match_source import require_provider
from relic import modes

LOG = logging.getLogger("aoestats.lobbies")


def checksums(c):
    row = c.exec_driver_sql("""
        select app_binary_checksum,data_checksum from patch
        where coalesce(started_at,released::timestamp at time zone 'UTC')<=now()
        order by coalesce(started_at,released::timestamp at time zone 'UTC') desc,number desc limit 1
    """).first()
    return tuple(row) if row else (None, None)


def snapshot(client, page_size=200, max_pages=100, patch_checksums=(None, None)):
    if not 1 <= page_size <= 200:
        raise ValueError("Expected a page size from 1 to 200")
    binary, data_sum = [
        env if env != -1 or stored is None else stored
        for env, stored in zip(
            (
                int(os.getenv("APP_BINARY_CHECKSUM", "-1")),
                int(os.getenv("DATA_CHECKSUM", "-1")),
            ),
            patch_checksums,
            strict=True,
        )
    ]
    live = {}
    seen = set()
    for page in range(max_pages):
        data = require_provider().lobby_page(
            client, page * page_size, page_size, binary, data_sum
        )
        if (
            not isinstance(data, list)
            or len(data) < 3
            or not isinstance(data[1], list)
            or not isinstance(data[2], list)
        ):
            raise ValueError("Malformed lobby page")
        status = data[0]
        if isinstance(status, list) and status:
            status = status[0]
        if status != 0:
            raise ValueError("Lobby request rejected")
        rows = data[1]
        if len(rows) > page_size:
            raise ValueError("Unexpected lobby count")
        before = len(seen)
        for row in rows:
            if (
                not isinstance(row, list)
                or len(row) < 15
                or type(row[0]) is not int
                or row[0] <= 0
                or type(row[13]) is not int
            ):
                raise ValueError("Malformed lobby row")
            mid, kind = row[0], row[13]
            seen.add(mid)
            if kind not in modes or row[5] != "AUTOMATCH":
                continue
            profiles = [p[1] for p in row[14] if type(p[1]) is int and p[1] > 0]
            live[mid] = (kind, profiles)
        if rows and len(seen) == before:
            raise ValueError("Non-advancing page")
        if len(rows) < page_size:
            return live
    raise ValueError("Lobby page limit reached")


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
    from jobs import dispatch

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
