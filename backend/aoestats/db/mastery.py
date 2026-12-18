"""Daily observations for ranked 1v1 Random Map, including earlier mirrors."""

from datetime import timedelta

import sqlalchemy as sa

from aoestats.db.models import (
    catalog,
    game,
    mastery_pick,
    mastery_summary,
    patch,
    pending_game,
    seat,
    stats_state,
)

# Days in the default report. Keep in step with defaultDays in frontend/src/lib/time.ts.
DEFAULT_DAYS = 90
WINDOW = ["first_day", "last_day"]
REPORTED = [k for k in mastery_summary.c.keys() if k not in ("patch", *WINDOW)]


def latest_patch(c):
    return c.scalar(
        sa.select(patch.c.number)
        .where(patch.c.published)
        .order_by(patch.c.released.desc().nulls_last(), patch.c.number.desc())
        .limit(1)
    )


def default_windows(c):
    """The default report's dates today and after the next UTC midnight."""
    today = c.scalar(
        sa.select(sa.cast(sa.func.timezone("UTC", sa.func.now()), sa.Date))
    )
    return [
        (last - timedelta(days=DEFAULT_DAYS - 1), last)
        for last in (today, today + timedelta(days=1))
    ]


def summarize(c, windows=True):
    """Store the unfiltered reports most visitors open, using the filtered query."""
    selections = [(number, None, None) for number in {None, latest_patch(c)}]
    if windows:
        selections += [(None, *window) for window in default_windows(c)]
    # Revision 0006 runs before the date columns exist.
    dated = WINDOW if windows else []
    c.execute(mastery_summary.delete())
    for number, *days in selections:
        rows = sa.func.published.mastery(
            None, number, *days, None, None, None, False
        ).table_valued(*REPORTED)
        stored = [sa.literal(day, sa.Date) for day in days[: len(dated)]]
        c.execute(
            mastery_summary.insert().from_select(
                ["patch", *REPORTED, *dated],
                sa.select(sa.literal(number, sa.Integer), rows, *stored),
            )
        )


def rebuild(c, windows=True):
    """Replace the snapshot atomically. Late games can move every later pick."""
    c.execute(sa.select(sa.func.pg_advisory_xact_lock(491726)))
    g, s = game.c, seat.c
    # Equal start times have the same number of strictly earlier games.
    prior = (
        sa.func.rank().over(
            partition_by=(s.profile_id, catalog.c.slug), order_by=g.started
        )
        - 1
    )

    # Subtract all ties at this start, including the current game.
    def recent_count(*keys):
        window = sa.func.count().over(
            partition_by=keys,
            order_by=sa.extract("epoch", g.started),
            range_=(-90 * 86400, 0),
        )
        return window - sa.func.count().over(partition_by=(*keys, g.started))

    recent = recent_count(s.profile_id)
    same_civ = recent_count(s.profile_id, catalog.c.slug)
    observations = (
        sa.select(
            catalog.c.slug,
            s.profile_id,
            g.patch,
            sa.cast(g.started.op("at time zone")("UTC"), sa.Date),
            g.map,
            sa.func.ceil(g.elo),
            g.mirror,
            s.won,
            sa.func.least(prior, 51),
            sa.case((recent >= 20, 2 * same_civ >= recent)),
        )
        .select_from(game.join(seat).join(catalog, catalog.c.id == s.civ))
        .where(
            g.mode == "random_map",
            g.size == 2,
            g.event.is_(None),
            g.seconds.between(300, 10800),
            g.started.is_not(None),
            s.profile_id > 0,
            s.won.is_not(None),
            sa.or_(
                g.patch.is_(None),
                g.patch.in_(sa.select(patch.c.number).where(patch.c.published)),
            ),
            ~sa.exists().where(pending_game.c.id == g.id),
        )
    )
    c.execute(mastery_pick.delete())
    c.execute(mastery_pick.insert().from_select(mastery_pick.c.keys(), observations))
    summarize(c, windows)
    c.execute(stats_state.update().values(mastery_at=sa.func.clock_timestamp()))
