import os

from aoestats.integrations import private_request
from aoestats.integrations.relic.provider import require_provider
from aoestats.matches.catalog import is_ranked


def snapshot(client, page_size=200, max_pages=100, patch_checksums=(None, None)):
    if not 1 <= page_size <= 200:
        raise ValueError("Expected a page size from 1 to 200")
    binary, data_sum = [
        env if env != -1 or stored is None else stored
        for env, stored in zip(
            (
                int(os.getenv("APP_BINARY_CHECKSUM", "-1")),
                int(os.getenv("DATA_CHECKSUM", "-1")),
            ),
            patch_checksums,
            strict=True,
        )
    ]
    live = {}
    seen = set()
    provider = require_provider()
    for page in range(max_pages):
        with private_request("Lobby request failed"):
            data = provider.lobby_page(
                client, page * page_size, page_size, binary, data_sum
            )
        if (
            not isinstance(data, list)
            or len(data) < 3
            or not isinstance(data[1], list)
            or not isinstance(data[2], list)
        ):
            raise ValueError("Malformed lobby page")
        status = data[0]
        if isinstance(status, list) and status:
            status = status[0]
        if status != 0:
            raise ValueError("Lobby request rejected")
        rows = data[1]
        if len(rows) > page_size:
            raise ValueError("Unexpected lobby count")
        before = len(seen)
        for row in rows:
            if (
                not isinstance(row, list)
                or len(row) < 15
                or type(row[0]) is not int
                or row[0] <= 0
                or type(row[13]) is not int
            ):
                raise ValueError("Malformed lobby row")
            mid, kind = row[0], row[13]
            seen.add(mid)
            if not is_ranked(kind, row[5]):
                continue
            profiles = [p[1] for p in row[14] if type(p[1]) is int and p[1] > 0]
            live[mid] = (kind, profiles)
        if rows and len(seen) == before:
            raise ValueError("Non-advancing page")
        if len(rows) < page_size:
            return live
    raise ValueError("Lobby page limit reached")
