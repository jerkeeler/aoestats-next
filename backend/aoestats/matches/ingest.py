import re

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from aoestats.db.models import game, raw, seat
from aoestats.matches.catalog import is_ranked
from aoestats.matches.parsing import parse
from aoestats.patches import resolve_patch


def match_id(value):
    text = str(value)
    if re.fullmatch(r"0|[1-9][0-9]{0,18}", text) and int(text) < 2**63:
        return int(text)
    return None


def ingest(c, m):
    if not is_ranked(m.get("matchtype_id"), m.get("description")):
        return "skipped"
    mid = match_id(m.get("id"))
    if mid is None:
        return "skipped"
    gid = str(mid)
    reason = None
    metadata = {}
    try:
        row, players = parse(m)
        if row["gamemod_id"] is not None:
            metadata["gamemod_id"] = row["gamemod_id"]
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
    ) as e:
        # The collector logs these counters. Never copy exception values
        # (including missing profile IDs) from upstream input into logs.
        reason = type(e).__name__
        if str(e) in {
            "Invalid match settings",
            "Incomplete match",
            "Inconsistent teams",
        }:
            reason += f": {e}"
    # Keep resolution and insertion on one calendar version across a rollover.
    c.exec_driver_sql("select pg_advisory_xact_lock_shared(491725)")
    # Only the validated build ID is needed by the patch backfill. Retry
    # fetches fresh data by ID. Leave pre-existing historical payloads intact.
    stmt = insert(raw).values(id=gid, payload=metadata, problem=reason)
    c.execute(
        stmt.on_conflict_do_update(
            index_elements=["id"],
            set_={"problem": reason},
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
