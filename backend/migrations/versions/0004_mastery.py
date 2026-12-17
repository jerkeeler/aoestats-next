"""Store private civilization experience and grouped reports."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table(
        "mastery_summary",
        sa.Column("patch", sa.Integer()),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("band", sa.Integer(), nullable=False),
        sa.Column("games", sa.Integer(), nullable=False),
        sa.Column("wins", sa.Integer(), nullable=False),
        sa.Column("players", sa.Integer(), nullable=False),
        sa.Column("margin", sa.Float()),
        if_not_exists=True,
    )
    op.create_table(
        "mastery_pick",
        sa.Column("civ", sa.Text(), nullable=False),
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("patch", sa.Integer()),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("map", sa.Text()),
        sa.Column("elo", sa.Integer()),
        sa.Column("mirror", sa.Boolean()),
        sa.Column("won", sa.Boolean(), nullable=False),
        sa.Column("prior", sa.SmallInteger(), nullable=False),
        if_not_exists=True,
    )
    op.create_index("mastery_civ", "mastery_pick", ["civ"], if_not_exists=True)
    op.create_index("mastery_patch", "mastery_pick", ["patch"], if_not_exists=True)
    op.add_column(
        "stats_state",
        sa.Column("mastery_at", sa.DateTime(timezone=True)),
        if_not_exists=True,
    )


def downgrade():
    op.execute("drop view if exists published.mastery_summary")
    op.drop_table("mastery_summary")
    op.execute("drop view if exists published.stats_state")
    op.drop_column("stats_state", "mastery_at")
    op.drop_table("mastery_pick")
