"""Age II release discovery, Relic build inference and ranked game assignment."""

import argparse
import logging
import re
from datetime import UTC, datetime
from html import unescape
from urllib.parse import urlsplit

import httpx
import sqlalchemy as sa

from db import engine, insert, patch
from summary import refresh

LOG = logging.getLogger(__name__)
FEED = "https://www.ageofempires.com/wp-json/wp/v2/posts"
TITLE = re.compile(
    r"^Age of Empires II:\s*Definitive Edition\s*[-–—:]\s*"
    r"(?:(?:Minor|Wololo Map) )?(?:Update|Hotfix|Patch)\s+(\d{4,9})\s*$",
    re.IGNORECASE,
)
# Publication time is a fallback. A replay of an old build on release day still
# belongs to that build. Retain the date-only convention for imported calendars.
START = "coalesce(started_at,released::timestamp at time zone 'UTC')"
RANKED = "mode not in ('custom','tournament','unclassified')"


def official_url(url):
    parsed = urlsplit(url)
    return (
        parsed.scheme == "https"
        and parsed.netloc in {"www.ageofempires.com", "ageofempires.com"}
        and parsed.path.startswith("/news/")
    )


def discover(client, *, history=False):
    """Page the official title index, excluding previews and other AoE titles."""
    releases = {}
    for page in range(1, 21):
        response = client.get(
            FEED,
            params={
                "search": "Age of Empires II",
                "search_columns[]": "post_title",
                "per_page": 100,
                "_fields": "title,date_gmt,link",
                "page": page,
            },
        )
        response.raise_for_status()
        posts = response.json()
        if not isinstance(posts, list):
            raise TypeError("Invalid Age II news feed")
        for post in posts:
            title = unescape(post["title"]["rendered"]).strip()
            match = TITLE.match(title)
            if not match or not official_url(post["link"]):
                continue
            number = int(match.group(1))
            when = datetime.fromisoformat(post["date_gmt"])
            when = when.astimezone(UTC) if when.tzinfo else when.replace(tzinfo=UTC)
            releases.setdefault(
                number,
                {
                    "number": number,
                    "released": when.date(),
                    "started_at": when,
                    "url": post["link"],
                    "description": title,
                },
            )
        if not history or page >= int(response.headers.get("x-wp-totalpages", 1)):
            break
    else:
        raise ValueError("Age II feed page limit reached")
    if not releases:
        raise ValueError("No numbered Age II release in the official feed")
    return list(releases.values())


def fetch_releases(history=False):
    with httpx.Client(
        timeout=20, headers={"User-Agent": "aoestats.io patch monitor"}
    ) as client:
        return discover(client, history=history)


def resolve_patch(c, started, gamemod_id):
    return c.scalar(
        sa.text(f"""
        select number from patch
        where gamemod_id=:mod or {START} <= :started
        order by coalesce(gamemod_id=:mod,false) desc, {START} desc, number desc
        limit 1
    """),
        {"mod": gamemod_id, "started": started},
    )


def record_official(c, releases):
    """Fill gaps only, preserving operator edits and publication decisions."""
    if not releases:
        return 0
    stmt = insert(patch).values(
        [{**r, "auto_publish": True, "published": False} for r in releases]
    )
    new = stmt.excluded
    missing = sa.and_(patch.c.started_at.is_(None), patch.c.released == new.released)
    edits = {
        "url": sa.case((patch.c.url == "", new.url), else_=patch.c.url),
        "description": sa.case(
            (patch.c.description == "", new.description), else_=patch.c.description
        ),
        "started_at": sa.case((missing, new.started_at), else_=patch.c.started_at),
    }
    stmt = stmt.on_conflict_do_update(
        index_elements=["number"],
        set_=edits,
        where=sa.or_(patch.c.url == "", patch.c.description == "", missing),
    ).returning(patch.c.number)
    changed = c.scalars(stmt).all()
    if changed:
        LOG.info("Age II release metadata updated for %s", changed)
    return len(changed)


