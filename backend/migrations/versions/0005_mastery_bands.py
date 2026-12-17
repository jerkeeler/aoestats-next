"""Group outcomes by prior games and backfill the full observed history."""

import sqlalchemy as sa
from alembic import op

from aoestats.db.mastery import rebuild

revision = "0005"
down_revision = "0004"


def upgrade():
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
            select m.civ, width_bucket(prior::int, array[1,21,51]) as bucket,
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
    op.execute("drop function published.mastery")
    op.execute("delete from mastery_summary")
    op.execute("delete from mastery_pick")
    op.execute("update stats_state set mastery_at = null")
