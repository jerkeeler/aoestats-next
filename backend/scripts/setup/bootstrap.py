"""Initialize the database and provision limited SvelteKit privileges."""

import os
import re

from psycopg import sql

from aoestats.db.connection import engine
from aoestats.db.schema import init
from aoestats.db.summary import refresh


def grant_web(c, password):
    if not re.fullmatch(r"[A-Za-z0-9._~-]{24,}", password):
        raise ValueError("WEB_DB_PASSWORD needs at least 24 URL-safe characters")
    with c.connection.driver_connection.cursor() as cur:
        cur.execute("select exists(select from pg_roles where rolname='aoestats_web')")
        if not cur.fetchone()[0]:
            cur.execute("create role aoestats_web login")
        cur.execute(
            sql.SQL(
                "alter role aoestats_web login nosuperuser nocreatedb nocreaterole noreplication nobypassrls password {}"
            ).format(sql.Literal(password))
        )
        cur.execute("""
            alter role aoestats_web set default_transaction_read_only=on;
            grant usage on schema public to aoestats_web;
            grant select, insert, update(last_login) on users to aoestats_web;
            grant select, insert, delete, update(expires_at) on admin_session to aoestats_web;
            grant select, insert, delete on patch_edit to aoestats_web;
            grant insert, update(released,changes), delete on news to aoestats_web;
            grant usage on sequence news_id_seq to aoestats_web;
            grant select on patch_suggestion to aoestats_web;
            grant select, insert, update(number,started_at,url,description,status,
                reviewed_by,reviewed_at) on patch_review to aoestats_web;
            grant select on catalog, patch, event, draft, news, stats_state,
                matchup_stats, elo_stats to aoestats_web;
            grant select (id,mode,patch,started,seconds,elo,map,mirror,size,event,stage,series)
                on game to aoestats_web;
            grant select (id,game,civ,team,won,rating,participant)
                on seat to aoestats_web
        """)
        cur.execute("""select has_table_privilege('aoestats_web','inbox','SELECT')
                    or has_column_privilege('aoestats_web','seat','profile_id','SELECT')
                    or has_table_privilege('aoestats_web','game','INSERT,UPDATE,DELETE')
                    or exists (select from pg_namespace where nspname='legacy'
                        and has_schema_privilege('aoestats_web',oid,'USAGE'))""")
        if cur.fetchone()[0]:
            raise RuntimeError("Unexpected privileges for aoestats_web")


if __name__ == "__main__":
    with engine().begin() as conn:
        init(conn)
        refresh(conn)
        grant_web(conn, os.environ["WEB_DB_PASSWORD"])
