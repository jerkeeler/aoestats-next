import pytest

from aoestats.integrations.relic import provider as match_source
from aoestats.matches.ingest import ingest

from .samples import match


def test_public_stub(monkeypatch, conn):
    monkeypatch.setattr(match_source, "provider", None)
    with pytest.raises(RuntimeError, match="unavailable"):
        ingest(conn, match(100))
    assert conn.exec_driver_sql("select count(*) from game").scalar() == 0


def test_mismatched_provider(monkeypatch):
    monkeypatch.setattr(match_source, "provider", object())
    with pytest.raises(RuntimeError, match="version 1"):
        match_source.require_provider()


def test_rejected_field_held_for_retry(conn):
    m = match(100)
    m["fixture"] = "invalid"
    assert ingest(conn, m) == "held ValueError: Invalid match settings"
    assert conn.exec_driver_sql("select count(*) from game").scalar() == 0
    assert ingest(conn, match(100)) == "added"


def test_invalid_match_does_not_copy_profile_values_to_counters(conn):
    m = match(201)
    m["matchhistoryreportresults"][0]["profile_id"] = 987650
    assert ingest(conn, m) == "held KeyError"


def test_opaque_provider_data_never_saved(conn):
    m = match(301)
    m.update(
        original={"fixture": "ranked", "data": "private"},
        replay="opaque",
        gamemod_id="101",
        gamemod={"data": "secret"},
    )
    assert ingest(conn, m) == "added"
    assert conn.exec_driver_sql("select payload from inbox").scalar_one() == {
        "gamemod_id": 101
    }
    m.update(id=302, original={"fixture": "invalid"})
    assert ingest(conn, m).startswith("held")
    assert (
        conn.exec_driver_sql("select payload from inbox where id='302'").scalar_one()
        == {}
    )
    m.update(id="invalid id")
    assert ingest(conn, m) == "skipped"
    assert conn.exec_driver_sql("select count(*) from inbox").scalar_one() == 2


def test_retry_refetches_only_held_ids_and_preserves_history(conn, monkeypatch):
    from contextlib import nullcontext

    from scripts import history

    class DB:
        def begin(self):
            return nullcontext(conn)

        connect = begin

    run = conn.exec_driver_sql
    run("""insert into inbox(id,payload,problem) values
        ('100','{"legacy":true}','held'),('101','{}','held'),
        ('102','{}',null),('103','{}','held'),('unknown','{}','held')""")
    calls = []

    def fetch(client, ids):
        calls.append(ids)
        return {100: match(100), 103: match(103)}

    monkeypatch.setattr(history, "lookup", fetch)
    monkeypatch.setattr(history, "BATCH", 2)
    monkeypatch.setattr(history.time, "sleep", lambda s: None)
    counts = history.retry_held(DB(), None)
    assert calls == [[100, 101], [103]]
    assert counts == {"added": 2, "unavailable": 1, "invalid_id": 1}
    assert run("select payload,problem from inbox where id='100'").one() == (
        {"legacy": True},
        None,
    )
    assert run(
        "select id from inbox where problem is not null order by id"
    ).scalars().all() == ["101", "unknown"]
