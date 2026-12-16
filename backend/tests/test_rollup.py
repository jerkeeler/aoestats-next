from aoestats.db.schema import init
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
    run("drop table alembic_version")
    run("alter table elo_stats drop column duration_sum")
    run("alter table stats_state drop column game_count,drop column updated_at")
    init(conn)
    refresh(conn)
    assert run(state).one().game_count == 2
    assert (
        run("select sum(duration_sum) from elo_stats where kind='maps'").scalar()
        == run("select sum(seconds) from game").scalar()
    )


def test_exact_bands(conn):
    conn.exec_driver_sql(
        """insert into game(id,mode,map,mirror,seconds,size,elo)
    values ('a','random_map','arena',false,600,2,999.5),('b','random_map','arena',false,600,2,1000),
    ('c','random_map','arena',false,600,2,1000.25),('d','custom','arena',false,600,2,999),
    ('e','random_map','arena',true,600,2,1200),('f','random_map','arena',false,100,2,999)"""
    )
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


def test_ranked_blocks_follow_rollup_and_patch_replacement(conn):
    from aoestats.db.ranked import GAME, SEAT

    run = conn.exec_driver_sql
    refresh(conn, full=True)
    for i, elo in enumerate([1000, 1000.25]):
        run(
            """insert into game(id,mode,map,patch,mirror,seconds,size,elo)
               values (%s,'random_map',%s,1,false,625.5,2,%s)""",
            (str(i), f"map{i}", elo),
        )
        run(
            """insert into seat(game,civ,team,won)
               values (%s,'A',0,true),(%s,'B',2,false)""",
            (str(i), str(i)),
        )
        run("insert into pending_game values (%s)", (str(i),))
        refresh(conn)
        row = run("select * from ranked_block").one()
        if i == 0:
            original = row.id
        else:
            assert row.id != original
        # Publishing games doesn't rebuild the catch-up job's mode list.
        assert run("select ranked_modes from stats_state").scalar() == []
    assert row.maps == ["map0", "map1"]
    offset = 0
    for elo in [1000, 1001]:
        rating, seconds, index, mirror, count = GAME.unpack_from(row.data, offset)
        assert (rating, seconds, index, mirror, count) == (elo, 625.5, elo - 1000, 0, 2)
        offset += GAME.size
        players = []
        for _ in range(count):
            civ, team, won = SEAT.unpack_from(row.data, offset)
            players.append((row.civs[civ], team, won))
            offset += SEAT.size
        assert {side for _, side, _ in players} == {1, 2}
        assert {(civ, won) for civ, _, won in players} == {("A", 1), ("B", 0)}
    assert offset == len(row.data)
    run("update game set patch=2 where id='1'")
    refresh(conn, affected={1, 2})
    assert run("select patch, maps from ranked_block order by patch").all() == [
        (1, ["map0"]),
        (2, ["map1"]),
    ]


def test_daily_block_upgrade_and_late_arrivals(conn):
    run = conn.exec_driver_sql
    run("set local timezone='America/New_York'")
    run("""insert into game(id,mode,patch,map,seconds,size,started) values
        ('a','random_map',1,'arena',400,2,'2024-12-31 23:59:59.999+00'),
        ('b','random_map',1,'arabia',400,2,'2025-01-01 00:00:00+00'),
        ('c','random_map',1,'nomad',400,2,null)""")
    run("""insert into seat(game,civ,team) select id,'A',team
        from game cross join generate_series(1,2) team""")
    refresh(conn, full=True)
    # Simulate an existing installation with undated blocks and a pending game.
    run("drop table alembic_version")
    run("alter table ranked_block drop column day")
    run("alter table stats_state drop column ranked_days")
    run("""insert into game(id,mode,patch,map,seconds,size,started)
        values ('late','random_map',1,'hideout',400,2,'2024-12-31 19:01:00-05')""")
    run("insert into seat(game,civ,team) values ('late','A',1),('late','B',2)")
    run("insert into pending_game values ('late')")
    init(conn)
    blocks = "select day,maps from ranked_block order by day"
    assert run(blocks).all() == [
        (20088, ["arena"]),
        (20089, ["arabia"]),
        (None, ["nomad"]),
    ]
    ids = "select id from ranked_block order by day"
    before = run(ids).all()
    init(conn)
    assert run(ids).all() == before
    refresh(conn)
    assert run(blocks).all() == [
        (20088, ["arena"]),
        (20089, ["arabia", "hideout"]),
        (None, ["nomad"]),
    ]
    after = run(ids).all()
    assert after[1] != before[1] and after[::2] == before[::2]
    assert run("select game_count from stats_state").scalar() == 4
