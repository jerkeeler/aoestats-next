import os

import sqlalchemy as sa


def engine():
    url = sa.engine.make_url(os.environ["DATABASE_URL"])
    return sa.create_engine(
        url.set(drivername="postgresql+psycopg"), hide_parameters=True
    )
