"""Publish the committed all-time total to the disposable web cache."""

import logging
import os
from functools import lru_cache

from redis import Redis, RedisError, WatchError
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy.exc import SQLAlchemyError


@lru_cache(maxsize=1)
def _client(url):
    return Redis.from_url(
        url,
        socket_connect_timeout=0.35,
        socket_timeout=0.35,
        retry=Retry(NoBackoff(), 0),
    )


def publish_match_count(db):
    url = os.getenv("REDIS_URL")
    if not url:
        return
    try:
        key = f"aoe:match-count:{db.url.database}"
        # Read after commit. If another worker publishes while we read, retry
        # with a fresh snapshot instead of overwriting its newer total.
        with _client(url).pipeline() as pipe:
            for _ in range(3):
                try:
                    pipe.watch(key)
                    with db.connect() as c:
                        total = c.exec_driver_sql(
                            "select game_count from stats_state"
                        ).scalar()
                    if total is None:
                        return
                    pipe.multi()
                    pipe.set(key, total, ex=900)
                    pipe.execute()
                    return
                except WatchError:
                    continue
    except (RedisError, SQLAlchemyError, OSError, ValueError) as exc:
        logging.getLogger(__name__).warning(
            "Match total cache unavailable (%s)", type(exc).__name__
        )
