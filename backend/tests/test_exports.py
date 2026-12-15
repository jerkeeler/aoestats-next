from datetime import UTC, datetime, timedelta

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from aoestats.exports.parquets import MATCH, PLAYER, dump, load_pair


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


def test_closed_week():
    from aoestats.exports.backup import closed_week

    sunday = datetime(2026, 12, 6, tzinfo=UTC)
    assert closed_week(sunday) == (sunday - timedelta(days=7), sunday)
    assert closed_week(sunday + timedelta(days=6, hours=23)) == (
        sunday - timedelta(days=7),
        sunday,
    )


def test_public_week(conn, tmp_path):
    from aoestats.exports.backup import closed_week, publish_week
    from aoestats.exports.parquets import inspect_pair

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


def test_public_export_excludes_unpublished_while_preserving_recovery(conn, tmp_path):
    fixture(tmp_path)
    load_pair(conn, tmp_path)
    conn.exec_driver_sql("update patch set published=false")
    public = dump(conn, tmp_path / "public", public=True)
    private = dump(conn, tmp_path / "private")
    assert public[MATCH]["rows"] == public[PLAYER]["rows"] == 0
    assert private[MATCH]["rows"] == 1 and private[PLAYER]["rows"] == 2
    assert set(public[MATCH]["schema"]) == {
        "game_id",
        "leaderboard",
        "patch",
        "started_timestamp",
        "duration",
        "duration_seconds",
        "avg_elo",
        "map",
        "mirror",
        "num_players",
        "replay_enhanced",
    }
    assert set(public[PLAYER]["schema"]) == {
        "game_id",
        "civ_key",
        "civ",
        "team",
        "winner",
        "old_rating",
    }
