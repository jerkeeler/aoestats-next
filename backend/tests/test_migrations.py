"""Exercise the same transaction and migration entry point as deployment."""

import pytest
from alembic import command

from aoestats.db import ranked
from aoestats.db.schema import init, migration_config
from aoestats.db.summary import refresh


def test_models_match_migrations(conn):
    config = migration_config(conn)
    command.current(config, check_heads=True)
    command.check(config)


def test_hourly_activity_backfill_and_refresh(conn):
    run = conn.exec_driver_sql
    run("set local timezone='America/New_York'")
    run("""insert into game(id,mode,started,size,seconds,mirror) values
        ('a','random_map','2026-10-31 23:59:59+00',2,300,true),
        ('b','team_random_map','2026-10-31 20:00-04',4,10800,false),
        ('short','random_map','2026-11-01 00:30+00',2,299,false),
        ('solo','random_map','2026-11-01 00:30+00',1,600,false),
        ('unknown','random_map',null,2,600,false),
        ('custom','custom','2026-11-01 00:30+00',2,600,false),
        ('cup','tournament','2026-11-01 00:30+00',2,600,false)""")
    refresh(conn, full=True)
    run("""insert into game(id,mode,started,size,seconds)
           values ('late','random_map','2026-11-01 00:59+00',2,800)""")
    run("insert into pending_game values ('late')")
    hours = "select day::text,hour,patch,games,ranked from game_hour order by day,patch"
    first = ("2026-10-31", 23, None, 1, 1)
    before = [first, ("2026-11-01", 0, None, 3, 1)]
    assert run(hours).all() == before
    config = migration_config(conn)
    command.downgrade(config, "0002")
    assert run("select to_regclass('game_hour')").scalar() is None
    command.upgrade(config, "head")
    assert run(hours).all() == before
    refresh(conn)
    assert not refresh(conn)
    assert run(hours).all() == [first, ("2026-11-01", 0, None, 4, 2)]
    run("update game set patch=1 where id='late'")
    refresh(conn, affected={None, 1})
    split = [first, ("2026-11-01", 0, 1, 1, 1), before[1]]
    assert run(hours).all() == split
    refresh(conn, full=True)
    assert run(hours).all() == split


def test_upgrade_failure_and_retry(conn, monkeypatch):
    run = conn.exec_driver_sql
    run("""insert into game(id,mode,map,started,size,seconds) values
        ('a','random_map','arena','2025-01-01 00:00+00',2,600)""")
    run("insert into seat(game,civ,team) values ('a','A',1),('a','B',2)")
    refresh(conn)
    config = migration_config(conn)
    command.downgrade(config, "0001")
    run("drop table alembic_version")
    run("drop table imported_pair")
    original = run("select id,data from ranked_block").one()

    def interrupt(*args):
        assert not run("select exists(select from ranked_block)").scalar()
        raise RuntimeError("Interrupted rebuild")

    with monkeypatch.context() as patch:
        patch.setattr(ranked, "write_blocks", interrupt)
        with pytest.raises(
            RuntimeError, match="Interrupted rebuild"
        ), conn.begin_nested():
            init(conn)
    assert run("select to_regclass('alembic_version')").scalar() is None
    assert run("select to_regclass('imported_pair')").scalar() is None
    assert run("select id,data from ranked_block").one() == original

    init(conn)
    command.check(config)
    block = run("select id,day,maps from ranked_block").one()
    assert block.day == 20089 and block.maps == ["arena"]
    assert block.id != original.id
    # Unversioned daily installs and subsequent deployments reuse the backfill.
    run("drop table alembic_version")
    for _ in range(2):
        init(conn)
        assert not refresh(conn)
        assert run("select id,day,maps from ranked_block").one() == block


def test_refuse_to_drop_adopted_history(conn):
    config = migration_config(conn)
    with pytest.raises(
        RuntimeError, match="Cannot drop the baseline"
    ), conn.begin_nested():
        command.downgrade(config, "base")
    command.current(config, check_heads=True)


def test_refuse_unknown_legacy_schema(conn):
    run = conn.exec_driver_sql
    run("drop table alembic_version")
    run("alter table game drop column seconds")
    with pytest.raises(
        RuntimeError, match=r"missing game\.seconds"
    ), conn.begin_nested():
        init(conn)
    assert run("select to_regclass('alembic_version')").scalar() is None
