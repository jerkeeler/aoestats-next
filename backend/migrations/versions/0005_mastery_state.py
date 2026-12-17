"""Track mastery snapshot freshness separately from live rankings."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.add_column(
        "stats_state",
        sa.Column("mastery_at", sa.DateTime(timezone=True)),
        if_not_exists=True,
    )


def downgrade():
    op.execute("drop view if exists published.stats_state")
    op.drop_column("stats_state", "mastery_at")
