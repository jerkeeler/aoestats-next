"""Durable ID delivery. Redis can lose a message without losing the pending ID."""

import json
import logging
import os
from functools import lru_cache
from uuid import uuid4

import httpx
import sqlalchemy as sa
from celery import Celery
from celery.schedules import crontab
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

import collector
from db import engine
from patches import fetch_releases, reconcile
from relic import COMMUNITY_URL, ingest, request
from summary import refresh

if os.environ.get("REQUIRE_MATCH_PROVIDER") == "1":
    from match_source import require_provider

    require_provider()

LOG = logging.getLogger(__name__)
BATCH = 10
MAX_ATTEMPTS = 9
app = Celery(
    "aoestats", broker=os.environ.get("CELERY_BROKER_URL", "redis://broker:6379/0")
)
app.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    task_default_queue="maintenance",
    task_routes={
        "jobs.download": {"queue": "high_priority"},
        "jobs.recover": {"queue": "high_priority"},
    },
    broker_connection_retry_on_startup=True,
    broker_transport_options={"socket_connect_timeout": 3, "socket_timeout": 5},
    beat_schedule={
        "recover-due-ids": {
            "task": "jobs.recover",
            "schedule": 5.0,
            "options": {"expires": 10},
        },
        "weekly-parquet": {
            "task": "jobs.weekly",
            "schedule": crontab(day_of_week="sunday", hour=6, minute=15),
        },
        "official-patch-news": {
            "task": "jobs.detect_patches",
            "schedule": crontab(minute=10, hour="*/6"),
            "options": {"expires": 3600},
        },
        "match-patch-builds": {
            "task": "jobs.sync_patches",
            "schedule": crontab(minute="5,20,35,50"),
            "options": {"expires": 840},
        },
        "ranked-sweep": {
            "task": "jobs.sweep",
            "schedule": crontab(minute="*/15"),
            "options": {"expires": 840},
        },
        "expire-monitor-rows": {
            "task": "jobs.cleanup",
            "schedule": crontab(hour=4, minute=10),
        },
    },
)


# Create pools after Celery forks, never share open connections across processes.
@lru_cache(maxsize=1)
def database():
    return engine()


def claim(c):
    lease_id = str(uuid4())
    ids = (
        c.execute(
            sa.text("""
        with batch as (
            select id from live_match where state='pending' and due<=now()
            order by due,id limit :size for update skip locked
        )
        update live_match set lease=cast(:lease_id as uuid),due=now()+interval '90 seconds'
        from batch where live_match.id=batch.id returning live_match.id
    """),
            {"size": BATCH, "lease_id": lease_id},
        )
        .scalars()
        .all()
    )
    return lease_id, sorted(ids)


def dispatch(db):
    # Cap each pass so a burst cannot starve discovery. Beat also recovers expired leases.
    for _ in range(20):
        with db.begin() as c:
            lease_id, ids = claim(c)
        if not ids:
            return
        try:
            download.apply_async(args=(lease_id, ids), retry=False, expires=90)
        except (OperationalError, RedisError, OSError) as exc:
            LOG.warning("Broker publish failed (%s), retaining IDs", type(exc).__name__)
            with db.begin() as c:
                c.execute(
                    sa.text("""update live_match set lease=null,due=now()+interval '5 seconds'
                 where id=any(:ids) and lease=cast(:lease_id as uuid)"""),
                    {"ids": ids, "lease_id": lease_id},
                )
            return


def lookup(client, ids):
    if not 0 < len(ids) <= BATCH:
        raise ValueError("Invalid match batch")
    data = request(
        client,
        "leaderboard/getMatchHistory",
        matchIDs=json.dumps(ids, separators=(",", ":")),
    )
    return {int(m["id"]): m for m in data["matchHistory"] if int(m["id"]) in ids}


def finish(c, lease_id, ids, matches, problem="awaiting result"):
    # Ignore old deliveries after a lease expires or the lobby reappears.
    rows = c.execute(
        sa.text("""
        select id,attempts,exists(select 1 from game g where g.id='r:'||m.id) as stored
        from live_match m where id=any(:ids) and lease=cast(:lease_id as uuid)
          and state='pending' order by id for update
    """),
        {"ids": ids, "lease_id": lease_id},
    ).all()
    for mid, attempts, stored in rows:
        result = problem
        if stored:
            result = "existing"
        elif mid in matches:
            match = matches[mid]
            if match.get("matchtype_id") is None or not match.get("description"):
                result = "awaiting match metadata"
            else:
                result = ingest(c, match)
        attempts += 1
        if result in ("added", "existing"):
            state = "done"
        elif result == "skipped":
            state = "ignored"
        else:
            state = "failed" if attempts >= MAX_ATTEMPTS else "pending"
        c.execute(
            sa.text("""
          update live_match set state=:state,lease=null,attempts=:attempts,
            stored_at=case when :state='done' then clock_timestamp() end,
            problem=:problem,
            due=case when :state='pending' then now()+make_interval(secs=>:delay) end
          where id=:mid
        """),
            {
                "mid": mid,
                "state": state,
                "attempts": attempts,
                "delay": min(300, 5 * 2 ** (attempts - 1)),
                "problem": result[:120] if state in ("failed", "pending") else None,
            },
        )
        if state == "failed":
            LOG.warning("Match %s exhausted retries", mid)
    if rows:
        refresh(c)
    return len(rows)


@app.task(name="jobs.download", acks_late=True, soft_time_limit=50, time_limit=65)
def download(lease_id, ids):
    problem = "awaiting result"
    try:
        with httpx.Client(
            base_url=COMMUNITY_URL,
            timeout=12,
            headers={"User-Agent": "aoestats.io bot"},
        ) as client:
            matches = lookup(client, ids)
    except (RuntimeError, ValueError, KeyError, TypeError, OSError) as exc:
        matches = {}
        problem = "lookup " + type(exc).__name__
        LOG.warning("Match detail lookup delayed (%s)", type(exc).__name__)
    with database().begin() as c:
        return finish(c, lease_id, ids, matches, problem)


@app.task(name="jobs.recover")
def recover():
    dispatch(database())


@app.task(name="jobs.sweep")
def sweep():
    counts = collector.run(
        database(), int(os.getenv("PAGES_PER_LADDER", "1")), once=True
    )
    LOG.info("Ranked reconciliation complete: %s", counts)


@app.task(name="jobs.cleanup")
def cleanup():
    with database().begin() as c:
        c.exec_driver_sql("""delete from live_match where
          (state in ('done','ignored') and missing_at<now()-interval '1 day') or
          (state='failed' and missing_at<now()-interval '30 days')""")


@app.task(
    name="jobs.weekly",
    autoretry_for=(Exception,),
    retry_kwargs={"max_retries": 3},
    default_retry_delay=900,
)
def weekly():
    from pathlib import Path

    from backup import weekly_export

    counts = weekly_export(database(), Path(os.environ["DUMP_DIR"]))
    LOG.info("Weekly Parquet export complete: %s", counts)


@app.task(name="jobs.sync_patches")
def sync_patches():
    # Build matching continues even if the news feed is unavailable.
    with database().begin() as c:
        report = reconcile(c)
    LOG.info("Patch build reconciliation: %s", report)


@app.task(
    name="jobs.detect_patches",
    autoretry_for=(httpx.HTTPError,),
    retry_backoff=300,
    max_retries=3,
)
def detect_patches():
    releases = fetch_releases()
    with database().begin() as c:
        report = reconcile(c, releases)
    LOG.info("Official Age II releases: %s", report)
