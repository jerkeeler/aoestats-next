-- This database belongs to one application. Remove legacy grants, including
-- column-level privileges left by previous releases of the combined web role.
revoke create on schema public from public;
revoke all on schema public from aoestats_web, aoestats_admin, aoestats_worker;
revoke all on all tables in schema public from public, aoestats_web, aoestats_admin, aoestats_worker;
revoke all on all sequences in schema public from public, aoestats_web, aoestats_admin, aoestats_worker;
grant usage on schema public to aoestats_admin, aoestats_worker;

-- A public connection resolves existing unqualified queries to read-only views.
-- Explicit projections prevent future columns entering the web contract.
create schema if not exists published;
revoke all on schema published from public, aoestats_web, aoestats_admin, aoestats_worker;
revoke all on all tables in schema published from public, aoestats_web, aoestats_admin, aoestats_worker;
alter role aoestats_web set search_path=published;
alter role aoestats_web set default_transaction_read_only=on;
grant usage on schema published to aoestats_web;

create or replace view published.catalog as
    select id,slug from public.catalog;
create or replace view published.stats_state as
    select version,game_count,updated_at,ranked_modes,ranked_days,mastery_at from public.stats_state;
create or replace view published.news with (security_barrier=true) as
    select id,released,jsonb_strip_nulls(jsonb_build_object(
        'markdown',changes->'markdown','changes',changes->'changes')) as changes
    from public.news where released <= (now() at time zone 'UTC')::date;
create or replace view published.patch with (security_barrier=true) as
    select number,released,published,url,description from public.patch where published;
grant usage on schema published to aoestats_worker;
grant execute on function published.mastery to aoestats_web, aoestats_worker;
create or replace view published.mastery_summary with (security_barrier=true) as
    select patch,name,band,games,wins,players,margin,
           gap_margin,classified,classified_players,specialists,first_day,last_day
    from public.mastery_summary
    where patch is null or patch in (select number from published.patch);
grant select on published.mastery_summary to aoestats_web;
create or replace view published.event with (security_barrier=true) as
    select id,name,starts,location,prize,published,main from public.event where published;
create or replace view published.draft with (security_barrier=true) as
    select d.event,d.stage,d.civs,d.maps from public.draft d join published.event e on d.event=e.id
    where e.main or d.stage='qualifiers';
create or replace view published.game with (security_barrier=true) as
    select id,mode,case when mode<>'tournament' then patch end as patch,
           started,seconds,elo,map,mirror,size,event,stage,series
    from public.game g
    where (g.event is null and mode not in ('custom','tournament','unclassified')
        and (patch is null or patch in (select number from published.patch)))
        or (mode='tournament' and exists(select from published.event e
            where e.id=g.event and (e.main or g.stage='qualifiers')));
create or replace view published.seat with (security_barrier=true) as
    select s.id,s.game,s.civ,s.team,s.won,s.rating,
           case when g.mode='tournament' then s.participant end as participant
    from public.seat s join published.game g on g.id=s.game;
create or replace view published.elo_stats with (security_barrier=true) as
    select mode,patch,mirror,elo,kind,name,games,picks,wins,duration_sum from public.elo_stats
    where patch is null or patch in (select number from published.patch);
create or replace view published.matchup_stats with (security_barrier=true) as
    select mode,patch,mirror,elo,civ,opponent,pairs,wins from public.matchup_stats
    where patch is null or patch in (select number from published.patch);
create or replace view published.game_hour with (security_barrier=true) as
    select day,hour,patch,games,ranked from public.game_hour
    where patch is null or patch in (select number from published.patch);
create or replace view published.ranked_block with (security_barrier=true) as
    select id,mode,patch,maps,civs,data,day from public.ranked_block
    where patch is null or patch in (select number from published.patch);
grant select on published.game_hour, published.ranked_block, published.catalog, published.stats_state, published.news,
    published.patch, published.event, published.draft, published.game,
    published.seat, published.elo_stats, published.matchup_stats to aoestats_web;

-- The private site authenticates the owner and queues edits. It never reads
-- raw matches or updates the patch calendar directly.
alter role aoestats_admin set default_transaction_read_only=on;
alter role aoestats_admin set search_path=public;
grant select, insert, update(last_login) on users to aoestats_admin;
grant select, insert, delete, update(expires_at) on admin_session to aoestats_admin;
grant select, insert, delete on patch_edit to aoestats_admin;
grant insert, update(released,changes), delete on news to aoestats_admin;
grant usage on sequence news_id_seq to aoestats_admin;
grant select on patch_suggestion to aoestats_admin;
grant select, insert, update(number,started_at,url,description,status,
    reviewed_by,reviewed_at) on patch_review to aoestats_admin;
grant select on patch, news to aoestats_admin;

-- Runtime workers process queued edits, ingest and aggregate. Schema upgrades
-- and identity/session management are never worker responsibilities.
alter role aoestats_worker set search_path=public;
grant select on catalog to aoestats_worker;
grant select, insert, delete on mastery_pick, mastery_summary to aoestats_worker;
grant select, insert on seat to aoestats_worker;
grant usage on sequence seat_id_seq to aoestats_worker;
grant select, insert, update on game, inbox, live_scan, poll_cursor, poll_page,
    patch, patch_suggestion, patch_review, stats_state to aoestats_worker;
grant select, update(conflict), delete on patch_edit to aoestats_worker;
grant select, insert, update, delete on live_match, matchup_stats, elo_stats, game_hour to aoestats_worker;
grant select, insert, delete on ranked_block, pending_game to aoestats_worker;
