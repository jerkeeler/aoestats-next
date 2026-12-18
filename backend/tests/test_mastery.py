from contextlib import nullcontext
from datetime import timedelta
from types import SimpleNamespace

import pytest
from alembic import command

from aoestats.db.mastery import REPORTED, rebuild
from aoestats.db.schema import init, migration_config
from aoestats.db.summary import refresh
from aoestats.patches import reconcile
from aoestats.workers import jobs


def history(c):
    run = c.exec_driver_sql
    run("set local timezone='America/New_York'")
    run("insert into catalog values ('old','franks'),('new','franks')")
    run("insert into patch(number,published) values (1,true),(2,true),(3,false)")
    run("""insert into game(id,mode,patch,started,map,elo,mirror,size,seconds)
        select i::text,'random_map',case when i<0 then 3 when i<5 then 1 else 2 end,
        '2026-01-01 00:00+00'::timestamptz+i*interval '1 day',
        case when i<5 then 'arena' else 'arabia' end,1199.5,i=0,2,300
        from generate_series(-1,11) i""")
    run("""insert into seat(game,profile_id,civ,won)
        select id,p,case when patch=1 then 'old' else 'new' end,p=1
        from game cross join generate_series(1,2) p""")
    run("""insert into seat(game,profile_id,civ,won) values
        ('0',null,'old',true),('0',0,'old',false),('0',1,'unmapped',true)""")
    refresh(c, full=True)


def test_history_before_filters_and_player_clustered_intervals(conn):
    history(conn)
    run = conn.exec_driver_sql
    assert run("select count(*) from mastery_pick").scalar_one() == 24
    selected = """select band,games,wins,players,margin from published.mastery(
        'franks',2,'2026-01-06','2026-01-11','arabia',1199,1200,false) order by band"""
    assert run(selected).all() == [(1, 12, 6, 2, 98)]
    assert not run(selected.replace("1199", "1200")).all()
    assert not run(selected.replace("arabia", "arena")).all()
    assert not run(selected.replace("franks", "mayans")).all()
    assert (
        run("""select band,games,players from published.mastery(
        null,null,null,null,null,null,null,true) order by band""").all()
        == [(0, 2, 2), (1, 22, 2)]
    )
    for number in [None, 2]:
        default = run(
            """select name,band,games,wins,players,margin,gap_margin,classified,classified_players,specialists from mastery_summary
            where patch is not distinct from %s order by band""",
            (number,),
        ).all()
        assert (
            default
            == run(
                """select * from published.mastery(
            null,%s,null,null,null,null,null,false) order by band""",
                (number,),
            ).all()
        )
    reconcile(conn, override={"number": 1, "published": False}, infer=False)
    assert run("select max(prior) from mastery_pick").scalar_one() == 6
    assert (
        run("select sum(games) from mastery_summary where patch is null").scalar_one()
        == 14
    )


def test_upgrade_and_daily_rebuild_with_late_game(conn, monkeypatch):
    history(conn)
    run = conn.exec_driver_sql
    config = migration_config(conn)
    command.downgrade(config, "0003")
    run("insert into pending_game values ('1')")
    init(conn)
    before = run("select mastery_at from stats_state").scalar_one()
    assert before and run("select count(*) from mastery_pick").scalar_one() == 22
    init(conn)
    refresh(conn)
    assert run("select mastery_at from stats_state").scalar_one() == before
    assert (
        run(
            "select prior from mastery_pick where day='2026-01-06' limit 1"
        ).scalar_one()
        == 4
    )
    monkeypatch.setattr(
        jobs, "database", lambda: SimpleNamespace(begin=lambda: nullcontext(conn))
    )
    assert (
        jobs.app.conf.beat_schedule["civilization-mastery"]["task"] == jobs.mastery.name
    )
    jobs.mastery.run()
    assert (
        run(
            "select prior from mastery_pick where day='2026-01-06' limit 1"
        ).scalar_one()
        == 5
    )
    assert run("select mastery_at from stats_state").scalar_one() > before
    with pytest.raises(RuntimeError), conn.begin_nested():
        run("delete from seat")
        rebuild(conn)
        raise RuntimeError("interrupted")
    assert run("select count(*) from mastery_pick").scalar_one() == 24


def test_exclude_unsupported_games_and_equal_starts(conn):
    history(conn)
    run = conn.exec_driver_sql
    run("update game set mode='team_random_map' where id='1'")
    run("update game set started=null where id='2'")
    run("update game set seconds=299 where id='3'")
    run("update game set started='2026-01-01 00:00+00' where id='4'")
    run("update game set size=4 where id='5'")
    run("update game set seconds=10801 where id='6'")
    run("update game set seconds=10800 where id='7'")
    rebuild(conn)
    assert run(
        "select prior from mastery_pick where profile_id=1 order by day"
    ).scalars().all() == [0, 0, 2, 3, 4, 5, 6]


