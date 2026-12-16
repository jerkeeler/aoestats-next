"""Use the bootstrap transaction when supplied, or the same engine for the CLI."""

from alembic import context

from aoestats.db.connection import engine
from aoestats.db.models import meta


def migrate(connection):
    # Serialize even the initial version-table check with other deployments.
    connection.exec_driver_sql("select pg_advisory_xact_lock(491725)")
    connection.exec_driver_sql("select pg_advisory_xact_lock(491721)")
    context.configure(connection=connection, target_metadata=meta)
    context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is None:
    with engine().begin() as connection:
        migrate(connection)
else:
    migrate(connection)
