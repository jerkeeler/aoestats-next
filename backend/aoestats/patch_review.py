"""Ranked build discovery and owner-approved publication."""

import logging
from datetime import UTC

import httpx
import sqlalchemy as sa

from aoestats.db.mastery import latest_patch, rebuild
from aoestats.db.summary import refresh
from aoestats.integrations.discord import deliver
from aoestats.integrations.relic.client import COMMUNITY_URL, lookup
from aoestats.patches import RANKED, START, reassign, reconcile

LOG = logging.getLogger(__name__)


def suggest(c, releases):
    latest = max(releases, key=lambda release: release["started_at"])
    c.execute(
        sa.text("""
        insert into patch_suggestion(number,started_at,url,description)
        values(:number,:started_at,:url,:description)
        on conflict(singleton) do update set number=excluded.number,
        started_at=excluded.started_at,url=excluded.url,description=excluded.description
        where excluded.started_at >= patch_suggestion.started_at
    """),
        latest,
    )


def detect(c):
    # Seek each mod via game_mod_start, then read only the recent matches for
    # unseen mods. This also catches games inserted by standalone collectors.
    changed = c.exec_driver_sql(f"""
        with recursive mods(mod) as (
          (select gamemod_id from game where gamemod_id is not null order by gamemod_id limit 1)
          union all
          select next.mod from mods m cross join lateral (
            select gamemod_id from game where gamemod_id > m.mod order by gamemod_id limit 1
          ) next(mod)
        )
        insert into patch_review(gamemod_id,match_id,first_seen)
        select mod, sample.mid, sample.started from mods
        cross join lateral (
          select substring(id from 3)::bigint as mid, started from game
          where gamemod_id=mod and {RANKED} and id ~ '^r:[0-9]+$'
            and started >= greatest(now()-interval '24 hours',(select max({START}) from patch))
          order by started,id limit 1
        ) sample
        where not exists (select from patch where gamemod_id=mod)
        on conflict(gamemod_id) do update set first_seen=excluded.first_seen,
            match_id=excluded.match_id
        where patch_review.status='pending' and excluded.first_seen < patch_review.first_seen
    """).rowcount
    c.exec_driver_sql("""
        update patch_review r set status='published',number=p.number
        from patch p where p.gamemod_id=r.gamemod_id and p.published and r.status='pending'
    """)
    return changed


def checksums(match, mid, mod):
    if (
        not isinstance(match, dict)
        or match.get("id") != mid
        or str(match.get("gamemod_id")) != str(mod)
    ):
        return None
    fields = match.get("gamemod")
    if isinstance(fields, dict):
        pair = fields.get("appbinarychecksum"), fields.get("datachecksum")
        if all(type(n) is int and -(2**31) <= n < 2**31 for n in pair):
            return pair
    return None


def enrich(db):
    with db.begin() as c:
        pending = c.exec_driver_sql("""
            select r.gamemod_id,r.match_id,i.payload from patch_review r
            left join inbox i on i.id=r.match_id::text
            where status='pending' and app_binary_checksum is null
        """).all()
    for mod, mid, payload in pending:
        pair = checksums(payload or {}, mid, mod)
        if not pair:
            try:
                with httpx.Client(base_url=COMMUNITY_URL, timeout=10) as client:
                    match = lookup(client, [mid]).get(mid)
                pair = checksums(match or {}, mid, mod)
            except (RuntimeError, ValueError, KeyError, TypeError, httpx.HTTPError):
                LOG.warning("Could not fetch checksums for ranked match %s", mid)
        if pair:
            with db.begin() as c:
                c.exec_driver_sql(
                    """
                    update patch_review set app_binary_checksum=%s,data_checksum=%s,discord_status=null
                    where gamemod_id=%s and match_id=%s and status='pending'
                """,
                    (*pair, mod, mid),
                )


def apply_edits(c):
    for edit in c.exec_driver_sql("""
        select * from patch_edit where not conflict order by original_number for update
    """).mappings():
        original, number = edit["original_number"], edit["number"]
        current = (
            c.exec_driver_sql(
                f"""
            select {START} as start,gamemod_id,published from patch where number=%s and xmin::text=%s for update
        """,
                (original, edit["revision"]),
            )
            .mappings()
            .first()
        )
        if (
            not current
            or c.exec_driver_sql(
                f"""
            select exists(select from patch where number<>%s and
              (number=%s or gamemod_id=%s or {START}=%s))
        """,
                (original, number, edit["gamemod_id"], edit["started_at"]),
            ).scalar()
        ):
            c.exec_driver_sql(
                "update patch_edit set conflict=true where original_number=%s",
                (original,),
            )
            continue
        previous_latest = latest_patch(c)
        c.execute(
            sa.text("""
            update patch set number=:number, started_at=:started_at,
                released=cast(:started_at at time zone 'UTC' as date), gamemod_id=:gamemod_id,
                app_binary_checksum=:app_binary_checksum, data_checksum=:data_checksum,
                description=:description, url=:url, published=:published, auto_publish=false
            where number=:original_number
        """),
            dict(edit),
        )
        affected = set()
        if original != number:
            # Locked imports retain their association when the label changes.
            c.exec_driver_sql(
                "update game set patch=%s where patch=%s", (number, original)
            )
            c.exec_driver_sql(
                """update patch_review set number=%s,discord_status=null
                where number=%s and status='published'""",
                (number, original),
            )
            affected.update([original, number])
        if (
            current["start"] != edit["started_at"]
            or current["gamemod_id"] != edit["gamemod_id"]
        ):
            for previous, target, _ in reassign(c, edited_number=number):
                affected.update([previous, target])
        if affected:
            refresh(c, affected=affected)
        else:
            visibility_changed = current["published"] != edit["published"]
            if visibility_changed or previous_latest != latest_patch(c):
                rebuild(c)
            c.exec_driver_sql("update stats_state set version=gen_random_uuid()")
        c.exec_driver_sql(
            "delete from patch_edit where original_number=%s", (original,)
        )


def publish(c):
    # Use the same lock order as ingestion and calendar maintenance.
    if not c.exec_driver_sql(
        "select exists(select from patch_review where status='approved') or exists(select from patch_edit where not conflict)"
    ).scalar():
        return
    c.exec_driver_sql("select pg_advisory_xact_lock(491725)")
    apply_edits(c)
    for row in c.exec_driver_sql("""
        select * from patch_review where status='approved' order by started_at,id for update
    """).mappings():
        conflict = c.exec_driver_sql(
            f"""
            select exists(select from patch where number=%s or gamemod_id=%s or {START}>=%s)
        """,
            (row["number"], row["gamemod_id"], row["started_at"]),
        ).scalar()
        if not conflict:
            fields = {
                key: row[key]
                for key in (
                    "number",
                    "gamemod_id",
                    "started_at",
                    "url",
                    "description",
                    "app_binary_checksum",
                    "data_checksum",
                )
            }
            fields.update(
                released=row["started_at"].astimezone(UTC).date(),
                published=True,
                auto_publish=False,
            )
            reconcile(c, override=fields, infer=False)
        c.exec_driver_sql(
            "update patch_review set status=%s where id=%s",
            ("conflict" if conflict else "published", row["id"]),
        )


def sync(db):
    with db.begin() as c:
        publish(c)
        changed = detect(c)
    if changed:
        enrich(db)
    deliver(db)
