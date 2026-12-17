"""Exercise production grants inside the per-test transaction on dedicated PostgreSQL."""

import logging
import secrets
import traceback

import httpx
import pytest
from alembic import command
from sqlalchemy.exc import ProgrammingError

from aoestats.db.connection import engine
from aoestats.db.schema import migration_config
from aoestats.db.summary import refresh
from aoestats.integrations import discord
from aoestats.integrations.relic.client import request
from aoestats.integrations.relic.lobbies import snapshot
from aoestats.integrations.relic.provider import match_settings, require_provider
from aoestats.patch_review import detect, publish
from aoestats.workers import jobs, lobbies
from scripts.setup.bootstrap import provision

from .samples import match


@pytest.fixture()
def provisioned(conn, monkeypatch):
    for role in ("WEB", "ADMIN", "WORKER"):
        monkeypatch.setenv(f"{role}_DB_PASSWORD", secrets.token_hex(24))
    refresh(conn)
    provision(conn)
    return conn


def denied(c, sql):
    with pytest.raises(ProgrammingError) as exc, c.begin_nested():
        c.exec_driver_sql(sql)
    assert exc.value.orig.sqlstate == "42501"


def test_web_views_only(provisioned):
    c = provisioned
    run = c.exec_driver_sql
    # Existing deployments may retain table and column-level grants.
    run("grant select,update(last_login) on users to aoestats_web")
    run("grant select(profile_id) on seat to aoestats_web")
    provision(c)
    run("""insert into patch(number,published,released) values
        (1234,true,current_date),(5678,false,current_date)""")
    run("""insert into event(id,published,main) values
        ('cup',true,false),('hidden',false,true)""")
    run("""insert into game(id,mode,patch,event,stage,size,seconds,elo) values
        ('a','random_map',1234,null,null,2,400,1400),
        ('b','random_map',5678,null,null,2,400,1400),
        ('c','tournament',null,'cup','qualifiers',2,null,null),
        ('d','tournament',null,'cup','group',2,null,null),
        ('e','tournament',null,'hidden','qualifiers',2,null,null)""")
    run("""insert into seat(game,civ,team) select id,'aoe',team
        from game cross join generate_series(1,2) team""")
    run("update game set started='2025-01-01 00:00:00+00' where mode='random_map'")
    refresh(c, full=True)
    run("set local role aoestats_web")
    run("set local search_path=published")
    assert run("select number from patch").scalars().all() == [1234]
    assert run("select distinct patch from elo_stats").scalars().all() == [1234]
    assert run("select patch,day from ranked_block").all() == [(1234, 20089)]
    assert run("select patch,games,ranked from game_hour").all() == [(1234, 1, 1)]
    assert run("select ranked_days from stats_state").scalar() is True
    assert run("select mastery_at from stats_state").scalar()
    assert not run("select * from mastery_summary").all()
    assert not run(
        "select * from mastery(null,null,null,null,null,null,null,false)"
    ).all()
    assert run("select ranked_modes from stats_state").scalar() == ["random_map"]
    assert run("select distinct patch from matchup_stats").scalars().all() == [1234]
    assert run("select id from game order by id").scalars().all() == ["a", "c"]
    assert run("select distinct game from seat order by game").scalars().all() == [
        "a",
        "c",
    ]
    assert run("select id from event").scalars().all() == ["cup"]
    seat_columns = run("select * from seat limit 1").keys()
    patch_columns = run("select * from patch limit 1").keys()
    assert "profile_id" not in seat_columns
    assert "app_binary_checksum" not in patch_columns
    for table in (
        "alembic_version",
        "imported_pair",
        "users",
        "admin_session",
        "patch_review",
        "patch_edit",
        "patch_suggestion",
        "inbox",
        "live_match",
        "ranked_block",
        "game_hour",
        "mastery_pick",
        "mastery_summary",
        "poll_cursor",
        "seat",
        "game",
        "patch",
    ):
        denied(c, f"select * from public.{table}")
    denied(c, "update public.users set last_login=now()")
    denied(c, "delete from news")
    denied(c, "create table public.unauthorized(id int)")


