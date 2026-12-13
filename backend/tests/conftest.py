import pytest

from aoestats.db.connection import engine
from aoestats.db.schema import init


@pytest.fixture()
def conn():
    db = engine()
    if not db.url.database.endswith("_test"):
        pytest.fail("Set DATABASE_URL to dedicated *_test")
    with db.connect() as c:
        init(c)
        yield c
        c.rollback()


@pytest.fixture(autouse=True)
def synthetic_provider(monkeypatch):
    import runpy
    from types import SimpleNamespace

    from aoestats.integrations.relic import provider as match_source

    from .samples import FIXTURES

    fixture = runpy.run_path(str(FIXTURES / "aoestats_provider.py"))
    monkeypatch.setattr(match_source, "provider", SimpleNamespace(**fixture))
