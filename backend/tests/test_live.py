import httpx
import pytest

from aoestats.db.summary import refresh
from aoestats.integrations.relic import client as relic
from aoestats.integrations.relic.lobbies import snapshot
from aoestats.matches.ingest import ingest
from aoestats.workers import jobs, lobbies

from .samples import match


def row(mid, kind=6, title="AUTOMATCH"):
    value = [None] * 19
    value[0], value[5], value[13], value[14] = (
        mid,
        title,
        kind,
        [[None, 123], [None, 456]],
    )
    return value


def test_snapshot():
    pages = [[row(1), row(2, 0)], [row(3, title="custom"), row(4)], [row(5)]]

    def reply(req):
        q = req.url.params
        assert q["count"] == "2"
        return httpx.Response(200, json=[[0, "ok"], pages[int(q["start"]) // 2], []])

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        assert snapshot(client, 2) == {i: (6, [123, 456]) for i in (1, 4, 5)}


@pytest.mark.parametrize(
    "legacy,custom,mode,size,title",
    [
        (2, 60, "death_match", 2, "Friday DM"),
        (3, 61, "team_death_match", 4, "Team DM"),
        (4, 61, "team_death_match", 6, ""),
        (5, 61, "team_death_match", 8, None),
    ],
)
def test_ranked_death_match_combines_lobbies_with_legacy_games(
    conn, legacy, custom, mode, size, title
):
    rows = [row(1, custom, title), row(2, legacy, title), row(3, 0, title), row(4, 18)]
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=[0, rows, []]))
    with httpx.Client(transport=transport) as client:
        live = snapshot(client)
    assert live == {1: (custom, [123, 456])}

    game = dict(match(1), maxplayers=size)
    for key in ("matchhistorymember", "matchhistoryreportresults"):
        pair = game[key]
        game[key] = [dict(pair[i % 2], profile_id=7001 + i) for i in range(size)]
    assert ingest(conn, dict(game, id=2, matchtype_id=legacy)) == "added"
    refresh(conn)

    lobbies.persist(conn, live)
    lobbies.persist(conn, {})
    lease, ids = jobs.claim(conn)
    game.update(matchtype_id=custom, description=title)
    assert jobs.finish(conn, lease, ids, {1: game}) == 1
    assert ingest(conn, game) == "existing"
    run = conn.exec_driver_sql
    assert run("select mode, size from game").all() == [(mode, size)] * 2
    totals = run(
        "select mode, sum(games) from elo_stats where kind='maps' group by mode"
    )
    assert totals.all() == [(mode, 2)]


@pytest.mark.parametrize(
    "bad", [[1, [], []], [0, [[2]], []], [0, None, []], [0, [row(1)], []], {}]
)
def test_partial_page_preserves_state(conn, bad):
    lobbies.persist(conn, {1: (6, [])})

    def reply(req):
        return httpx.Response(
            200, json=[0, [row(1)], []] if req.url.params["start"] == "0" else bad
        )

    with (
        httpx.Client(transport=httpx.MockTransport(reply)) as client,
        pytest.raises(ValueError),
    ):
        lobbies.persist(conn, snapshot(client, 1, 2))
    assert conn.exec_driver_sql("select state from live_match").scalar() == "live"


def test_partial_retry_reappearance_and_duplicate_delivery(conn):
    run = conn.exec_driver_sql
    assert lobbies.persist(conn, {i: (6, [123, 456]) for i in range(1, 5)}) == 0
    assert lobbies.persist(conn, {4: (6, [])}) == 3
    lease_id, ids = jobs.claim(conn)
    assert ids == [1, 2, 3]
    assert jobs.claim(conn)[1] == []
    result = {1: match(1), 3: dict(match(3), description="custom")}
    assert jobs.finish(conn, lease_id, ids, result) == 3
    assert jobs.finish(conn, lease_id, ids, result) == 0
    assert run("select id,state from live_match order by id").all() == [
        (1, "done"),
        (2, "pending"),
        (3, "ignored"),
        (4, "live"),
    ]
    assert run("select sum(games) from elo_stats where kind='maps'").scalar() == 1
    assert run("select sum(pairs) from matchup_stats").scalar() == 2
    run("update live_match set due=now() where state='pending'")
    lease, pending = jobs.claim(conn)
    assert pending == [2]
    lobbies.persist(conn, {2: (6, []), 4: (6, [])})
    assert jobs.finish(conn, lease, pending, {2: match(2)}) == 0
    assert run("select count(*) from game").scalar() == 1
    assert run("select count(*) from inbox").scalar() == 1


def test_expired_lease_and_sweep_race(conn):
    lobbies.persist(conn, {i: (6, []) for i in range(11, 23)})
    lobbies.persist(conn, {})
    lease_id, ids = jobs.claim(conn)
    assert len(ids) == 10
    assert len(jobs.claim(conn)[1]) == 2
    conn.exec_driver_sql("update live_match set due=now()")
    second, retry = jobs.claim(conn)
    assert ids == retry and lease_id != second
    assert jobs.finish(conn, lease_id, ids, {}) == 0
    assert ingest(conn, match(ids[0])) == "added"
    jobs.finish(conn, second, retry, {})
    assert (
        conn.exec_driver_sql(
            "select count(*) from live_match where state='done'"
        ).scalar()
        == 1
    )
    assert conn.exec_driver_sql("select count(*) from seat").scalar() == 2
    assert (
        conn.exec_driver_sql(
            "select sum(games) from elo_stats where kind='maps'"
        ).scalar()
        == 1
    )


def test_lookup_and_retry_limit(conn):

    def reply(req):
        assert req.url.path == "/community/leaderboard/getMatchHistory"
        assert req.url.params["title"] == "age2"
        assert req.url.params["matchIDs"] == "[1,2]"
        return httpx.Response(
            200, json={"result": {"code": 0}, "matchHistory": [match(1), match(99)]}
        )

    with httpx.Client(
        base_url=relic.COMMUNITY_URL, transport=httpx.MockTransport(reply)
    ) as client:
        assert set(relic.lookup(client, [1, 2])) == {1}
        with pytest.raises(ValueError):
            relic.lookup(client, list(range(11)))
    lobbies.persist(conn, {1: (6, [])})
    lobbies.persist(conn, {})
    for _ in range(jobs.MAX_ATTEMPTS):
        conn.exec_driver_sql("update live_match set due=now()")
        lease_id, ids = jobs.claim(conn)
        assert ids == [1]
        jobs.finish(conn, lease_id, ids, {})
    assert conn.exec_driver_sql("select state from live_match").scalar() == "failed"


def test_incomplete_details_then_complete(conn):
    lobbies.persist(conn, {1: (6, [])})
    lobbies.persist(conn, {})
    for details, state in [
        ({"id": 1}, "pending"),
        (dict(match(1), description=None), "pending"),
        (match(1), "done"),
    ]:
        conn.exec_driver_sql("update live_match set due=now()")
        lease, ids = jobs.claim(conn)
        jobs.finish(conn, lease, ids, {1: details})
        assert conn.exec_driver_sql("select state from live_match").scalar() == state


def test_broker_offline(conn, monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock

    lobbies.persist(conn, {1: (6, [])})
    lobbies.persist(conn, {})
    db = Mock()
    db.begin.return_value = nullcontext(conn)
    monkeypatch.setattr(jobs.download, "apply_async", Mock(side_effect=OSError()))
    jobs.dispatch(db)
    assert conn.exec_driver_sql(
        "select state='pending' and lease is null and due>now() from live_match"
    ).scalar()


def test_download_publishes_only_after_commit(conn, monkeypatch):
    from contextlib import contextmanager
    from unittest.mock import Mock

    lobbies.persist(conn, {1: (6, [])})
    lobbies.persist(conn, {})
    lease, ids = jobs.claim(conn)
    db = Mock()

    @contextmanager
    def begin():
        with conn.begin_nested():
            yield conn
            if fail:
                raise RuntimeError("rollback")

    db.begin = begin
    publish = Mock()
    monkeypatch.setattr(jobs, "database", lambda: db)
    monkeypatch.setattr(jobs, "lookup", lambda client, ids: {1: match(1)})
    monkeypatch.setattr(jobs, "publish_match_count", publish)
    fail = True
    with pytest.raises(RuntimeError, match="rollback"):
        jobs.download(lease, ids)
    publish.assert_not_called()
    fail = False
    assert jobs.download(lease, ids) == 1
    assert jobs.download(lease, ids) == 0
    publish.assert_called_once_with(db)