def infer_mods(c):
    # One index seek per build, not a full game scan per patch. Ignore builds
    # already observed before release day (stragglers during rollout). Like
    # AoM, pick the highest unclaimed ID, bounded by the next release.
    if not c.exec_driver_sql(
        "select exists(select 1 from patch where gamemod_id is null)"
    ).scalar():
        return 0
    return c.exec_driver_sql(f"""
    with recursive builds(gamemod_id,first_seen) as (
      (select gamemod_id,started from game where gamemod_id is not null and {RANKED}
        and started is not null order by gamemod_id,started limit 1)
      union all
      select nxt.* from builds b cross join lateral (
        select g.gamemod_id,g.started from game g where g.gamemod_id>b.gamemod_id
          and {RANKED} and started is not null order by g.gamemod_id,g.started limit 1
      ) nxt
    ), candidates as (
      select p.number,max(b.gamemod_id) as mod from builds b
      cross join lateral (
        select number,gamemod_id from patch
        where released <= (b.first_seen at time zone 'UTC')::date
        order by released desc,
          case when {START}<=b.first_seen then {START} end desc nulls last,
          {START},number desc limit 1
      ) p
      where p.gamemod_id is null and not exists (
        select 1 from patch used where used.gamemod_id=b.gamemod_id)
      group by p.number
    )
    update patch p set gamemod_id=c.mod from candidates c where p.number=c.number
    """).rowcount


def reassign(c):
    # A direct build match wins even outside its timestamp window. For games
    # without a build match, use non-overlapping half-open time windows.
    return c.exec_driver_sql(f"""
      with calendar as (
        select number, {START} since,
          lead({START},1,'infinity') over(order by {START},number) until
        from patch where {START} is not null
      ), resolved as (
        select g.id,g.patch as previous,coalesce(exact.number,dates.number) as target from game g
        left join patch exact on exact.gamemod_id=g.gamemod_id
        left join calendar dates on exact.number is null and g.started >= dates.since
          and g.started < dates.until
        where not g.patch_locked and {RANKED}
      ), moved as (
        update game g set patch=r.target from resolved r where g.id=r.id
          and r.target is not null and g.patch is distinct from r.target
        returning r.previous,r.target
      )
      select previous,target,count(*) from moved group by previous,target
    """).all()


def reconcile(c, releases=(), *, backfill=False, override=None):
    run = c.exec_driver_sql
    run("select pg_advisory_xact_lock(491725)")
    changes = record_official(c, releases)
    if override:
        stmt = insert(patch).values(**override)
        c.execute(stmt.on_conflict_do_update(index_elements=["number"], set_=override))
        changes += 1
    loaded = 0
    if backfill:
        # Upgrade prior installations where the build was only in raw JSON.
        loaded = run(f"""
          update game g set gamemod_id=(i.payload->>'gamemod_id')::int from inbox i
          where g.id='r:'||i.id and g.gamemod_id is null and {RANKED}
          and (i.payload->>'gamemod_id') ~ '^[1-9][0-9]{{0,8}}$'
        """).rowcount
    inferred = infer_mods(c)
    moved = reassign(c) if changes or inferred or backfill else []
    published = run(f"""update patch p set published=true,auto_publish=false
      where p.auto_publish and not p.published and p.gamemod_id is not null
        and exists(select 1 from game g where g.patch=p.number and {RANKED}
                   and g.gamemod_id=p.gamemod_id and size>1 and seconds between 300 and 10800)
    """).rowcount
    if moved:
        affected = {number for old, new, _ in moved for number in (old, new)}
        refresh(c, full=backfill, affected=affected)
    else:
        if backfill:
            refresh(c)
        if changes or inferred or published:
            run("update stats_state set version=gen_random_uuid()")
    return {
        "metadata": changes,
        "loaded": loaded,
        "inferred": inferred,
        "reassigned": sum(count for _, _, count in moved),
        "published": published,
    }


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
