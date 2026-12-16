"""Create the patch-era schema or adopt an unversioned installation."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    existing = {
        name: {column["name"] for column in columns}
        for (_, name), columns in sa.inspect(connection).get_multi_columns().items()
    }

    # Older installs added these fields incrementally. Reuse the frozen
    # definitions below for both CREATE TABLE and the missing columns.
    additions = {
        "patch": {
            "url",
            "description",
            "started_at",
            "gamemod_id",
            "app_binary_checksum",
            "data_checksum",
            "auto_publish",
        },
        "game": {"gamemod_id", "patch_locked", "replay_enhanced", "source_fields"},
        "seat": {"profile_id", "replay_summary", "source_fields"},
        "elo_stats": {"duration_sum"},
        "stats_state": {"game_count", "updated_at", "ranked_modes"},
    }

    def table(name, *elements):
        if name not in existing:
            op.create_table(name, *elements)
            return
        for column in elements:
            if not isinstance(column, sa.Column) or column.name in existing[name]:
                continue
            if column.name not in additions.get(name, set()):
                raise RuntimeError(f"Unexpected schema: missing {name}.{column.name}")
            op.add_column(name, column)

    if "version" in existing.get("news", set()):
        op.drop_column("news", "version")

    table(
        "catalog",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    table(
        "elo_stats",
        sa.Column("mode", sa.Text(), nullable=True),
        sa.Column("patch", sa.Integer(), nullable=True),
        sa.Column("mirror", sa.Boolean(), nullable=True),
        sa.Column("elo", sa.Integer(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=True),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("games", sa.BigInteger(), nullable=True),
        sa.Column("picks", sa.BigInteger(), nullable=True),
        sa.Column("wins", sa.BigInteger(), nullable=True),
        sa.Column("duration_sum", sa.Float(), nullable=True),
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
    table(
        "event",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("starts", sa.Date(), nullable=True),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("prize", sa.Float(), nullable=True),
        sa.Column("published", sa.Boolean(), nullable=True),
        sa.Column("main", sa.Boolean(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    table(
        "imported_pair",
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("manifest", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "imported",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("fingerprint"),
    )
    table(
        "inbox",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("problem", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    table(
        "live_match",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("match_type", sa.Integer(), nullable=False),
        sa.Column("profiles", sa.ARRAY(sa.BigInteger()), nullable=False),
        sa.Column(
            "first_seen",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("missing_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("state", sa.Text(), server_default="live", nullable=False),
        sa.Column("due", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease", sa.UUID(), nullable=True),
        sa.Column(
            "attempts", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("problem", sa.Text(), nullable=True),
        sa.Column("stored_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "state in ('live','pending','done','ignored','failed')",
            name="live_match_state_check",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "live_active",
        "live_match",
        ["id"],
        if_not_exists=True,
        postgresql_where=sa.text("state='live'"),
    )
    op.create_index(
        "live_due",
        "live_match",
        ["due", "id"],
        if_not_exists=True,
        postgresql_where=sa.text("state='pending'"),
    )
    op.create_index(
        "live_terminal",
        "live_match",
        ["missing_at"],
        if_not_exists=True,
        postgresql_where=sa.text("state in ('done','ignored','failed')"),
    )
    table(
        "live_scan",
        sa.Column(
            "singleton", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ranked_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("singleton", name="live_scan_singleton_check"),
        sa.PrimaryKeyConstraint("singleton"),
    )
    table(
        "matchup_stats",
        sa.Column("mode", sa.Text(), nullable=True),
        sa.Column("patch", sa.Integer(), nullable=True),
        sa.Column("mirror", sa.Boolean(), nullable=True),
        sa.Column("elo", sa.Integer(), nullable=True),
        sa.Column("civ", sa.Text(), nullable=True),
        sa.Column("opponent", sa.Text(), nullable=True),
        sa.Column("pairs", sa.BigInteger(), nullable=True),
        sa.Column("wins", sa.BigInteger(), nullable=True),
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
    table(
        "news",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("released", sa.Date(), nullable=True),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    table(
        "patch",
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("released", sa.Date(), nullable=True),
        sa.Column("published", sa.Boolean(), nullable=True),
        sa.Column("url", sa.Text(), server_default="", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("gamemod_id", sa.Integer(), nullable=True),
        sa.Column("app_binary_checksum", sa.BigInteger(), nullable=True),
        sa.Column("data_checksum", sa.BigInteger(), nullable=True),
        sa.Column(
            "auto_publish",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("number"),
    )
    op.create_index(
        "patch_mod",
        "patch",
        ["gamemod_id"],
        unique=True,
        if_not_exists=True,
        postgresql_where=sa.text("gamemod_id is not null"),
    )
    table(
        "patch_suggestion",
        sa.Column(
            "singleton", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.CheckConstraint("singleton", name="patch_suggestion_singleton_check"),
        sa.PrimaryKeyConstraint("singleton"),
    )
    table(
        "pending_game",
        sa.Column("id", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    table(
        "poll_cursor",
        sa.Column("ladder", sa.Integer(), nullable=False),
        sa.Column("profile", sa.BigInteger(), nullable=False),
        sa.Column("changed", sa.BigInteger(), nullable=True),
        sa.Column(
            "checked",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("ladder", "profile"),
    )
    table(
        "poll_page",
        sa.Column("ladder", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("start_at", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("ladder"),
    )
    table(
        "ranked_block",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("patch", sa.Integer(), nullable=True),
        sa.Column("maps", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("civs", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ranked_block_filter", "ranked_block", ["mode", "patch"], if_not_exists=True
    )
    table(
        "stats_state",
        sa.Column(
            "singleton", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "version",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=True,
        ),
        sa.Column("game_count", sa.BigInteger(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ranked_modes", sa.ARRAY(sa.Text()), nullable=True),
        sa.CheckConstraint("singleton", name="stats_state_singleton_check"),
        sa.PrimaryKeyConstraint("singleton"),
    )
    table(
        "users",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("steam_id", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_login",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("steam_id ~ '^[0-9]{17}$'", name="users_steam_id_check"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("steam_id"),
    )
    table(
        "admin_session",
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("nonce_hash", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
        sa.UniqueConstraint("nonce_hash"),
    )
    table(
        "draft",
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("civs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("maps", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["event"],
            ["event.id"],
        ),
        sa.PrimaryKeyConstraint("event", "stage"),
    )
    table(
        "game",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("patch", sa.Integer(), nullable=True),
        sa.Column("gamemod_id", sa.Integer(), nullable=True),
        sa.Column(
            "patch_locked",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("started", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seconds", sa.Float(), nullable=True),
        sa.Column("elo", sa.Float(), nullable=True),
        sa.Column("map", sa.Text(), nullable=True),
        sa.Column("mirror", sa.Boolean(), nullable=True),
        sa.Column("size", sa.Integer(), nullable=True),
        sa.Column("event", sa.Text(), nullable=True),
        sa.Column("stage", sa.Text(), nullable=True),
        sa.Column("series", sa.Text(), nullable=True),
        sa.Column("replay_enhanced", sa.Boolean(), nullable=True),
        sa.Column(
            "source_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.ForeignKeyConstraint(
            ["event"],
            ["event.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("event_filter", "game", ["event", "stage"], if_not_exists=True)
    op.create_index(
        "game_mod_start",
        "game",
        ["gamemod_id", "started"],
        if_not_exists=True,
        postgresql_where=sa.text("gamemod_id is not null"),
    )
    op.create_index("rank_filter", "game", ["mode", "patch", "elo"], if_not_exists=True)
    table(
        "patch_edit",
        sa.Column("original_number", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("revision", sa.Text(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gamemod_id", sa.Integer(), nullable=True),
        sa.Column("app_binary_checksum", sa.BigInteger(), nullable=True),
        sa.Column("data_checksum", sa.BigInteger(), nullable=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), nullable=False),
        sa.Column(
            "conflict", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("original_number"),
    )
    table(
        "patch_review",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("gamemod_id", sa.Integer(), nullable=True),
        sa.Column("match_id", sa.BigInteger(), nullable=True),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("app_binary_checksum", sa.BigInteger(), nullable=True),
        sa.Column("data_checksum", sa.BigInteger(), nullable=True),
        sa.Column("number", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discord_message_id", sa.Text(), nullable=True),
        sa.Column("discord_status", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status <> 'approved' or (number is not null and started_at is not null and url is not null and reviewed_by is not null)",
            name="patch_review_check",
        ),
        sa.CheckConstraint(
            "status in ('pending','approved','published','dismissed','conflict')",
            name="patch_review_status_check",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gamemod_id"),
    )
    op.create_index(
        "queued_patch",
        "patch_review",
        ["number"],
        unique=True,
        if_not_exists=True,
        postgresql_where=sa.text("status='approved'"),
    )
    table(
        "seat",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("game", sa.Text(), nullable=True),
        sa.Column("civ", sa.Text(), nullable=False),
        sa.Column("team", sa.Integer(), nullable=True),
        sa.Column("won", sa.Boolean(), nullable=True),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("profile_id", sa.BigInteger(), nullable=True),
        sa.Column("replay_summary", sa.Text(), nullable=True),
        sa.Column(
            "source_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("participant", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["game"],
            ["game.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_seat_civ"), "seat", ["civ"], if_not_exists=True)
    op.create_index(op.f("ix_seat_game"), "seat", ["game"], if_not_exists=True)

    if (
        "game" in existing
        and "patch_locked" not in existing["game"]
        and connection.scalar(sa.text("select to_regclass('legacy.web_match')"))
    ):
        op.execute(
            """update game g set patch_locked=true from legacy.web_match m
            where g.id='r:'||m.game_id and m.patch_id is not null and g.patch is not null"""
        )
        op.execute("""update patch p set url=coalesce(to_jsonb(m)->>'url',''),
            description=coalesce(to_jsonb(m)->>'description','')
            from legacy.web_patch m where p.number=m.number""")

    # A null count asks bootstrap to rebuild incomplete rollups from game and seat.
    if "matchup_stats" not in existing or "duration_sum" not in existing.get(
        "elo_stats", set()
    ):
        op.execute("update stats_state set game_count=null")


def downgrade():
    raise RuntimeError(
        "Cannot drop the baseline: it may contain pre-existing match history"
    )
