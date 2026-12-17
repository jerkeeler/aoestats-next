"""Upgrade the application database and synchronize the civilization catalog."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.dialects.postgresql import insert

from aoestats.db.connection import engine
from aoestats.db.mastery import rebuild
from aoestats.db.models import catalog
from aoestats.matches.catalog import catalog_labels


def migration_config(connection):
    config = Config(Path(__file__).resolve().parents[2] / "alembic.ini")
    config.attributes["connection"] = connection
    return config


def init(c):
    command.upgrade(migration_config(c), "head")
    labels = catalog_labels()
    stmt = insert(catalog)
    changed = c.execute(
        stmt.on_conflict_do_update(
            index_elements=["id"],
            set_={"slug": stmt.excluded.slug},
            where=catalog.c.slug != stmt.excluded.slug,
        ).returning(catalog.c.id),
        [{"id": k, "slug": v} for k, v in labels.items()],
    ).first()
    if changed and c.exec_driver_sql("select game_count from stats_state").scalar():
        rebuild(c)
    c.exec_driver_sql("update stats_state set version=gen_random_uuid()")


if __name__ == "__main__":
    with engine().begin() as c:
        init(c)
