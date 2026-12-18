"""SQLAlchemy Core metadata for the persistent application tables."""

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    Table,
    Text,
)
from sqlalchemy import Column as C
from sqlalchemy.dialects.postgresql import JSONB

meta = sa.MetaData()
timestamp = sa.DateTime(timezone=True)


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
    C("started_at", timestamp),
    C("gamemod_id", Integer),
    C("app_binary_checksum", BigInteger),
    C("data_checksum", BigInteger),
    C("auto_publish", Boolean, nullable=False, server_default=sa.false()),
    Index(
        "patch_mod",
        "gamemod_id",
        unique=True,
        postgresql_where=sa.text("gamemod_id is not null"),
    ),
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
    C("started", timestamp),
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
    Index("rank_filter", "mode", "patch", "elo"),
    Index("event_filter", "event", "stage"),
    Index(
        "game_mod_start",
        "gamemod_id",
        "started",
        postgresql_where=sa.text("gamemod_id is not null"),
    ),
)
seat = Table(
    "seat",
    meta,
    C("id", BigInteger, primary_key=True),
    C("game", ForeignKey("game.id"), index=True),
    C("civ", Text, nullable=False, index=True),
    C("team", Integer),
    C("won", Boolean),
    C("rating", Integer),
    C("profile_id", BigInteger),
    C("replay_summary", Text),
    C("source_fields", JSONB),
    C("participant", Text),
)
raw = Table("inbox", meta, key(), C("payload", JSONB), C("problem", Text))
news = Table(
    "news",
    meta,
    C("id", BigInteger, primary_key=True),
    C("released", Date),
    C("changes", JSONB),
)
imported_pair = Table(
    "imported_pair",
    meta,
    C("fingerprint", Text, primary_key=True),
    C("manifest", JSONB),
    C("imported", timestamp, server_default=sa.func.now()),
)

# Rollup inserts rely on the column order in both summary tables.
elo_stats = Table(
    "elo_stats",
    meta,
    C("mode", Text),
    C("patch", Integer),
    C("mirror", Boolean),
    C("elo", Integer),
    C("kind", Text),
    C("name", Text),
    C("games", BigInteger),
    C("picks", BigInteger),
    C("wins", BigInteger),
    C("duration_sum", Float),
    sa.UniqueConstraint(
        "mode",
        "patch",
        "kind",
        "mirror",
        "elo",
        "name",
        postgresql_nulls_not_distinct=True,
    ),
)
matchup_stats = Table(
    "matchup_stats",
    meta,
    C("mode", Text),
    C("patch", Integer),
    C("mirror", Boolean),
    C("elo", Integer),
    C("civ", Text),
    C("opponent", Text),
    C("pairs", BigInteger),
    C("wins", BigInteger),
    sa.UniqueConstraint(
        "mode",
        "patch",
        "mirror",
        "elo",
        "civ",
        "opponent",
        postgresql_nulls_not_distinct=True,
    ),
)
stats_state = Table(
    "stats_state",
    meta,
    C("singleton", Boolean, primary_key=True, server_default=sa.true()),
    C("version", sa.UUID, server_default=sa.func.gen_random_uuid()),
    C("game_count", BigInteger),
    C("updated_at", timestamp),
    C("ranked_modes", sa.ARRAY(Text)),
    C("ranked_days", Boolean, nullable=False, server_default=sa.true()),
    C("mastery_at", timestamp),
    CheckConstraint("singleton", name="stats_state_singleton_check"),
)
pending_game = Table("pending_game", meta, key())
mastery_summary = Table(
    "mastery_summary",
    meta,
    C("patch", Integer),
    C("name", Text, nullable=False),
    C("band", Integer, nullable=False),
    C("games", Integer, nullable=False),
    C("wins", Integer, nullable=False),
    C("players", Integer, nullable=False),
    C("margin", Float),
    C("gap_margin", Float),
    C("classified", Integer, nullable=False),
    C("classified_players", Integer, nullable=False),
    C("specialists", Integer, nullable=False),
    C("first_day", Date),
    C("last_day", Date),
)
mastery_pick = Table(
    "mastery_pick",
    meta,
    C("civ", Text, nullable=False),
    C("profile_id", BigInteger, nullable=False),
    C("patch", Integer),
    C("day", Date, nullable=False),
    C("map", Text),
    C("elo", Integer),
    C("mirror", Boolean),
    C("won", Boolean, nullable=False),
    C("prior", sa.SmallInteger, nullable=False),
    C("specialist", Boolean),
    Index("mastery_civ", "civ"),
    Index("mastery_patch", "patch"),
)
game_hour = Table(
    "game_hour",
    meta,
    C("day", Date, nullable=False),
    C("hour", Integer, nullable=False),
    C("patch", Integer),
    C("games", BigInteger, nullable=False),
    C("ranked", BigInteger, nullable=False),
    sa.UniqueConstraint("day", "hour", "patch", postgresql_nulls_not_distinct=True),
)
ranked_block = Table(
    "ranked_block",
    meta,
    C("id", sa.UUID, primary_key=True, server_default=sa.func.gen_random_uuid()),
    C("mode", Text, nullable=False),
    C("patch", Integer),
    C("maps", sa.ARRAY(Text), nullable=False),
    C("civs", sa.ARRAY(Text), nullable=False),
    C("data", sa.LargeBinary, nullable=False),
    C("day", Integer),
    Index("ranked_block_filter", "mode", "patch"),
    Index("ranked_block_day", "mode", "day"),
)

