from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy.exc import IntegrityError

from aoestats import patch_review, patches
from aoestats.db.summary import refresh
from aoestats.integrations import news
from aoestats.integrations.relic.lobbies import snapshot
from aoestats.matches.ingest import ingest
from aoestats.workers import collector, jobs, lobbies
from scripts.setup.bootstrap import seed_initial_patch

from .samples import match as ranked_match


def release(number, when):
    return {
        "number": number,
        "released": when.date(),
        "started_at": when,
        "description": f"Update {number}",
        "url": f"https://www.ageofempires.com/news/aoe2de-update-{number}/",
    }


def match(mid, when, mod, kind=6):
    data = ranked_match(mid)
    start = int(when.timestamp())
    data.update(
        startgametime=start,
        completiontime=start + 1200,
        gamemod_id=mod,
        matchtype_id=kind,
    )
    return data


def test_first_install_patch(conn):
    run = conn.exec_driver_sql
    seed_initial_patch(conn)
    start = datetime(2026, 10, 27, 17, 4, 41, tzinfo=UTC)
    row = run("select * from patch").one()
    assert row.number == 188329 and row.published and not row.auto_publish
    assert row.description == "Garrison survival fix"
    assert row.released == start.date() and row.started_at == start
    assert (
        row.url
        == "https://www.ageofempires.com/news/age-of-empires-ii-definitive-edition-update-188329/"
    )
    assert row.gamemod_id == 1824
    assert lobbies.checksums(conn) == (188329, 0)
    before = start - timedelta(seconds=1)
    assert patches.resolve_patch(conn, before, None) is None
    assert patches.resolve_patch(conn, before, 1824) == 188329
    assert patches.resolve_patch(conn, start, None) == 188329
    assert ingest(conn, match(1, start, 1824)) == "added"
    assert run("select patch from game").scalar_one() == 188329
    assert patch_review.detect(conn) == 0


def test_seed_preserves_existing_calendar_and_games(conn):
    run = conn.exec_driver_sql
    seed_initial_patch(conn)
    run("update patch set published=false, data_checksum=123")
    seed_initial_patch(conn)
    assert run("select published,data_checksum from patch").one() == (False, 123)
    run("update patch set number=12345, gamemod_id=null")
    seed_initial_patch(conn)
    assert run("select number from patch").scalar_one() == 12345
    run("delete from patch")
    assert ingest(conn, ranked_match()) == "added"
    seed_initial_patch(conn)
    assert run("select count(*) from patch").scalar_one() == 0


def test_news_feed_filtered_paged():
    def post(title, link="https://www.ageofempires.com/news/update/"):
        return {
            "title": {"rendered": title},
            "date_gmt": "2026-10-27T17:04:41",
            "link": link,
        }

    def reply(req):
        assert req.url.host == "www.ageofempires.com"
        assert req.url.params["search_columns[]"] == "post_title"
        title = "Age of Empires II: Definitive Edition &#8211; "
        pages = [
            [
                post(title + "Update 188329"),
                post(title + "Update Preview 125283"),
                post(title + "Minor Update 164900", "https://unrelated.test/news/"),
                post("Age of Empires III: Definitive Edition – Update 19777"),
            ],
            [post(title + "Hotfix 12345")],
        ]
        page = int(req.url.params["page"])
        return httpx.Response(
            200, headers={"X-WP-TotalPages": "2"}, json=pages[page - 1]
        )

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        assert [r["number"] for r in news.discover(client)] == [188329]
        results = news.discover(client, history=True)
        assert [r["number"] for r in results] == [188329, 12345]
        assert results[0]["started_at"] == datetime(2026, 10, 27, 17, 4, 41, tzinfo=UTC)
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=[]))
        ) as client,
        pytest.raises(ValueError, match="No numbered"),
    ):
        news.discover(client)


