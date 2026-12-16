from .samples import match as ranked_match


def test_polling_rechecks_dates_and_skips_custom(conn, monkeypatch):
    from contextlib import contextmanager

    from aoestats.integrations.relic import client as relic
    from aoestats.workers import collector

    class TestDB:
        @contextmanager
        def begin(self):
            with conn.begin_nested():
                yield conn

        connect = begin

    collector.refresh(conn)
    published = []

    def record_total(db):
        with db.connect() as c:
            published.append(
                c.exec_driver_sql("select game_count from stats_state").scalar()
            )

    monkeypatch.setattr(collector, "publish_match_count", record_total)
    monkeypatch.setattr(collector, "LADDERS", [3])
    history_requests = []
    m = ranked_match()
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

    monkeypatch.setattr(relic, "fetch", fake_fetch)
    for i in range(3):
        if i == 2:
            timestamp += 1
        result = collector.cycle(TestDB(), None, 1)
        assert result["added"] == int(i == 0)
    assert conn.exec_driver_sql("select ranked_modes from stats_state").scalar() == [
        "random_map"
    ]
    assert history_requests == ["[7002]", "[7002]"]
    # Every sweep reconciles, plus one publish after the new game's rollup.
    assert published == [0, 1, 1, 1]
    assert conn.exec_driver_sql("select count(*) from inbox").scalar() == 1
    assert (
        conn.exec_driver_sql(
            "select sum(games) from elo_stats where kind='maps'"
        ).scalar()
        == 1
    )


def test_sweep_returns_lock_even_after_error(conn, monkeypatch):
    import pytest

    from aoestats.workers import collector

    db = conn.engine
    monkeypatch.setattr(collector, "refresh", lambda c: None)

    def cycle(*args):
        raise RuntimeError("test failure")

    monkeypatch.setattr(collector, "cycle", cycle)
    with pytest.raises(RuntimeError, match="test failure"):
        collector.run(db, 1, once=True)
    assert conn.exec_driver_sql("select pg_try_advisory_xact_lock(491722)").scalar()
