"""Poll changed ladder profiles. Transactions advance the cursor with the matches."""

import argparse
import os
import time
from collections import Counter
from datetime import UTC, datetime

import httpx
import sqlalchemy as sa

from aoestats.db.connection import engine
from aoestats.db.models import raw
from aoestats.db.ranked import refresh_modes
from aoestats.db.schema import init
from aoestats.db.summary import refresh
from aoestats.integrations.relic import client as relic
from aoestats.matches.catalog import is_ranked
from aoestats.matches.ingest import ingest
from aoestats.workers.match_count import publish_match_count

LADDERS = [int(n) for n in os.getenv("LADDERS", "3,4,13,14,1,2,15,16").split(",")]


def setup(c):
    if not c.exec_driver_sql("""select to_regclass('public.stats_state') is not null
        and to_regclass('public.poll_cursor') is not null
        and to_regclass('public.poll_page') is not null
        and exists(select from pg_attribute where attrelid=to_regclass('public.game')
            and attname='gamemod_id' and not attisdropped)""").scalar():
        init(c)
    refresh(c)


def cycle(db, client, pages):
    # Reconcile even if the sweep finds nothing or the provider is down.
    publish_match_count(db)
    counts = Counter()
    for ladder in LADDERS:
        with db.connect() as c:
            start = (
                c.scalar(
                    sa.text("select start_at from poll_page where ladder=:l"),
                    {"l": ladder},
                )
                or 1
            )
        # Recheck the top page on every run while also advancing through the ladder.
        resume_at = start
        starts = [1] if start == 1 else [1, start]
        starts.extend(start + 200 * i for i in range(1, pages))
        for start in starts:
            data = relic.fetch(
                client,
                relic.LEADERBOARD,
                leaderboard_id=ladder,
                start=start,
                count=200,
            )
            dates = {
                s["statgroup_id"]: s["lastmatchdate"] for s in data["leaderboardStats"]
            }
            profiles = {
                m["profile_id"]: dates[g["id"]]
                for g in data["statGroups"]
                if g["id"] in dates
                for m in g["members"]
            }
            with db.connect() as c:
                known = dict(
                    c.execute(
                        sa.text(
                            """select profile,changed from poll_cursor
                    where ladder=:l and profile=any(:p) and checked>now()-interval '24 hours'"""
                        ),
                        {"l": ladder, "p": list(profiles)},
                    ).all()
                )
            changed = [p for p, d in profiles.items() if known.get(p) != d or not d]
            for ids, matches in relic.histories(client, changed):
                if not matches:
                    continue
                with db.begin() as c:
                    existing = set(
                        c.scalars(
                            sa.select(raw.c.id).where(
                                raw.c.id.in_([str(m["id"]) for m in matches]),
                                raw.c.problem.is_(None),
                            )
                        )
                    )
                    seen = set()
                    for m in matches:
                        if not is_ranked(m["matchtype_id"], m.get("description")):
                            counts["skipped"] += 1
                            continue
                        seen.update(p["profile_id"] for p in m["matchhistorymember"])
                        if str(m["id"]) in existing:
                            continue
                        counts[ingest(c, m)] += 1
                    for p in ids:
                        if p in seen:
                            c.execute(
                                sa.text(
                                    """insert into poll_cursor(ladder,profile,changed) values(:l,:p,:d)
                            on conflict(ladder,profile) do update set checked=now(),changed=excluded.changed"""
                                ),
                                {"l": ladder, "p": p, "d": profiles[p]},
                            )
            next_start = (
                start + 200 if start + 199 < data["rankTotal"] and profiles else 1
            )
            with db.begin() as c:
                if start != 1 or resume_at == 1 or next_start == 1:
                    c.execute(
                        sa.text(
                            "insert into poll_page values(:l,:s) on conflict(ladder) do update set start_at=excluded.start_at"
                        ),
                        {"l": ladder, "s": next_start},
                    )
                changed_stats = refresh(c)
            if changed_stats:
                publish_match_count(db)
            print(
                datetime.now(UTC).isoformat(),
                ladder,
                start,
                len(changed),
                dict(counts),
                flush=True,
            )
            counts["profiles"] += len(changed)
            if next_start == 1:
                break
    with db.begin() as c:
        if c.exec_driver_sql("select to_regclass('ranked_block')").scalar():
            refresh_modes(c)
    return counts


def run(db, pages, once):
    from aoestats.integrations.relic.provider import require_provider

    require_provider()
    with (
        db.connect() as lock,
        httpx.Client(base_url=relic.COMMUNITY_URL, timeout=25) as client,
    ):
        # A session advisory lock outlives rollback. Physically close its session
        # even on task failure so the next sweep can use any pooled connection.
        lock.detach()
        if not lock.exec_driver_sql("select pg_try_advisory_lock(491722)").scalar():
            return {"already_running": 1}
        lock.commit()
        with db.begin() as c:
            setup(c)
        while True:
            start = time.monotonic()
            try:
                counts = cycle(db, client, pages)
                print(
                    datetime.now(UTC).isoformat(), "completed", dict(counts), flush=True
                )
            except Exception as exc:
                print("collection failed", type(exc).__name__, flush=True)
                if once:
                    raise
            if once:
                return dict(counts)
            time.sleep(
                max(
                    1,
                    int(os.getenv("POLL_SECONDS", "900")) - (time.monotonic() - start),
                )
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--pages", type=int, default=int(os.getenv("PAGES_PER_LADDER", "1"))
    )
    args = parser.parse_args()
    run(engine(), args.pages, args.once)


if __name__ == "__main__":
    main()
