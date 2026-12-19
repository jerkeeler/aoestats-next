import pytest

from .samples import match as ranked_match


@pytest.mark.parametrize(
    "ladder,kind,title,mode",
    [(3, 6, "AUTOMATCH", "random_map"), (1, 60, "Friday DM", "death_match")],
)
def test_polling_rechecks_dates_and_skips_unranked(
    conn, monkeypatch, ladder, kind, title, mode
):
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
    monkeypatch.setattr(collector, "LADDERS", [ladder])
    history_requests = []
    m = dict(ranked_match(), matchtype_id=kind, description=title)
    timestamp = 100

    def fake_fetch(client, path, **params):
        if path.endswith("getLeaderBoard2"):
            return {
                "rankTotal": 1,
                "leaderboardStats": [{"statgroup_id": 1, "lastmatchdate": timestamp}],
                "statGroups": [{"id": 1, "members": [{"profile_id": 7002}]}],
            }
        history_requests.append(params["profile_ids"])
        return {
            "matchHistoryStats": [
                m,
                dict(m, id=123, matchtype_id=6, description="custom"),
                dict(m, id=124, matchtype_id=18, description="AUTOMATCH"),
            ]
        }

    monkeypatch.setattr(relic, "fetch", fake_fetch)
    for i in range(3):
        if i == 2:
            timestamp += 1
        result = collector.cycle(TestDB(), None, 1)
        assert result["added"] == int(i == 0)
    assert conn.exec_driver_sql("select ranked_modes from stats_state").scalar() == [
        mode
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
    from aoestats.workers import collector

    db = conn.engine
    monkeypatch.setattr(collector, "refresh", lambda c: None)

    def cycle(*args):
        raise RuntimeError("test failure")

    monkeypatch.setattr(collector, "cycle", cycle)
    with pytest.raises(RuntimeError, match="test failure"):
        collector.run(db, 1, once=True)
    assert conn.exec_driver_sql("select pg_try_advisory_xact_lock(491722)").scalar()