def test_upgrade_recounts_history_past_the_old_cap(conn):
    run = conn.exec_driver_sql
    run("insert into catalog values ('old','franks')")
    run("""insert into game(id,mode,started,mirror,size,seconds)
        select i::text,'random_map','2026-01-01 00:00+00'::timestamptz+i*interval '1 day',
               false,2,600 from generate_series(0,52) i""")
    run("""insert into seat(game,profile_id,civ,won)
        select id,1,'old',true from game""")
    refresh(conn, full=True)
    config = migration_config(conn)
    command.downgrade(config, "0004")
    run("""insert into mastery_pick(civ,profile_id,day,won,prior)
        select 'franks',1,started::date,true,least(id::int,10) from game""")
    command.upgrade(config, "head")
    assert (
        run("""select band,games from mastery_summary
        where patch is null order by band""").all()
        == [(0, 1), (1, 20), (2, 30), (3, 2)]
    )
    assert (
        run("""select band,games from published.mastery(
        'franks',null,'2026-02-20',null,null,null,null,false) order by band""").all()
        == [(2, 1), (3, 2)]
    )


def test_specialization_uses_only_prior_90_days_across_filters(conn):
    run = conn.exec_driver_sql
    run(
        "insert into catalog values ('old','franks'),('new','franks'),('other','britons')"
    )
    run("insert into patch(number,published) values (1,true),(2,true)")
    run("""insert into game(id,mode,patch,started,map,elo,mirror,size,seconds)
        select i::text,'random_map',case when i<0 then 1 else 2 end,
        '2026-04-01 00:00+00'::timestamptz +
          (case when i=-21 then -91 when i=-20 then -90 else least(i,0) end)*interval '1 day',
        case when i<0 then 'arena' else 'arabia' end,1200,i<0,2,600
        from generate_series(-21,1) i""")
    # At the boundary player 1 has 10/20, player 2 has 9/20 and player 3 only 19 games.
    run("""insert into seat(game,profile_id,civ,won)
        select id,p,case when patch=2 then 'new' when id::int<=-10-p then 'old' else 'other' end,p=1
        from game cross join generate_series(1,3) p where not (p=3 and id='-20')""")
    rebuild(conn)
    assert (
        run("""select profile_id,specialist from mastery_pick where patch=2
                  group by 1,2 order by 1""").all()
        == [(1, True), (2, False), (3, None)]
    )
    assert (
        run("""select classified,classified_players,specialists from published.mastery(
        'franks',2,null,null,'arabia',null,null,false)""").one() == (4, 2, 2)
    )


def test_gap_variance_counts_shared_players_once(conn):
    run = conn.exec_driver_sql
    run("""insert into mastery_pick(civ,profile_id,day,mirror,won,prior,specialist)
        select 'franks',p,current_date,false,won,n,true from (values
          (1,true,0),(2,false,0),(1,true,1),(2,false,1),(1,false,21),(3,true,21)
        ) as v(p,won,n)""")
    rows = run(
        """select band,margin,gap_margin,classified,classified_players from
        published.mastery(null,null,null,null,null,null,null,false) order by band"""
    ).all()
    assert rows[0] == (0, 98, None, 6, 3)
    assert rows[1] == (1, 98, 0, 6, 3)
    # Player residual differences are -0.5, 0.25 and 0.25. Apply the 3/2 correction.
    assert rows[2] == (2, 98, 147, 6, 3)


def test_default_dates_store_today_and_tomorrow_with_the_dated_query(conn):
    run = conn.exec_driver_sql
    run("insert into catalog values ('old','franks')")
    run("""insert into game(id,mode,started,mirror,size,seconds)
        select i::text,'random_map',
               ((now() at time zone 'UTC')::date - i) at time zone 'UTC',false,2,600
        from generate_series(0,91) i""")
    run("insert into seat(game,profile_id,civ,won) select id,1,'old',true from game")
    refresh(conn, full=True)
    today = run("select (now() at time zone 'UTC')::date").scalar_one()
    windows = [
        (last - timedelta(days=89), last) for last in (today, today + timedelta(days=1))
    ]
    stored = "select distinct first_day,last_day from mastery_summary order by 2"
    assert run(stored).all() == [*windows, (None, None)]
    fields = ",".join(REPORTED)
    for window, games in zip(windows, (90, 89)):
        rows = run(
            f"""select {fields} from mastery_summary
            where patch is null and first_day=%s and last_day=%s order by band""",
            window,
        ).all()
        assert sum(row.games for row in rows) == games
        assert (
            rows
            == run(
                """select * from published.mastery(
            null,null,%s,%s,null,null,null,false) order by band""",
                window,
            ).all()
        )
    undated = "select sum(games) from mastery_summary where first_day is null"
    assert run(undated).scalar_one() == 92
    config = migration_config(conn)
    command.downgrade(config, "0006")
    assert run("select sum(games) from mastery_summary").scalar_one() == 92
    init(conn)
    assert run(stored).all() == [*windows, (None, None)]
    assert run(undated).scalar_one() == 92
