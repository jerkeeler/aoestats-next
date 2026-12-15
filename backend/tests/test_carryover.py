import pytest

from aoestats.matches.ingest import ingest
from scripts.migration.carryover import COLUMNS, merge

from .samples import match


def prepare(conn):
    run = conn.exec_driver_sql
    run("create schema legacy")
    run("create table legacy.web_match(id int)")
    for i in (9701, 9702):
        assert ingest(conn, match(i)) == "added"
    for table, columns in COLUMNS.items():
        if table == "game":
            columns += ",gamemod_id"
        run(
            f"create temporary table carry_{table} on commit drop as select {columns} from {table}"
        )
    run("delete from seat where game='r:9702'")
    run("delete from game where id='r:9702'")
    run("delete from inbox")
    run("update seat set replay_summary='original' where game='r:9701'")
    run("insert into carry_inbox values ('9703','{}','held')")


def test_merge_preserves_existing_replay_and_pending_raw(conn):
    prepare(conn)
    result = merge(conn)
    assert result["added_games"] == 1
    assert result["added_seats"] == 2
    assert result["inserted_or_repaired_raw"] == 3
    run = conn.exec_driver_sql
    assert run("select problem from inbox where id='9703'").scalar() == "held"
    assert (
        run("select count(*) from seat where replay_summary='original'").scalar() == 2
    )
    assert run("select game_count from stats_state").scalar() == 2


def test_incomplete_collector_rejected(conn):
    prepare(conn)
    conn.exec_driver_sql("delete from carry_seat where game='r:9702'")
    with pytest.raises(ValueError, match="player rows"):
        merge(conn)
