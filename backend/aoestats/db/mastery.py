"""Daily observations for ranked 1v1 Random Map, including earlier mirrors."""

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


def latest_patch(c):
    return c.scalar(
        sa.select(patch.c.number)
        .where(patch.c.published)
        .order_by(patch.c.released.desc().nulls_last(), patch.c.number.desc())
        .limit(1)
    )


def rebuild(c):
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
    c.execute(mastery_summary.delete())
    # Use the same grouped query for the two high-traffic selections and custom filters.
    for number in {None, latest_patch(c)}:
        rows = sa.func.published.mastery(
            None, number, None, None, None, None, None, False
        ).table_valued(*mastery_summary.c.keys()[1:])
        c.execute(
            mastery_summary.insert().from_select(
                mastery_summary.c.keys(),
                sa.select(sa.literal(number, sa.Integer), rows),
            )
        )
    c.execute(stats_state.update().values(mastery_at=sa.func.clock_timestamp()))
