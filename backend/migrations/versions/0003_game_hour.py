"""Backfill hourly game starts from already published batches."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.create_table(
        "game_hour",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("hour", sa.Integer(), nullable=False),
        sa.Column("patch", sa.Integer()),
        sa.Column("games", sa.BigInteger(), nullable=False),
        sa.Column("ranked", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("day", "hour", "patch", postgresql_nulls_not_distinct=True),
        if_not_exists=True,
    )
    op.execute("delete from game_hour")
    op.execute("""insert into game_hour(day,hour,patch,games,ranked)
        select (started at time zone 'UTC')::date,extract(hour from started at time zone 'UTC'),
               patch,count(*),count(*) filter(where size>1 and seconds between 300 and 10800)
        from game g where started is not null and event is null
          and mode not in ('tournament','unclassified','custom')
          and not exists(select from pending_game p where p.id=g.id)
        group by 1,2,3""")


def downgrade():
    if op.get_bind().scalar(sa.text("select current_schema()")) == "public":
        op.execute("drop view if exists published.game_hour")
    op.drop_table("game_hour")
