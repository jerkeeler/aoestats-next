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
from sqlalchemy.dialects.postgresql import JSONB

meta = sa.MetaData()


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