def test_reconcile_and_patch_boundaries(conn):
    run = conn.exec_driver_sql
    first = datetime(2023, 3, 15, 18, tzinfo=UTC)
    second = first + timedelta(days=18)
    both = [release(10000, first), release(10001, second)]
    # Feed precedes live matches.
    assert patches.reconcile(conn, both)["metadata"] == 2
    assert run("select count(*) from patch where published").scalar() == 0
    assert patches.resolve_patch(conn, first - timedelta(seconds=1), None) is None
    assert patches.resolve_patch(conn, first, None) == 10000
    assert patches.resolve_patch(conn, second, None) == 10001
    assert ingest(conn, match(1, first, 501)) == "added"
    refresh(conn)
    status = patches.reconcile(conn)
    assert status["inferred"] == status["published"] == 1
    # The build field supersedes the clock on both sides of a release.
    assert patches.resolve_patch(conn, second + timedelta(hours=1), 501) == 10000
    assert patches.resolve_patch(conn, second + timedelta(hours=1), 502) == 10001
    for mid, when, mod in [
        (2, second - timedelta(minutes=30), "502"),
        (3, second + timedelta(minutes=20), 501),
        (4, second + timedelta(minutes=10), 502),
    ]:
        assert ingest(conn, match(mid, when, mod)) == "added"
    refresh(conn)
    assert run("select patch from game where id='r:2'").scalar() == 10000
    status = patches.reconcile(conn, both)
    assert status == {
        "metadata": 0,
        "inferred": 1,
        "published": 1,
        "loaded": 0,
        "reassigned": 1,
    }
    assert run("select patch from game order by id").scalars().all() == [
        10000,
        10001,
        10000,
        10001,
    ]
    assert run("select gamemod_id from patch order by number").scalars().all() == [
        501,
        502,
    ]
    assert run(
        "select patch, sum(games) from elo_stats where kind='maps' group by 1 order by 1"
    ).all() == [(10000, 2), (10001, 2)]
    assert run("select game_count from stats_state").scalar() == 4
    version = run("select version from stats_state").scalar()
    assert not any(patches.reconcile(conn, both, backfill=True).values())
    assert run("select version from stats_state").scalar() == version
    assert patches.resolve_patch(conn, first, 502) == 10001
    with pytest.raises(IntegrityError), conn.begin_nested():
        run("update patch set gamemod_id=501 where number=10001")


def test_backfill_preserves_manual_and_historical_assignments(conn):
    run = conn.exec_driver_sql
    first = datetime(2023, 4, 1, 17, tzinfo=UTC)
    for mid in [1, 2]:
        assert ingest(conn, match(mid, first, 99)) == "added"
    run("update game set gamemod_id=null")
    run("update game set patch=10,patch_locked=true where id='r:1'")
    run(
        "insert into patch(number,released,published,description) values(10,'2023-03-01',true,'Original'),(11,'2023-04-01',false,'Reviewed')"
    )
    run(
        "insert into game(id,mode,gamemod_id,started) values ('t:3','tournament',750,'2023-04-02'),('c:4','custom',100,'2023-04-02')"
    )
    report = patches.reconcile(conn, [release(11, first)], backfill=True)
    assert report["loaded"] == 2
    assert report["inferred"] == 1
    assert run("select patch from game order by id").scalars().all() == [
        None,
        10,
        11,
        None,
    ]
    assert run(
        "select gamemod_id,description,published from patch where number=11"
    ).one() == (99, "Reviewed", False)
    assert run("select started_at from patch where number=11").scalar() == first
    patches.reconcile(
        conn,
        override={
            "number": 11,
            "published": True,
            "app_binary_checksum": 14,
            "data_checksum": -5,
        },
    )
    assert lobbies.checksums(conn) == (14, -5)


def test_controller_modes_and_tasks(conn):
    assert {15, 16}.issubset(collector.LADDERS)
    for kind in (66, 67, 68, 69):
        assert (
            ingest(conn, match(kind, datetime(2023, 4, 1, tzinfo=UTC), None, kind))
            == "added"
        )
    assert conn.exec_driver_sql(
        "select mode,count(*) from game group by mode order by mode"
    ).all() == [("co_random_map", 1), ("co_team_random_map", 3)]
    scheduled = jobs.app.conf.beat_schedule
    assert scheduled["match-patch-builds"]["task"] == jobs.sync_patches.name
    assert scheduled["official-patch-news"]["task"] == jobs.detect_patches.name


def test_lobby_build_checksums(monkeypatch):
    monkeypatch.setenv("APP_BINARY_CHECKSUM", "-1")
    monkeypatch.setenv("DATA_CHECKSUM", "123")

    def reply(req):
        assert req.url.params["binary"] == "777"
        assert req.url.params["data"] == "123"
        return httpx.Response(200, json=[[0], [], []])

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        assert snapshot(client, patch_checksums=(777, 101)) == {}


