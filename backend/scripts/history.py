"""Fetch profile history or reprocess held matches."""

import argparse
import time

import httpx
import sqlalchemy as sa

from aoestats.db.connection import engine
from aoestats.db.models import raw
from aoestats.integrations.relic.client import (
    COMMUNITY_URL,
    LEADERBOARD,
    PROFILE_HISTORY,
    request,
)
from aoestats.integrations.relic.provider import require_provider
from aoestats.matches.ingest import ingest

if __name__ == "__main__":
    from collections import Counter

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
        with db.begin() as c:
            for m in (
                c.execution_options(stream_results=True)
                .execute(sa.select(raw.c.payload).where(raw.c.problem.is_not(None)))
                .scalars()
            ):
                c.execution_options(stream_results=False)
                counts[ingest(c, m)] += 1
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
