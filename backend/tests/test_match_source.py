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