# Owner sessions and the patch review queue.
users = Table(
    "users",
    meta,
    C("id", Integer, sa.Identity(always=True), primary_key=True),
    C("steam_id", Text, nullable=False, unique=True),
    C("created_at", timestamp, nullable=False, server_default=sa.func.now()),
    C("last_login", timestamp, nullable=False, server_default=sa.func.now()),
    CheckConstraint("steam_id ~ '^[0-9]{17}$'", name="users_steam_id_check"),
)
admin_session = Table(
    "admin_session",
    meta,
    C("token_hash", Text, primary_key=True),
    C("nonce_hash", Text, nullable=False, unique=True),
    C("user_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    C("expires_at", timestamp, nullable=False),
)
patch_suggestion = Table(
    "patch_suggestion",
    meta,
    C("singleton", Boolean, primary_key=True, server_default=sa.true()),
    C("number", Integer, nullable=False),
    C("started_at", timestamp, nullable=False),
    C("url", Text, nullable=False),
    C("description", Text, nullable=False),
    CheckConstraint("singleton", name="patch_suggestion_singleton_check"),
)
patch_review = Table(
    "patch_review",
    meta,
    C("id", Integer, sa.Identity(always=True), primary_key=True),
    C("gamemod_id", Integer, unique=True),
    C("match_id", BigInteger),
    C("first_seen", timestamp),
    C("app_binary_checksum", BigInteger),
    C("data_checksum", BigInteger),
    C("number", Integer),
    C("started_at", timestamp),
    C("url", Text),
    C("description", Text),
    C("status", Text, nullable=False, server_default="pending"),
    C("reviewed_by", ForeignKey("users.id")),
    C("reviewed_at", timestamp),
    C("discord_message_id", Text),
    C("discord_status", Text),
    CheckConstraint(
        "status in ('pending','approved','published','dismissed','conflict')",
        name="patch_review_status_check",
    ),
    CheckConstraint(
        "status <> 'approved' or (number is not null and started_at is not null "
        "and url is not null and reviewed_by is not null)",
        name="patch_review_check",
    ),
    Index(
        "queued_patch",
        "number",
        unique=True,
        postgresql_where=sa.text("status='approved'"),
    ),
)
patch_edit = Table(
    "patch_edit",
    meta,
    C("original_number", Integer, primary_key=True, autoincrement=False),
    C("revision", Text, nullable=False),
    C("number", Integer, nullable=False),
    C("started_at", timestamp, nullable=False),
    C("gamemod_id", Integer),
    C("app_binary_checksum", BigInteger),
    C("data_checksum", BigInteger),
    C("url", Text, nullable=False),
    C("description", Text, nullable=False),
    C("published", Boolean, nullable=False),
    C("reviewed_by", ForeignKey("users.id"), nullable=False),
    C("conflict", Boolean, nullable=False, server_default=sa.false()),
)

# The snapshot and the delivery queue change in the same transaction.
live_scan = Table(
    "live_scan",
    meta,
    C("singleton", Boolean, primary_key=True, server_default=sa.true()),
    C("scanned_at", timestamp, nullable=False),
    C("ranked_count", Integer, nullable=False),
    CheckConstraint("singleton", name="live_scan_singleton_check"),
)
live_match = Table(
    "live_match",
    meta,
    C("id", BigInteger, primary_key=True, autoincrement=False),
    C("match_type", Integer, nullable=False),
    C("profiles", sa.ARRAY(BigInteger), nullable=False),
    C("first_seen", timestamp, nullable=False, server_default=sa.func.now()),
    C("last_seen", timestamp),
    C("missing_at", timestamp),
    C("state", Text, nullable=False, server_default="live"),
    C("due", timestamp),
    C("lease", sa.UUID),
    C("attempts", Integer, nullable=False, server_default=sa.text("0")),
    C("problem", Text),
    C("stored_at", timestamp),
    CheckConstraint(
        "state in ('live','pending','done','ignored','failed')",
        name="live_match_state_check",
    ),
    Index("live_due", "due", "id", postgresql_where=sa.text("state='pending'")),
    Index("live_active", "id", postgresql_where=sa.text("state='live'")),
    Index(
        "live_terminal",
        "missing_at",
        postgresql_where=sa.text("state in ('done','ignored','failed')"),
    ),
)
poll_cursor = Table(
    "poll_cursor",
    meta,
    C("ladder", Integer, primary_key=True),
    C("profile", BigInteger, primary_key=True),
    C("changed", BigInteger),
    C("checked", timestamp, server_default=sa.func.now()),
)
poll_page = Table(
    "poll_page",
    meta,
    C("ladder", Integer, primary_key=True, autoincrement=False),
    C("start_at", Integer),
)
