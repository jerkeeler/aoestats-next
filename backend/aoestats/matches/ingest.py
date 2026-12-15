import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from aoestats.db.models import game, raw, seat
from aoestats.matches.catalog import is_ranked
from aoestats.matches.parsing import parse
from aoestats.patches import resolve_patch


def ingest(c, m):
    if not is_ranked(m.get("matchtype_id"), m.get("description")):
        return "skipped"
    gid = str(m["id"])
    reason = None
    try:
        row, players = parse(m)
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
    ) as e:
        reason = f"{type(e).__name__}: {e}"
    # Keep resolution and insertion on one calendar version across a rollover.
    c.exec_driver_sql("select pg_advisory_xact_lock_shared(491725)")
    stmt = insert(raw).values(id=gid, payload=m, problem=reason)
    c.execute(
        stmt.on_conflict_do_update(
            index_elements=["id"],
            set_={"payload": stmt.excluded.payload, "problem": reason},
            where=raw.c.problem.is_not(None),
        )
    )
    if reason:
        return "held " + reason
    row["patch"] = resolve_patch(c, row["started"], row["gamemod_id"])
    if c.execute(
        insert(game).values(**row).on_conflict_do_nothing().returning(game.c.id)
    ).scalar():
        c.execute(seat.insert(), players)
        c.execute(
            sa.text("insert into pending_game values(:id) on conflict do nothing"),
            {"id": row["id"]},
        )
        return "added"
    return "existing"
