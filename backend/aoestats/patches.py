"""Relic build inference and ranked game assignment."""

import logging

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from aoestats.db.mastery import latest_patch, rebuild
from aoestats.db.models import patch
from aoestats.db.summary import refresh

LOG = logging.getLogger(__name__)
# Publication time is a fallback. A replay of an old build on release day still
# belongs to that build. Retain the date-only convention for imported calendars.
START = "coalesce(started_at,released::timestamp at time zone 'UTC')"
RANKED = "mode not in ('custom','tournament','unclassified')"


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


def reassign(c, *, edited_number=None):
    # A direct build match wins even outside its timestamp window. For games
    # without a build match, use non-overlapping half-open time windows.
    return c.exec_driver_sql(
        f"""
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
          and (r.target is not null or r.previous=%s) and g.patch is distinct from r.target
        returning r.previous,r.target
      )
      select previous,target,count(*) from moved group by previous,target
    """,
        (edited_number,),
    ).all()


def reconcile(c, releases=(), *, backfill=False, override=None, infer=True):
    run = c.exec_driver_sql
    run("select pg_advisory_xact_lock(491725)")
    previous_latest = latest_patch(c) if override else None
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
    inferred = infer_mods(c) if infer else 0
    moved = reassign(c) if changes or inferred or backfill else []
    published = run(f"""update patch p set published=true,auto_publish=false
      where p.auto_publish and not p.published and p.gamemod_id is not null
        and exists(select 1 from game g where g.patch=p.number and {RANKED}
                   and g.gamemod_id=p.gamemod_id and size>1 and seconds between 300 and 10800)
    """).rowcount if infer else 0
    if moved:
        affected = {number for old, new, _ in moved for number in (old, new)}
        refresh(c, full=backfill, affected=affected)
    else:
        if backfill:
            refresh(c)
        if published or (
            override and ("published" in override or previous_latest != latest_patch(c))
        ):
            rebuild(c)
        if changes or inferred or published:
            run("update stats_state set version=gen_random_uuid()")
    return {
        "metadata": changes,
        "loaded": loaded,
        "inferred": inferred,
        "reassigned": sum(count for _, _, count in moved),
        "published": published,
    }
