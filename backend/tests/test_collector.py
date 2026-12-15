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

    collector.setup(conn)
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
    assert history_requests == ["[7002]", "[7002]"]
    assert conn.exec_driver_sql("select count(*) from inbox").scalar() == 1
    assert (
        conn.exec_driver_sql(
            "select sum(games) from elo_stats where kind='maps'"
        ).scalar()
        == 1
    )
