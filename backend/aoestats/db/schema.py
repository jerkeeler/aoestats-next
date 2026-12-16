from pathlib import Path

from sqlalchemy.dialects.postgresql import insert

from aoestats.db import ranked
from aoestats.db.connection import engine
from aoestats.db.models import catalog, meta
from aoestats.db.summary import setup
from aoestats.matches.catalog import catalog_labels


def init(c):
    meta.create_all(c)
    c.exec_driver_sql("alter table news drop column if exists version")
    upgrading_legacy = c.exec_driver_sql("""select
      to_regclass('legacy.web_match') is not null and not exists(
        select from pg_attribute where attrelid='game'::regclass
        and attname='patch_locked' and not attisdropped)""").scalar()
    for table, col in [
        ("patch", "url text not null default ''"),
        ("patch", "description text not null default ''"),
        ("patch", "started_at timestamptz"),
        ("patch", "gamemod_id integer"),
        ("patch", "app_binary_checksum bigint"),
        ("patch", "data_checksum bigint"),
        ("patch", "auto_publish boolean not null default false"),
        ("game", "gamemod_id integer"),
        ("game", "patch_locked boolean not null default false"),
        ("seat", "profile_id bigint"),
        ("seat", "replay_summary text"),
        ("game", "replay_enhanced boolean"),
        ("game", "source_fields jsonb"),
        ("seat", "source_fields jsonb"),
    ]:
        c.exec_driver_sql(f"alter table {table} add column if not exists {col}")
    c.exec_driver_sql(
        "create unique index if not exists patch_mod on patch(gamemod_id) where gamemod_id is not null"
    )
    c.exec_driver_sql(
        "create index if not exists game_mod_start on game(gamemod_id,started) where gamemod_id is not null"
    )
    if upgrading_legacy:
        c.exec_driver_sql(
            """update game g set patch_locked=true from legacy.web_match m
          where g.id='r:'||m.game_id and m.patch_id is not null and g.patch is not null"""
        )
        c.exec_driver_sql("""update patch p set url=coalesce(to_jsonb(m)->>'url',''),
          description=coalesce(to_jsonb(m)->>'description','')
          from legacy.web_patch m where p.number=m.number""")
    setup(c)
    ranked.install(c)
    c.exec_driver_sql((Path(__file__).with_name("admin.sql")).read_text())
    c.exec_driver_sql((Path(__file__).with_name("live.sql")).read_text())
    labels = catalog_labels()
    stmt = insert(catalog)
    c.execute(
        stmt.on_conflict_do_update(
            index_elements=["id"], set_={"slug": stmt.excluded.slug}
        ),
        [{"id": k, "slug": v} for k, v in labels.items()],
    )

    c.exec_driver_sql("update stats_state set version=gen_random_uuid()")


if __name__ == "__main__":
    with engine().begin() as c:
        init(c)
