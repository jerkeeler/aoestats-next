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
