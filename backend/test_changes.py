import json
from datetime import UTC, datetime, timedelta

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from db import root
from parquets import MATCH, PLAYER, dump, load_pair
from relic import ingest
from summary import refresh


def fixture(folder, broken=False):
    matches = [
        {
            "game_id": "77",
            "leaderboard": "random_map",
            "patch": 10,
            "started_timestamp": datetime(2024, 1, 1, tzinfo=UTC),
            "duration": timedelta(seconds=840.5),
            "avg_elo": 1200.5,
            "num_players": 2,
            "map": "arabia",
            "mirror": False,
            "replay_enhanced": True,
        }
    ]
    players = [
        {
            "game_id": "77",
            "profile_id": i,
            "team": i,
            "winner": i == 1,
            "old_rating": 1200 + i,
            "new_rating": 1210 + i,
            "civ": "britons" if i else "franks",
            "replay_summary_raw": "{'units': 5}",
        }
        for i in range(2)
    ]
    players.append(dict(players[0], game_id="78"))
    pq.write_table(pa.Table.from_pylist(matches), folder / MATCH)
    pq.write_table(
        pa.Table.from_pylist(players[1:] if broken else players), folder / PLAYER
    )


def test_weekly(conn, tmp_path):
    fixture(tmp_path)
    result = load_pair(conn, tmp_path)
    assert (
        conn.exec_driver_sql(
            "select source_fields->>'new_rating' from seat where profile_id=1"
        ).scalar()
        == "1211"
    )
    assert result["added"] == 1 and result["unpaired_players"] == 1
    assert load_pair(conn, tmp_path) == {"already_imported": True}
    assert (
        conn.exec_driver_sql("select replay_summary from seat limit 1").scalar()
        == "{'units': 5}"
    )
    assert conn.exec_driver_sql("select seconds from game").scalar() == 840.5
    assert (
        conn.exec_driver_sql(
            "select count(*) from elo_stats where elo=1201 and kind='civs'"
        ).scalar()
        == 2
    )
    assert conn.exec_driver_sql("select replay_enhanced from game").scalar()
    dest = tmp_path / "new"
    dump(conn, dest)
    assert load_pair(conn, dest)["overlap"] == 1
    assert conn.exec_driver_sql("select count(*) from seat").scalar() == 2
    (dest / "manifest.json").write_text("{}")
    with pytest.raises(ValueError, match="manifest"):
        load_pair(conn, dest)


def test_incomplete(conn, tmp_path):
    fixture(tmp_path, True)
    with pytest.raises(ValueError, match="players"), conn.begin_nested():
        load_pair(conn, tmp_path)
    assert conn.exec_driver_sql("select count(*) from game").scalar() == 0


def test_exact_bands(conn):
    conn.exec_driver_sql("""insert into game(id,mode,map,mirror,seconds,size,elo)
    values ('a','random_map','arena',false,600,2,999.5),('b','random_map','arena',false,600,2,1000),
    ('c','random_map','arena',false,600,2,1000.25),('d','custom','arena',false,600,2,999),
    ('e','random_map','arena',true,600,2,1200),('f','random_map','arena',false,100,2,999)""")
    conn.exec_driver_sql(
        """insert into seat(game,civ,won,team) select id,'redux:5',winner,winner::int from game cross join (values(true),(false)) x(winner)"""
    )
    conn.exec_driver_sql("insert into pending_game select id from game")
    refresh(conn, True)
    conn.exec_driver_sql("""insert into game(id,mode,map,mirror,seconds,size,elo)
      values ('g','random_map','arena',false,900,4,1400)""")
    conn.exec_driver_sql("""insert into seat(game,civ,won,team) values
      ('g','A',true,1),('g','B',true,1),('g','C',false,2),('g','D',false,2)""")
    conn.exec_driver_sql("insert into pending_game values ('g')")
    for full in [False, False, True]:
        refresh(conn, full)
        assert conn.exec_driver_sql(
            "select sum(games),sum(picks),sum(wins) from elo_stats where not mirror and kind='civs' and elo<=1000"
        ).one() == (2, 4, 2)
        assert (
            conn.exec_driver_sql(
                "select sum(games) from elo_stats where kind='maps' and elo>1000"
            ).scalar()
            == 3
        )
        assert conn.exec_driver_sql(
            "select elo, pairs, wins from matchup_stats where not mirror and elo<=1000"
        ).one() == (1000, 4, 2)
        assert conn.exec_driver_sql(
            "select opponent,pairs,wins from matchup_stats where civ='A' order by opponent"
        ).all() == [("C", 1, 1), ("D", 1, 1)]


