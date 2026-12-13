import json

from db import root
from relic import ingest
from summary import refresh


def test_incremental_duration_and_state(conn):
    run = conn.exec_driver_sql
    refresh(conn, full=True)
    game = json.loads((root / "sample.json").read_text())
    game["matchhistoryreportresults"].append(
        {"profile_id": 7002, "civilization_id": 555, "teamid": 1, "resulttype": 0}
    )
    state = "select game_count,version,updated_at from stats_state"
    for count in [1, 2]:
        game["id"] = count
        game["completiontime"] += 3
        assert ingest(conn, game) == "added"
        refresh(conn)
        before = run(state).one()
        assert before.game_count == count and before.updated_at
        assert ingest(conn, game) == "existing"
        refresh(conn)
        assert run(state).one() == before
        assert (
            run("select sum(duration_sum) from elo_stats where kind='civs'").scalar()
            == 2 * run("select sum(seconds) from game").scalar()
        )
    run("alter table elo_stats drop column duration_sum")
    run("alter table stats_state drop column game_count,drop column updated_at")
    refresh(conn)
    assert run(state).one().game_count == 2
    assert (
        run("select sum(duration_sum) from elo_stats where kind='maps'").scalar()
        == run("select sum(seconds) from game").scalar()
    )
