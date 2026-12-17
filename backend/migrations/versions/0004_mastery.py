"""Backfill observed civilization experience and expose grouped results only."""

import sqlalchemy as sa
from alembic import op

from aoestats.db.mastery import rebuild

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
    op.execute("create schema if not exists published")
    # A player can cross many dates, maps and Elo bands. Count them only after filtering.
    op.execute("""
        create or replace function published.mastery(
            civilization text, release_number int, first_day date, last_day date,
            map_name text, low_elo int, high_elo int, include_mirrors boolean
        ) returns table (
            name text, band int, games int, wins int, players int, margin float8
        ) language sql stable security definer
        set search_path = pg_catalog, pg_temp
        as $$
          with player as (
            select m.civ, case when prior=0 then 0 when prior<5 then 1
                                when prior<10 then 2 else 3 end as bucket,
                   count(*)::float8 as n, count(*) filter(where won)::float8 as w
            from public.mastery_pick m
            where (civilization is null or m.civ=civilization)
              and (release_number is null or m.patch=release_number)
              and (first_day is null or m.day>=first_day)
              and (last_day is null or m.day<=last_day)
              and (map_name is null or m.map=map_name)
              and (low_elo is null or m.elo>low_elo)
              and (high_elo is null or m.elo<=high_elo)
              and (include_mirrors or not m.mirror)
              and (m.patch is null or m.patch in (select number from public.patch where published))
            group by m.civ, 2, m.profile_id
          ), totals as (
            select civ,bucket,sum(n) n,sum(w) w,count(*) k,
                   sum(n*n) nn,sum(w*w) ww,sum(n*w) nw
            from player group by civ,bucket
          )
          select civ,bucket,n::int,w::int,k::int,
                 case when k>1 then 196 * sqrt(greatest(0,ww-2*(w/n)*nw+(w/n)^2*nn)*k/(k-1))/n end
          from totals
        $$
    """)
    op.execute("revoke all on function published.mastery from public")
    if op.get_bind().scalar(sa.text("select game_count from stats_state")):
        rebuild(op.get_bind())


def downgrade():
    op.execute("drop view if exists published.mastery_summary")
    op.drop_table("mastery_summary")
    op.execute("drop function published.mastery")
    op.execute("drop view if exists published.stats_state")
    op.drop_column("stats_state", "mastery_at")
    op.drop_table("mastery_pick")
