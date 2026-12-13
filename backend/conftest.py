import pytest

from db import engine, init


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

    import match_source
    from db import root

    fixture = runpy.run_path(str(root.parent / "tests/live/aoestats_provider.py"))
    monkeypatch.setattr(match_source, "provider", SimpleNamespace(**fixture))
