-- Each input game belongs to one Elo cell. For integer endpoints,
-- low < elo <= high is equivalent to low < ceil(elo) <= high.
select g.mode, g.patch, g.mirror, ceil(g.elo)::integer as elo,
       'civs'::text as kind, s.civ as name, count(distinct g.id) as games,
       count(*) as picks, count(*) filter (where s.won) as wins, sum(g.seconds) as duration_sum
from eligible g join seat s on s.game=g.id
group by 1,2,3,4,6
union all
select g.mode, g.patch, g.mirror, ceil(g.elo)::integer,
       'maps', g.map, count(*), sum(g.size), sum(g.size/2), sum(g.seconds)
from eligible g
group by 1,2,3,4,6
