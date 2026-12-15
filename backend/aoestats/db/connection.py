import os

import sqlalchemy as sa


def engine():
    try:
        url = sa.engine.make_url(os.environ["DATABASE_URL"])
    except (ValueError, sa.exc.ArgumentError):
        # A missing host delimiter can make the parser report a password as a port.
        raise ValueError("Invalid DATABASE_URL") from None
    return sa.create_engine(
        url.set(drivername="postgresql+psycopg"), hide_parameters=True
    )
