"""Fetch profile history or reprocess held matches."""

import argparse
import time
from collections import Counter

import httpx
import sqlalchemy as sa

from aoestats.db.connection import engine
from aoestats.db.models import raw
from aoestats.integrations.relic.client import (
    BATCH,
    COMMUNITY_URL,
    LEADERBOARD,
    PROFILE_HISTORY,
    lookup,
    request,
)
from aoestats.integrations.relic.provider import require_provider
from aoestats.matches.ingest import ingest, match_id


def retry_held(db, client):
    """Fetch one page at a time, with no DB transaction open during I/O."""
    counts = Counter()
    cursor = ""
    while True:
        with db.connect() as c:
            keys = c.scalars(
                sa.select(raw.c.id)
                .where(raw.c.problem.is_not(None), raw.c.id > cursor)
                .order_by(raw.c.id)
                .limit(BATCH)
            ).all()
        if not keys:
            return counts
        cursor = keys[-1]
        ids = [mid for key in keys if (mid := match_id(key)) is not None]
        counts["invalid_id"] += len(keys) - len(ids)
        if not ids:
            continue
        time.sleep(0.25)
        matches = lookup(client, ids)
        with db.begin() as c:
            for mid in ids:
                m = matches.get(mid)
                if not m or str(m.get("id")) != str(mid):
                    counts["unavailable"] += 1
                    continue
                counts[ingest(c, m)] += 1


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("profiles", nargs="*", type=int)
    cli.add_argument("--start", type=int, default=1)
    cli.add_argument(
        "--count", type=int, choices=range(1, 201), metavar="1..200", default=10
    )
    cli.add_argument("--retry", action="store_true")
    args = cli.parse_args()
    require_provider()
    db = engine()
    counts = Counter()
    if args.retry:
        with httpx.Client(base_url=COMMUNITY_URL, timeout=20) as client:
            counts = retry_held(db, client)
    else:
        with httpx.Client(base_url=COMMUNITY_URL, timeout=20) as client:
            profiles = args.profiles or [
                p["profile_id"]
                for g in request(
                    client,
                    LEADERBOARD,
                    leaderboard_id=3,
                    start=args.start,
                    count=args.count,
                )["statGroups"]
                for p in g["members"]
            ]
            for profile in profiles:
                time.sleep(0.25)
                data = request(
                    client,
                    PROFILE_HISTORY,
                    profile_id=profile,
                )
                with db.begin() as c:
                    for m in data["matchHistoryStats"]:
                        counts[ingest(c, m)] += 1
    from aoestats.db.summary import refresh

    with db.begin() as c:
        refresh(c)
    print(counts)
