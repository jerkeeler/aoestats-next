-- The snapshot and the delivery queue change in the same transaction.
create table if not exists live_scan (
    singleton boolean primary key default true check(singleton),
    scanned_at timestamptz not null,
    ranked_count integer not null
);
create table if not exists live_match (
    id bigint primary key,
    match_type integer not null,
    profiles bigint[] not null,
    first_seen timestamptz not null default now(),
    last_seen timestamptz,
    missing_at timestamptz,
    state text not null default 'live' check(state in ('live','pending','done','ignored','failed')),
    due timestamptz,
    lease uuid,
    attempts integer not null default 0,
    problem text,
    stored_at timestamptz
);
create index if not exists live_due on live_match(due,id) where state='pending';
create index if not exists live_active on live_match(id) where state='live';
create index if not exists live_terminal on live_match(missing_at) where state in ('done','ignored','failed');

create table if not exists poll_cursor(
    ladder int, profile bigint, changed bigint, checked timestamptz default now(),
    primary key(ladder,profile)
);
create table if not exists poll_page(ladder int primary key,start_at int);