def test_no_custom(conn):
    m = json.loads((root / "sample.json").read_text())
    assert ingest(conn, dict(m, description="custom")) == "skipped"
    assert ingest(conn, dict(m, matchtype_id=0)) == "skipped"
    assert conn.exec_driver_sql("select count(*) from inbox").scalar() == 0


def test_closed_week():
    from backup import closed_week

    sunday = datetime(2026, 12, 6, tzinfo=UTC)
    assert closed_week(sunday) == (sunday - timedelta(days=7), sunday)
    assert closed_week(sunday + timedelta(days=6, hours=23)) == (
        sunday - timedelta(days=7),
        sunday,
    )


def test_polling_rechecks_dates_and_skips_custom(conn, monkeypatch):
    from contextlib import contextmanager

    import collector

    class TestDB:
        @contextmanager
        def begin(self):
            with conn.begin_nested():
                yield conn

        connect = begin

    collector.setup(conn)
    monkeypatch.setattr(collector, "LADDERS", [3])
    history_requests = []
    m = json.loads((root / "sample.json").read_text())
    m["matchhistoryreportresults"].append(
        {"profile_id": 7002, "civilization_id": 555, "teamid": 1, "resulttype": 0}
    )
    timestamp = 100

    def fake_fetch(client, path, **params):
        if path.endswith("getLeaderBoard2"):
            return {
                "rankTotal": 1,
                "leaderboardStats": [{"statgroup_id": 1, "lastmatchdate": timestamp}],
                "statGroups": [{"id": 1, "members": [{"profile_id": 7002}]}],
            }
        history_requests.append(params["profile_ids"])
        return {"matchHistoryStats": [m, dict(m, id=123, description="custom")]}

    monkeypatch.setattr(collector, "fetch", fake_fetch)
    for i in range(3):
        if i == 2:
            timestamp += 1
        result = collector.cycle(TestDB(), None, 1)
        assert result["added"] == int(i == 0)
    assert history_requests == ["[7002]", "[7002]"]
    assert conn.exec_driver_sql("select count(*) from inbox").scalar() == 1
    assert (
        conn.exec_driver_sql(
            "select sum(games) from elo_stats where kind='maps'"
        ).scalar()
        == 1
    )


def test_public_week(conn, tmp_path):
    from backup import closed_week, publish_week
    from parquets import inspect_pair

    fixture(tmp_path)
    load_pair(conn, tmp_path)
    start, end = closed_week(datetime(2024, 1, 7, 6, 15, tzinfo=UTC))
    assert start == datetime(2023, 12, 31, tzinfo=UTC)
    assert end == datetime(2024, 1, 7, tzinfo=UTC)
    public = tmp_path / "public"
    manifest = publish_week(conn, public, start, end)
    target = public / "2023-12-31"
    assert inspect_pair(target) == manifest == publish_week(conn, public, start, end)
    assert manifest[MATCH]["rows"] == 1
    assert manifest[PLAYER]["rows"] == 2
    for info in manifest.values():
        assert {"profile_id", "source_fields", "replay_summary_raw"}.isdisjoint(
            info["schema"]
        )
    empty = publish_week(conn, public, end, end + timedelta(days=7))
    assert empty[MATCH]["rows"] == empty[PLAYER]["rows"] == 0
    with (target / MATCH).open("ab") as stream:
        stream.write(b"broken")
    with pytest.raises((ValueError, pa.ArrowInvalid)):
        publish_week(conn, public, start, end)
