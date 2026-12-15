from aoestats.db.summary import refresh
from aoestats.matches.ingest import ingest

from .samples import match as ranked_match


def test_incremental_duration_and_state(conn):
    run = conn.exec_driver_sql
    refresh(conn, full=True)
    game = ranked_match()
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
