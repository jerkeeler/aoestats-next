"""Community API requests, retry pacing and batched history lookups."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import httpx

from aoestats.integrations.relic.provider import require_provider

BATCH = 10
# https://librematch.github.io/wiki/rlink/
COMMUNITY_URL = "https://aoe-api.worldsedgelink.com/community/"
TITLE = "age2"
LEADERBOARD = "leaderboard/getLeaderBoard2"
RECENT_HISTORY = "leaderboard/getRecentMatchHistory"
PROFILE_HISTORY = "leaderboard/getRecentMatchHistoryByProfileId"


def request(client, path, **params):
    provider = require_provider()
    try:
        response = provider.community(client, path, dict(title=TITLE, **params))
        response.raise_for_status()
        data = response.json()
        code = data["result"]["code"]
    except (httpx.HTTPError, RuntimeError, ValueError, OSError, KeyError, TypeError):
        # Provider and HTTP errors can contain URLs, headers and response bodies.
        raise RuntimeError("Relic request failed") from None
    if code != 0:
        raise RuntimeError("Relic rejected request")
    return data


gate = Lock()


def fetch(client, path, **params):
    for attempt in range(4):
        with gate:
            time.sleep(0.25)
        try:
            return request(client, path, **params)
        except (RuntimeError, ValueError, OSError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def histories(client, changed):
    def batch(ids):
        result = fetch(
            client,
            RECENT_HISTORY,
            profile_ids=json.dumps(ids, separators=(",", ":")),
        )
        return ids, result["matchHistoryStats"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        # Bound in-flight response bodies as well as request concurrency.
        for offset in range(0, len(changed), 20):
            group = changed[offset : offset + 20]
            yield from pool.map(
                batch, [group[i : i + 5] for i in range(0, len(group), 5)]
            )


def lookup(client, ids):
    if not 0 < len(ids) <= BATCH:
        raise ValueError("Invalid match batch")
    data = request(
        client,
        "leaderboard/getMatchHistory",
        matchIDs=json.dumps(ids, separators=(",", ":")),
    )
    return {int(m["id"]): m for m in data["matchHistory"] if int(m["id"]) in ids}
