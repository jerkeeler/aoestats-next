"""Discover releases, edit the calendar and reconcile ranked games."""

import argparse
from datetime import UTC, datetime

import sqlalchemy as sa

from aoestats.db.connection import engine
from aoestats.db.models import patch
from aoestats.integrations.news import fetch_releases, official_url
from aoestats.patches import reconcile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--discover", action="store_true", help="Load the official release archive"
    )
    parser.add_argument(
        "--backfill",
        action="store_true",
        help="Read older game mods from inbox and reconcile ranked matches",
    )
    parser.add_argument("--number", type=int, help="Create or edit one release")
    parser.add_argument(
        "--start",
        type=datetime.fromisoformat,
        help="ISO release timestamp with timezone",
    )
    parser.add_argument("--gamemod-id", type=int)
    parser.add_argument("--url")
    parser.add_argument("--description")
    parser.add_argument("--app-binary-checksum", type=int)
    parser.add_argument("--data-checksum", type=int)
    parser.add_argument("--published", action=argparse.BooleanOptionalAction)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Roll back all changes after reporting counts",
    )
    args = parser.parse_args()
    override = {
        name: getattr(args, name)
        for name in (
            "number",
            "gamemod_id",
            "url",
            "description",
            "app_binary_checksum",
            "data_checksum",
            "published",
        )
        if getattr(args, name) is not None
    }
    if (override or args.start) and not args.number:
        parser.error("--number is required when setting release metadata")
    if args.url and not official_url(args.url):
        parser.error("Expected an HTTPS ageofempires.com news link")
    if args.start:
        if args.start.tzinfo is None:
            parser.error("--start needs a timezone")
        start = args.start.astimezone(UTC)
        override.update(released=start.date(), started_at=start)
    if args.published is not None:
        override["auto_publish"] = False
    releases = fetch_releases(True) if args.discover else []
    with engine().begin() as c:
        if (
            args.number
            and not args.start
            and not c.scalar(
                sa.select(patch.c.number).where(patch.c.number == args.number)
            )
        ):
            parser.error("--start is required for a new patch")
        print(reconcile(c, releases, backfill=args.backfill, override=override))
        if args.dry_run:
            c.rollback()


if __name__ == "__main__":
    main()
