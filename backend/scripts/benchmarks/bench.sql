-- Run only in an empty benchmark database. These are disposable synthetic tables.
\set ON_ERROR_STOP on
\timing on
set work_mem='96MB';
set maintenance_work_mem='256MB';
select setseed(0.17);
create unlogged table game as
select i::text id,case when i<=12219850 then 'random_map' else 'team_random_map' end as mode,
1+floor(random()*10)::int patch, (300+random()*6000)::float8 seconds,
round((random()+random()+random())*1400)/2 elo,
'map_'||floor(random()*12)::int map,random()<0.02 mirror,
null::text as event,null::timestamptz as started,
case when i<=12219850 then 2 else 4 end size
from generate_series(1,16942040) i;
alter table game add primary key(id);
create unlogged table seat as select id game,'redux:'||(1+floor(random()*50)::int) civ,
j%2=0 won,j%2 team from game cross join lateral generate_series(1,size) j;
create index on game(mode,patch,elo);
create index on seat(game);
analyze game;
analyze seat;
select count(*) from seat;
