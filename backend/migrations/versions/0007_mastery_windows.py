"""Store mastery reports for the default dates beside the patch reports."""

import sqlalchemy as sa
from alembic import op

from aoestats.db.mastery import summarize

revision = "0007"
down_revision = "0006"


def upgrade():
    for field in ("first_day", "last_day"):
        op.add_column(
            "mastery_summary", sa.Column(field, sa.Date()), if_not_exists=True
        )
    # The pick snapshot is current. Only the grouped reports need the new dates.
    if op.get_bind().scalar(sa.text("select mastery_at from stats_state")):
        op.execute("select pg_advisory_xact_lock(491726)")
        summarize(op.get_bind())


def downgrade():
    op.execute("drop view if exists published.mastery_summary")
    # Earlier readers select reports by patch alone.
    op.execute("delete from mastery_summary where first_day is not null")
    for field in ("last_day", "first_day"):
        op.drop_column("mastery_summary", field)
