from contextlib import nullcontext

import httpx

from aoestats.integrations import discord
from aoestats.patch_review import checksums, detect, publish


def test_discord_alert_and_edit_once(conn, monkeypatch):
    class DB:
        def begin(self):
            return nullcontext(conn)

    run = conn.exec_driver_sql
    run("""insert into game(id,mode,started,gamemod_id) values
        ('r:99','random_map',now(),101),
        ('r:100','team_random_map',now()-interval '2 hours',101),
        ('r:101','custom',now(),102),
        ('r:102','random_map',now()-interval '2 days',103)""")
    detect(conn)
    assert run("select match_id from patch_review").scalars().all() == [100]
    monkeypatch.setenv(
        "DISCORD_WEBHOOK_URL", "https://discord.com/api/webhooks/123/secret"
    )
    calls = []

    def mock(method, url, **kwargs):
        calls.append((method, url))
        payload = kwargs["json"]
        assert payload["allowed_mentions"] == {"parse": []}
        assert "secret" not in payload["content"]
        assert "/admin" not in payload["content"]
        assert "https://" not in payload["content"]
        assert "checksum" not in payload["content"]
        assert "Ranked match" not in payload["content"]
        if len(calls) == 1:
            return httpx.Response(429)
        return httpx.Response(200, json={"id": "44", **payload})

    monkeypatch.setattr(httpx, "request", mock)
    for _ in range(3):
        discord.deliver(DB())
    run("update patch_review set status='dismissed'")
    detect(conn)
    discord.deliver(DB())
    discord.deliver(DB())
    assert [m for m, _ in calls] == ["POST", "POST", "PATCH"]
    assert calls[-1][1].endswith("/messages/44")


def test_conflict_preserves_existing_release(conn):
    run = conn.exec_driver_sql
    run("insert into patch(number,released,published) values(12345,current_date,true)")
    uid = run(
        "insert into users(steam_id) values('76561198000000001') returning id"
    ).scalar()
    run(
        """insert into patch_review(status,number,url,started_at,reviewed_by)
        values('approved',12345,'',now(),%s)""",
        (uid,),
    )
    publish(conn)
    assert run("select status from patch_review").scalar() == "conflict"
    assert run("select started_at from patch").scalar() is None


def test_verify_checksum_pair():
    match = {
        "id": 1,
        "gamemod_id": 22,
        "gamemod": {"appbinarychecksum": -1, "datachecksum": 0},
    }
    assert checksums(match, 1, 22) == (-1, 0)
    assert checksums(match, 1, 23) is None
    assert checksums(match, 2, 22) is None
    match["gamemod"]["datachecksum"] = True
    assert checksums(match, 1, 22) is None


def test_patch_edit_renumbers_and_reassigns(conn):
    from aoestats.db.summary import refresh

    run = conn.exec_driver_sql
    run("""insert into patch(number,released,gamemod_id,published) values
        (12345,'2026-01-01',200,true),(12346,'2026-02-01',201,true)""")
    run(
        """insert into game(id,mode,started,patch,patch_locked,seconds,size,elo,mirror) values
        ('r:1','random_map','2026-02-02',12346,false,600,2,1400,false),
        ('r:2','random_map','2026-02-02',12346,true,600,2,1400,false),
        ('r:3','random_map','2026-02-05',12346,false,600,2,1400,false)"""
    )
    refresh(conn, full=True)
    uid = run(
        "insert into users(steam_id) values('76561198000000001') returning id"
    ).scalar()
    run(
        """insert into patch_edit(original_number,revision,number,started_at,gamemod_id,
       app_binary_checksum,data_checksum,url,description,published,reviewed_by)
       select number,xmin::text,12347,'2026-02-04',205,-45,123,'','Edited',false,%s
       from patch where number=12346""",
        (uid,),
    )
    publish(conn)
    assert run("select patch from game order by id").scalars().all() == [
        12345,
        12347,
        12347,
    ]
    assert run(
        "select patch,sum(games) from elo_stats where kind='maps' group by patch order by 1"
    ).all() == [(12345, 1), (12347, 2)]
    assert run(
        "select released::text,published,gamemod_id,app_binary_checksum,data_checksum,description from patch where number=12347"
    ).one() == ("2026-02-04", False, 205, -45, 123, "Edited")
    assert run("select count(*) from patch_edit").scalar() == 0
    run(
        """insert into patch_edit(original_number,revision,number,started_at,url,description,published,reviewed_by)
        values(12345,'stale',12345,now(),'','Should not overwrite',true,%s)""",
        (uid,),
    )
    publish(conn)
    assert run("select conflict from patch_edit").scalar()
    assert run("select description from patch where number=12345").scalar() == ""


def test_date_edit_changes_latest_mastery_without_moving_games(conn):
    from aoestats.db.summary import refresh

    run = conn.exec_driver_sql
    run("""insert into patch(number,released,published) values
        (12345,'2026-01-01',true),(12346,'2026-02-01',true)""")
    run("""insert into game(id,mode,started,patch,patch_locked,seconds,size,mirror)
        select number::text,'random_map',released,number,true,600,2,false from patch""")
    run(
        "insert into seat(game,profile_id,civ,won) select id,1,'redux:15',true from game"
    )
    refresh(conn, full=True)
    query = "select distinct patch from mastery_summary where patch is not null"
    assert run(query).scalar_one() == 12346
    run("insert into users(steam_id) values('76561198000000001')")
    run(
        """insert into patch_edit(original_number,revision,number,started_at,url,description,published,reviewed_by)
        select number,xmin::text,number,'2026-03-01','','',true,(select id from users)
        from patch where number=12345"""
    )
    publish(conn)
    assert run(query).scalar_one() == 12345
    assert run("select count(*) from game where patch::text=id").scalar_one() == 2
