"""Run patch review without Celery Beat for a standalone local collector."""

import logging
import time

import httpx
from sqlalchemy.exc import SQLAlchemyError

from aoestats.workers.jobs import detect_patches, sync_patches

LOG = logging.getLogger(__name__)


def main():
    next_news = 0
    while True:
        try:
            sync_patches.run()
        except SQLAlchemyError as exc:
            LOG.warning(
                "Patch sync failed (%s), retrying next minute", type(exc).__name__
            )
        if time.monotonic() >= next_news:
            try:
                detect_patches.run()
                next_news = time.monotonic() + 6 * 3600
            except (
                httpx.HTTPError,
                SQLAlchemyError,
                ValueError,
                TypeError,
                KeyError,
            ) as exc:
                LOG.warning("Patch news delayed (%s)", type(exc).__name__)
                next_news = time.monotonic() + 300
        time.sleep(60)


if __name__ == "__main__":
    main()
