create table if not exists users (
    id integer generated always as identity primary key,
    steam_id text not null unique check (steam_id ~ '^[0-9]{17}$'),
    created_at timestamptz not null default now(),
    last_login timestamptz not null default now()
);
create table if not exists admin_session (
    token_hash text primary key,
    nonce_hash text not null unique,
    user_id integer not null references users(id) on delete cascade,
    expires_at timestamptz not null
);

-- Keep suggestions and approvals outside the active patch calendar.
create table if not exists patch_suggestion (
    singleton boolean primary key default true check(singleton),
    number integer not null,
    started_at timestamptz not null,
    url text not null,
    description text not null
);
create table if not exists patch_review (
    id integer generated always as identity primary key,
    gamemod_id integer unique,
    match_id bigint,
    first_seen timestamptz,
    app_binary_checksum bigint,
    data_checksum bigint,
    number integer,
    started_at timestamptz,
    url text,
    description text,
    status text not null default 'pending'
        check (status in ('pending','approved','published','dismissed','conflict')),
    reviewed_by integer references users(id),
    reviewed_at timestamptz,
    discord_message_id text,
    discord_status text,
    check (status <> 'approved' or
        (number is not null and started_at is not null and url is not null and reviewed_by is not null))
);
create unique index if not exists queued_patch on patch_review(number) where status='approved';

-- An edit must still refer to the exact calendar row the owner reviewed.
create table if not exists patch_edit (
    original_number integer primary key,
    revision text not null,
    number integer not null,
    started_at timestamptz not null,
    gamemod_id integer,
    app_binary_checksum bigint,
    data_checksum bigint,
    url text not null,
    description text not null,
    published boolean not null,
    reviewed_by integer not null references users(id),
    conflict boolean not null default false
);
