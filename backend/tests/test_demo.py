from datetime import UTC, datetime, timedelta

from scripts.setup.demo import game_start, seed


def test_demo_dates_cover_history_and_recent_activity():
    now = datetime(2026, 12, 16, 1, 30, tzinfo=UTC)
    assert game_start(0, now) == datetime(2025, 1, 1, tzinfo=UTC)
    assert game_start(8, now) == datetime(2025, 9, 1, tzinfo=UTC)
    recent = [game_start(i, now) for i in range(9008, 18000, 9)]
    assert min(recent).date() == now.date() - timedelta(days=89)
    assert max(recent) <= now
    assert len({start.hour for start in recent}) == 24


def test_demo_seed_populates_activity(conn):
    seed(conn)
    run = conn.exec_driver_sql
    assert run("select count(*),count(started) from game").one() == (21016, 21000)
    assert run("""select count(*) from mastery_summary
        where patch is null and first_day is null
          and band=1 and games>=200 and players>=50""").scalar() > 10
    assert (
        run("""select count(*) from mastery_summary
        where patch is null and first_day is null
          and name in ('britons','franks') and players>=50 and games>=200""").scalar()
        == 8
    )
    assert run("""select sum(games),sum(ranked) from game_hour
        where day >= (now() at time zone 'UTC')::date - 89""").one() == (1000, 1000)
