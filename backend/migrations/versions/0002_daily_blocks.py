"""Split ranked blocks by UTC start day without publishing pending games."""

import sqlalchemy as sa
from alembic import op

from aoestats.db.ranked import refresh_modes, write_blocks

revision = "0002"
down_revision = "0001"


def upgrade():
    connection = op.get_bind()
    # Development databases may already have the pre-Alembic daily layout.
    inspector = sa.inspect(connection)
    daily = any(c["name"] == "day" for c in inspector.get_columns("ranked_block"))
    marked = any(
        c["name"] == "ranked_days" for c in inspector.get_columns("stats_state")
    )
    if not daily or not marked:
        op.add_column(
            "ranked_block", sa.Column("day", sa.Integer()), if_not_exists=True
        )
        op.execute("delete from ranked_block")
        if connection.scalar(sa.text("select game_count from stats_state")):
            write_blocks(
                connection, "not exists(select from pending_game p where p.id=g.id)"
            )
        refresh_modes(connection)
    op.create_index(
        "ranked_block_day", "ranked_block", ["mode", "day"], if_not_exists=True
    )
    op.add_column(
        "stats_state",
        sa.Column(
            "ranked_days", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        if_not_exists=True,
    )


def downgrade():
    # Bootstrap recreates the previous projections and grants on rollback.
    if op.get_bind().scalar(sa.text("select current_schema()")) == "public":
        op.execute("drop view if exists published.ranked_block, published.stats_state")
    op.drop_index("ranked_block_day", table_name="ranked_block")
    op.drop_column("ranked_block", "day")
    op.drop_column("stats_state", "ranked_days")
