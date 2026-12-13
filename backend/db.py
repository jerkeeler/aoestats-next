import json
import os
import tomllib
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    Date,
    Float,
    ForeignKey,
    Integer,
    Table,
    Text,
)
from sqlalchemy import Column as C
from sqlalchemy.dialects.postgresql import JSONB, insert

root = Path(__file__).parent
meta = sa.MetaData()


def engine():
    url = sa.engine.make_url(os.environ["DATABASE_URL"])
    return sa.create_engine(url.set(drivername="postgresql+psycopg"))


def key():
    return C("id", Text, primary_key=True)


catalog = Table("catalog", meta, key(), C("slug", Text, nullable=False))
patch = Table(
    "patch",
    meta,
    C("number", Integer, primary_key=True),
    C("released", Date),
    C("published", Boolean),
    C("url", Text, nullable=False, server_default=""),
    C("description", Text, nullable=False, server_default=""),
    C("started_at", sa.DateTime(timezone=True)),
    C("gamemod_id", Integer),
    C("app_binary_checksum", sa.BigInteger),
    C("data_checksum", sa.BigInteger),
    C("auto_publish", Boolean, nullable=False, server_default=sa.false()),
)
event = Table(
    "event",
    meta,
    key(),
    C("name", Text),
    C("starts", Date),
    C("location", Text),
    C("prize", Float),
    C("published", Boolean),
    C("main", Boolean),
)
draft = Table(
    "draft",
    meta,
    C("event", ForeignKey("event.id"), primary_key=True),
    C("stage", Text, primary_key=True),
    C("civs", JSONB),
    C("maps", JSONB),
)
game = Table(
    "game",
    meta,
    key(),
    C("mode", Text, nullable=False),
    C("patch", Integer),
    C("gamemod_id", Integer),
    C("patch_locked", Boolean, nullable=False, server_default=sa.false()),
    C("started", sa.DateTime(timezone=True)),
    C("seconds", Float),
    C("elo", Float),
    C("map", Text),
    C("mirror", Boolean),
    C("size", Integer),
    C("event", ForeignKey("event.id")),
    C("stage", Text),
    C("series", Text),
    C("replay_enhanced", Boolean),
    C("source_fields", JSONB),
    sa.Index("rank_filter", "mode", "patch", "elo"),
    sa.Index("event_filter", "event", "stage"),
)
seat = Table(
    "seat",
    meta,
    C("id", sa.BigInteger, primary_key=True),
    C("game", ForeignKey("game.id"), index=True),
    C("civ", Text, nullable=False, index=True),
    C("team", Integer),
    C("won", Boolean),
    C("rating", Integer),
    C("profile_id", sa.BigInteger),
    C("replay_summary", Text),
    C("source_fields", JSONB),
    C("participant", Text),
)
raw = Table("inbox", meta, key(), C("payload", JSONB), C("problem", Text))
news = Table(
    "news",
    meta,
    C("id", sa.BigInteger, primary_key=True),
    C("version", Text),
    C("released", Date),
    C("changes", JSONB),
)
configs = [
    tomllib.loads(p.read_text())
    for p in sorted((root / "confs_by_date").glob("*.toml"))
]


def namespace(conf):
    return "age2-" + str(conf.get("effective_start", "original")) + ":"


def init(c):
    from summary import setup

    meta.create_all(c)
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
        c.exec_driver_sql("""update game g set patch_locked=true from legacy.web_match m
          where g.id='r:'||m.game_id and m.patch_id is not null and g.patch is not null""")
        c.exec_driver_sql("""update patch p set url=coalesce(to_jsonb(m)->>'url',''),
          description=coalesce(to_jsonb(m)->>'description','')
          from legacy.web_patch m where p.number=m.number""")
    setup(c)
    c.exec_driver_sql((root / "live.sql").read_text())
    labels = {
        "redux:" + k: v for k, v in json.loads((root / "civ.json").read_text()).items()
    }
    for conf in configs:
        labels.update(
            {namespace(conf) + str(i): name for name, i in conf["civs"].items()}
        )
    labels.update(json.loads((root / "aliases.json").read_text()))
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
