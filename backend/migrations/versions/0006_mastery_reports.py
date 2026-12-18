"""Group outcomes by prior games and backfill the full observed history."""

import sqlalchemy as sa
from alembic import op

from aoestats.db.mastery import rebuild

revision = "0006"
down_revision = "0005"


def upgrade():
    op.add_column(
        "mastery_pick", sa.Column("specialist", sa.Boolean()), if_not_exists=True
    )
    op.add_column(
        "mastery_summary", sa.Column("gap_margin", sa.Float()), if_not_exists=True
    )
    # Earlier drafts cached results with a different function signature.
    op.execute("delete from mastery_summary")
    for field in ("classified", "classified_players", "specialists"):
        op.add_column(
            "mastery_summary",
            sa.Column(field, sa.Integer(), nullable=False),
            if_not_exists=True,
        )
    op.execute("create schema if not exists published")
    op.execute("drop function if exists published.mastery")
    # A player can cross many dates, maps and Elo bands. Count them only after filtering.
    op.execute("""
        create or replace function published.mastery(
            civilization text, release_number int, first_day date, last_day date,
            map_name text, low_elo int, high_elo int, include_mirrors boolean
        ) returns table (
            name text, band int, games int, wins int, players int, margin float8,
            gap_margin float8, classified int, classified_players int, specialists int
        ) language sql stable security definer
        set search_path = pg_catalog, pg_temp
        as $$
          with player as (
            select m.civ, m.profile_id, width_bucket(prior::int, array[1,21,51]) as bucket,
                   count(*)::float8 as n, count(*) filter(where won)::float8 as w,
                   count(m.specialist) known, count(*) filter(where m.specialist) focused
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
            group by m.civ, m.profile_id, 3
          ), residual as (
            select *, (w-n*sum(w) over band/sum(n) over band)/sum(n) over band as r
            from player window band as (partition by civ,bucket)
          ), paired as (
            -- A shared player contributes covariance and counts once in the union.
            select *, max(r) filter(where bucket=0) over person as first_r,
                   min(bucket) filter(where known>0) over person as first_known
            from residual window person as (partition by civ,profile_id)
          ), totals as (
            select civ,bucket,sum(n) n,sum(w) w,count(*) k,sum(r*r) variance,
                   coalesce(sum(r*first_r),0) covariance,count(first_r) shared,
                   sum(known) known,sum(focused) focused,count(*) filter(where bucket=first_known) people
            from paired group by civ,bucket
          ), estimates as (
            select *, variance + max(variance) filter(where bucket=0) over civs - 2*covariance gap_variance,
                   k + max(k) filter(where bucket=0) over civs - shared combined,
                   sum(known) over civs eligible, sum(people) over civs eligible_players,
                   sum(focused) over civs specialist_picks
            from totals window civs as (partition by civ)
          )
          select civ,bucket,n::int,w::int,k::int,
                 case when k>1 then 196*sqrt(variance*k/(k-1)) end,
                 case when bucket in (1,2) and combined>1
                      then 196*sqrt(greatest(0,gap_variance)*combined/(combined-1)) end,
                 eligible::int,eligible_players::int,specialist_picks::int
          from estimates
        $$
    """)
    op.execute("revoke all on function published.mastery from public")
    if op.get_bind().scalar(sa.text("select game_count from stats_state")):
        rebuild(op.get_bind(), windows=False)


def downgrade():
    op.execute("drop view if exists published.mastery_summary")
    op.execute("drop function published.mastery")
    op.execute("delete from mastery_summary")
    op.execute("delete from mastery_pick")
    op.execute("update stats_state set mastery_at = null")
    for field in ("specialists", "classified_players", "classified", "gap_margin"):
        op.drop_column("mastery_summary", field)
    op.drop_column("mastery_pick", "specialist")