def test_worker_and_owner_permissions(provisioned):
    c = provisioned
    run = c.exec_driver_sql
    run("set local role aoestats_admin")
    run("""insert into users(steam_id) values ('76561198000000001')""")
    run("""insert into news(released,changes) values(current_date,'{}')""")
    run(
        """insert into patch_review(status,number,url,description,started_at,reviewed_by)
        select 'approved',3456,'','Test release','2022-01-01',id from users"""
    )
    denied(c, "delete from patch")
    denied(c, "select * from inbox")
    denied(c, "select * from alembic_version")
    denied(c, "select * from seat")
    run("reset role")
    run("set local role aoestats_worker")
    denied(c, "select * from users")
    denied(c, "select * from admin_session")
    denied(c, "select * from alembic_version")
    denied(c, "create table public.unauthorized(id int)")
    refresh(c)
    lobbies.persist(c, {10: (6, [1, 2])})
    lobbies.persist(c, {})
    lease, ids = jobs.claim(c)
    assert jobs.finish(c, lease, ids, {10: match(10)}) == 1
    publish(c)
    detect(c)
    assert run("select patch from game").scalar_one() == 3456
    assert run("select count(*) from seat").scalar() == 2
    from aoestats.db.mastery import rebuild

    rebuild(c)
    assert run("select sum(games) from elo_stats where kind='maps'").scalar() == 1
    assert run("select games,ranked from game_hour").one() == (1, 1)


def test_daily_block_rollback_and_reupgrade(provisioned):
    run = provisioned.exec_driver_sql
    run("""insert into game(id,mode,map,seconds,size,started) values
        ('a','random_map','arabia',600,2,'2025-01-01 00:00:00+00')""")
    run("insert into seat(game,civ,team) values ('a','A',1),('a','B',2)")
    refresh(provisioned, full=True)
    legacy = "select id,mode,patch,maps,civs,data from public.ranked_block"
    before = run(legacy).one()
    config = migration_config(provisioned)
    command.downgrade(config, "0001")
    run("create view published.ranked_block with (security_barrier=true) as " + legacy)
    run("""create view published.stats_state as
        select version,game_count,updated_at,ranked_modes from public.stats_state""")
    assert run("select * from published.ranked_block").one() == before
    assert run("select game_count from published.stats_state").scalar() == 1
    command.upgrade(config, "head")
    provision(provisioned)
    run("set local role aoestats_web")
    assert run("select day from published.ranked_block").scalar_one() == 20089
    assert run("select ranked_days from published.stats_state").scalar() is True


def test_owner_login_opt_in(provisioned, monkeypatch):
    c = provisioned
    query = "select rolcanlogin from pg_roles where rolname='aoestats_admin'"
    assert c.exec_driver_sql(query).scalar()
    monkeypatch.delenv("ADMIN_DB_PASSWORD")
    provision(c)
    assert not c.exec_driver_sql(query).scalar()
    monkeypatch.setenv("ADMIN_DB_PASSWORD", "")
    provision(c)
    assert not c.exec_driver_sql(query).scalar()


def test_reused_or_invalid_password_refused(provisioned, monkeypatch):
    for role in ("WEB", "ADMIN", "WORKER"):
        monkeypatch.setenv(f"{role}_DB_PASSWORD", "x" * 32)
    with pytest.raises(ValueError, match="distinct"):
        provision(provisioned)
    monkeypatch.setenv("ADMIN_DB_PASSWORD", "")
    monkeypatch.setenv("WEB_DB_PASSWORD", "x" * 31 + "'")
    with pytest.raises(ValueError, match="URL-safe"):
        provision(provisioned)


def test_database_url_parse_errors_do_not_echo_credentials(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:fixture-password")
    with pytest.raises(ValueError, match="^Invalid DATABASE_URL$") as exc:
        engine()
    assert "fixture-password" not in "".join(traceback.format_exception(exc.value))


@pytest.mark.parametrize(
    "method,call",
    [
        ("community", lambda: request(None, "test")),
        ("lobby_page", lambda: snapshot(None)),
        ("settings", lambda: match_settings({})),
    ],
)
def test_provider_failure_is_sanitized(monkeypatch, method, call):
    class ProviderError(Exception):
        pass

    def failed(*args):
        raise ProviderError("secret provider details")

    monkeypatch.setattr(require_provider(), method, failed)
    with pytest.raises(RuntimeError) as exc:
        call()
    assert "secret provider details" not in "".join(
        traceback.format_exception(exc.value)
    )


def test_discord_request_failure_is_sanitized(monkeypatch):
    monkeypatch.setenv(
        "DISCORD_WEBHOOK_URL", "https://discord.com/api/webhooks/123/fixture"
    )

    def failed(method, url, **kwargs):
        raise RuntimeError(url)

    monkeypatch.setattr(httpx, "request", failed)
    with pytest.raises(RuntimeError) as exc:
        discord.send("test")
    assert "/webhooks/" not in "".join(traceback.format_exception(exc.value))


def test_httpx_request_not_logged(caplog):
    # Simulate a standalone tool, without relying on Celery's logging setup.
    caplog.set_level(logging.INFO, logger="httpx")
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"result": {"code": 0}})
        )
    ) as client:
        request(client, "https://fixture.invalid/test", profile_ids="private-profile")
    assert "private-profile" not in caplog.text