def test_late_release_rebuild_includes_pending_and_preserves_other_periods(conn):
    run = conn.exec_driver_sql
    first = datetime(2023, 3, 15, 18, tzinfo=UTC)
    second = first + timedelta(days=3)
    third = second + timedelta(days=2)
    patches.reconcile(conn, [release(10000, first), release(10001, second)])
    for i, when in enumerate((first, second, third)):
        ingest(conn, match(i, when, 500 + i))
    # The newest match is initially attributed to the most recent known release.
    refresh(conn)
    assert run("select patch from game where id='r:2'").scalar() == 10001
    original = run("select ctid from elo_stats where patch=10000 order by 1").all()
    ingest(conn, match(4, third + timedelta(hours=1), 502))
    assert patches.reconcile(conn, [release(10002, third)])["reassigned"] == 2
    assert not run("select count(*) from pending_game").scalar()
    assert run("select game_count from stats_state").scalar() == 4
    assert (
        run("select ctid from elo_stats where patch=10000 order by 1").all() == original
    )
    assert run(
        "select patch, sum(games) from elo_stats where kind='maps' group by 1 order by 1"
    ).all() == [(10000, 1), (10001, 1), (10002, 2)]

    def result():
        return (
            run("select * from elo_stats order by 1,2,3,4,5,6").all(),
            run("select * from matchup_stats order by 1,2,3,4,5,6").all(),
        )

    incremental = result()
    refresh(conn, full=True)
    assert result() == incremental


def test_only_approved_build_enters_calendar(conn, monkeypatch):
    when = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=1)
    monkeypatch.setattr(jobs, "fetch_releases", lambda: [release(10000, when)])
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    monkeypatch.setattr(patch_review, "lookup", lambda *_: {})

    class TestDB:
        def begin(self):
            from contextlib import nullcontext

            return nullcontext(conn)

    run = conn.exec_driver_sql
    monkeypatch.setattr(jobs, "database", TestDB)
    jobs.detect_patches.run()
    assert run("select number from patch_suggestion").scalar() == 10000
    run(
        "insert into patch(number,released,gamemod_id,published) values(9000,current_date-1,300,true)"
    )
    for mid, mod in [(1, 303), (2, 300), (3, 303), (4, 305)]:
        assert ingest(conn, match(mid, when, mod)) == "added"
    refresh(conn)
    jobs.sync_patches.run()
    jobs.sync_patches.run()
    assert run("select gamemod_id,status from patch_review order by 1").all() == [
        (303, "pending"),
        (305, "pending"),
    ]
    assert run("select distinct patch from game").scalar() == 9000
    assert run("select count(*) from patch").scalar() == 1
    run("update patch_review set status='dismissed' where gamemod_id=305")
    uid = run(
        "insert into users(steam_id) values('76561198000000000') returning id"
    ).scalar()
    run(
        """update patch_review r set status='approved',reviewed_by=%s,number=s.number,
        started_at=s.started_at,url=s.url,description=s.description from patch_suggestion s
        where gamemod_id=303""",
        (uid,),
    )
    jobs.sync_patches.run()
    assert run("select gamemod_id,published from patch where number=10000").one() == (
        303,
        True,
    )
    assert run("select patch from game where id='r:2'").scalar() == 9000
    assert run("select count(*) from game where patch=10000").scalar() == 3
    assert (
        run(
            "select sum(games) from elo_stats where kind='maps' and patch=10000"
        ).scalar()
        == 3
    )
    assert run(
        "select status from patch_review order by gamemod_id"
    ).scalars().all() == ["published", "dismissed"]


def test_existing_redux_upgrade(conn):
    from aoestats.db.schema import init

    run = conn.exec_driver_sql
    run("create schema legacy")
    run("create table legacy.web_match as select '1' game_id,1 patch_id")
    run(
        "create table legacy.web_patch as select 100 number,'https://www.ageofempires.com/news/100/'::text as url,'Original'::text as description"
    )
    run("drop table alembic_version")  # Simulate an unversioned installation.
    run("alter table game drop column patch_locked")
    run("alter table patch drop column url,drop column description")
    run("insert into patch(number,released,published) values(100,current_date,true)")
    run(
        "insert into game(id,mode,patch) values ('r:1','random_map',100),('r:2','random_map',100)"
    )
    init(conn)
    assert run("select patch_locked from game order by id").scalars().all() == [
        True,
        False,
    ]
    assert run("select url,description from patch").one() == (
        "https://www.ageofempires.com/news/100/",
        "Original",
    )
    run("update patch set description='Manual'")
    init(conn)
    assert run("select description from patch").scalar() == "Manual"


def test_two_releases_same_utc_day(conn):
    first = datetime(2023, 4, 3, 10, tzinfo=UTC)
    second = first + timedelta(hours=3)
    assert ingest(conn, match(1, first - timedelta(minutes=5), 101)) == "added"
    assert ingest(conn, match(2, second + timedelta(minutes=10), 102)) == "added"
    patches.reconcile(conn, [release(20000, first), release(20001, second)])
    assert conn.exec_driver_sql(
        "select number,gamemod_id from patch order by 1"
    ).all() == [(20000, 101), (20001, 102)]
    assert patches.resolve_patch(conn, second - timedelta(seconds=1), None) == 20000
    assert patches.resolve_patch(conn, second, None) == 20001
