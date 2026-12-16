import os

import psycopg
import pytest

from aoestats.matches.ingest import ingest
from aoestats.matches.parsing import parse
from scripts.migration.migrate import archive, project
from scripts.migration.recover import query

from .samples import sample


def test_changelog_upgrade_keeps_date_and_changes(conn):
    from aoestats.db.schema import init

    run = conn.exec_driver_sql
    run("drop table alembic_version")  # Simulate an unversioned installation.
    run("alter table news add column version text")
    run("""insert into news(version,released,changes)
        values('Old heading','2026-10-27','{"changes":["First","Second"]}')""")
    init(conn)
    entry = run("select * from news").mappings().one()
    assert "version" not in entry
    assert entry["released"].isoformat() == "2026-10-27"
    assert entry["changes"] == {"changes": ["First", "Second"]}


def test_no_custom(conn):
    m = sample()
    assert ingest(conn, dict(m, description="custom")) == "skipped"
    assert ingest(conn, dict(m, matchtype_id=0)) == "skipped"
    assert conn.exec_driver_sql("select count(*) from inbox").scalar() == 0


def test_relic(conn):
    m = sample()
    assert ingest(conn, m).startswith("held")
    m["matchhistoryreportresults"].append(
        {"profile_id": 7002, "civilization_id": 555, "teamid": 1, "resulttype": 0}
    )
    row, players = parse(m)
    assert row["map"] == "arabia" and row["elo"] == 2746.5
    assert ingest(conn, m) == "added"
    assert ingest(conn, m) == "existing"
    assert conn.exec_driver_sql("select count(*) from seat").scalar() == 2
    assert conn.exec_driver_sql("select problem from inbox").scalar() is None
    assert players[1]["civ"] == "age2-original:555"


@pytest.mark.parametrize("older", [False, True])
def test_archive_and_project(conn, older):
    with psycopg.connect(os.environ["DATABASE_URL"]) as src:
        # The source shape exists only in this test transaction.
        src.execute("""
        create table web_patch as select 1 id,101 number,current_date release_date,true published,
          'https://www.ageofempires.com/news/101/'::text as url,'Patch 101'::text as description;
        create table web_grouping as select 1 id,'random_map'::text as name;
        create table web_match as select 1 id,'99' game_id,now() started_timestamp,interval '20 minutes' duration,
        1000.5 avg_elo,'arabia' map,false mirror,true replay_enhanced,2 num_players,1 patch_id,1 grouping_id;
        create table web_matchplayer(match_id int,civ_val int,team int,winner bool,old_rating int,raw_profile_id bigint,replay_summary_raw jsonb);
        insert into web_matchplayer values(1,5,1,true,900,4,'{"x":1}'),(1,900,2,false,1101,2,'{}');
        create table web_tournament as select 1 id,'cup' slug,'Cup' as name,current_date start_date,'EU' as location,
        500 prize_pool,101 patch_number,true published,true published_main_event;
        create table web_tournamentstats as select 1 tournament_id,'all' stage,'{}'::jsonb civ_picks_raw,'{}'::jsonb map_picks_raw;
        create table web_series as select 1 id,1 tournament_id,now() started_timestamp,'group' stage,'Semis' as name;
        create table web_tournamentmatch as select 1 id,'99' game_id,1 series_id,'arena' map,2 num_players;
        create table web_tournamentparticipant as select 2 id,'Alex' as name;
        create table web_tournamentmatchplayer as select 1 match_id,2 tournament_participant_id,'A' as name,5 civ_val,1 team,true winner;
        create table web_changelogitem as select 1 id,'v1' as version,now() change_time,'{"changes":[]}'::jsonb changes_raw;
        create table web_rawrelicmatch as select 1 id,101 match_id,6 match_type_id,1680552897 start_game_time,
        1680554736 completion_time,'AUTOMATCH' description,'ranked' as fixture,'Arabia.rms' map_name,null::int processed_match_id,false duplicate,'a'||chr(10)||'b' as notes;
        """)
        src.execute(
            "create table web_rawrelicmatchplayer(match_id int,profile_id int,old_rating int,civ_id int,team_id int,result_type int)"
        )
        src.execute(
            "insert into web_rawrelicmatchplayer values (1,45,800,555,1,1),(1,46,899,1,2,0)"
        )

        if older:
            src.execute("""
                alter table web_match drop column replay_enhanced;
                alter table web_patch drop column url, drop column description;
                alter table web_matchplayer drop column raw_profile_id, drop column replay_summary_raw;
                alter table web_rawrelicmatch drop column description;
            """)

        class Snapshot:
            class info:
                dbname = "fixture"

            def execute(self, sql, *args):
                if str(sql).startswith("set transaction"):
                    return
                return src.execute(sql, *args)

            def cursor(self):
                return src.cursor()

        try:
            archive(Snapshot(), conn.connection.driver_connection)
            project(conn)
        finally:
            src.rollback()
    run = conn.exec_driver_sql
    assert run("select notes from legacy.web_rawrelicmatch").scalar() == "a\nb"
    assert run("select seconds from game where id='r:99'").scalar() == 1200
    assert run("select patch_locked from game where id='r:99'").scalar()
    assert run("select url,description from patch where number=101").one() == (
        ("", "")
        if older
        else (
            "https://www.ageofempires.com/news/101/",
            "Patch 101",
        )
    )
    assert run("select replay_enhanced from game where id='r:99'").scalar() is (
        None if older else True
    )
    assert run(
        "select profile_id,replay_summary from seat where won and game='r:99'"
    ).one() == ((None, None) if older else (4, '{"x": 1}'))
    assert run("select participant from seat where game='t:99'").scalar() == "Alex"
    assert ingest(conn, dict(conn.execute(query).mappings().one())) == (
        "skipped" if older else "added"
    )
    if not older:
        assert conn.execute(query).first() is None
    lookup = "select slug from seat left join catalog on civ=catalog.id where civ='redux:900'"
    assert run(lookup).scalar_one() is None
    run("insert into catalog values ('redux:900','newcomers')")
    assert run(lookup).scalar_one() == "newcomers"
