"""Initialize a dedicated application database and provision runtime roles."""

import os
import re
from pathlib import Path

from psycopg import sql

from aoestats.db.connection import engine
from aoestats.db.schema import init
from aoestats.db.summary import refresh

ACCESS = Path(__file__).resolve().parents[2] / "aoestats/db/access.sql"


def seed_initial_patch(c):
    """Start forward collection with a reviewed release, preserving existing calendars."""
    c.exec_driver_sql("""
        insert into patch (number, released, started_at, published, url, description,
                           gamemod_id, app_binary_checksum, data_checksum)
        select 188329, date '2026-10-27', timestamptz '2026-10-27 17:04:41+00', true,
               'https://www.ageofempires.com/news/age-of-empires-ii-definitive-edition-update-188329/',
               'Age of Empires II: Definitive Edition – Update 188329', 1824, 188329, 0
        where not exists (select from patch) and not exists (select from game)
    """)


def provision(c):
    roles = {
        "aoestats_web": os.environ["WEB_DB_PASSWORD"],
        "aoestats_admin": os.environ.get("ADMIN_DB_PASSWORD", ""),
        "aoestats_worker": os.environ["WORKER_DB_PASSWORD"],
    }
    secrets = [*roles.values(), c.engine.url.password]
    if len(set(secrets)) != len(secrets):
        raise ValueError("Database roles require distinct passwords")
    with c.connection.driver_connection.cursor() as cur:
        for name, password in roles.items():
            if not (name == "aoestats_admin" and not password) and not re.fullmatch(
                r"[A-Za-z0-9._~-]{24,}", password
            ):
                raise ValueError(f"{name} needs at least 24 URL-safe characters")
            role = sql.Identifier(name)
            cur.execute(
                """select exists(select from pg_auth_members where member=r.oid)
                    from pg_roles r where rolname=%s""",
                (name,),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute(sql.SQL("create role {}").format(role))
            elif row[0]:
                raise RuntimeError(f"Unexpected role membership for {name}")
            if not password:
                cur.execute(
                    "alter role aoestats_admin nologin nosuperuser nocreatedb nocreaterole noreplication nobypassrls password null"
                )
                continue
            # Never send plaintext credentials in DDL or PostgreSQL query logs.
            verifier = cur.connection.pgconn.encrypt_password(
                password.encode(), name.encode(), b"scram-sha-256"
            ).decode()
            cur.execute(
                sql.SQL(
                    "alter role {} login nosuperuser nocreatedb nocreaterole "
                    "noreplication nobypassrls password {}"
                ).format(role, sql.Literal(verifier))
            )
        cur.execute(ACCESS.read_text())
        cur.execute(
            """select exists(
            select from pg_class t join pg_namespace n on n.oid=t.relnamespace
            where n.nspname='public' and t.relkind in ('r','v','m','p','f')
              and has_any_column_privilege('aoestats_web',t.oid,'SELECT,INSERT,UPDATE,REFERENCES')
            ) or exists (
            select from pg_namespace n cross join pg_roles r
            where r.rolname=any(%s) and (
                (n.nspname='legacy' and has_schema_privilege(r.oid,n.oid,'USAGE')) or
                (n.nspname in ('public','published') and has_schema_privilege(r.oid,n.oid,'CREATE'))
            ))""",
            (list(roles),),
        )
        if cur.fetchone()[0]:
            raise RuntimeError("Unexpected runtime privileges")


if __name__ == "__main__":
    with engine().begin() as conn:
        # Acquire the calendar lock before schema setup takes the summary lock.
        conn.exec_driver_sql("select pg_advisory_xact_lock(491725)")
        init(conn)
        seed_initial_patch(conn)
        refresh(conn)
        provision(conn)
