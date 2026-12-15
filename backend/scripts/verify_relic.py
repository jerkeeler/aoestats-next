"""Live, read-only smoke check of the AoM Stats paths on the Age II community API."""

import json

import httpx

from aoestats.integrations.relic.client import (
    COMMUNITY_URL,
    LEADERBOARD,
    PROFILE_HISTORY,
    RECENT_HISTORY,
    request,
)
from aoestats.matches.catalog import is_ranked
from aoestats.matches.parsing import parse


def verify(client):
    from aoestats.integrations.relic.provider import require_provider

    require_provider()
    board = request(client, LEADERBOARD, leaderboard_id=3, start=1, count=1)
    profile = board["statGroups"][0]["members"][0]["profile_id"]
    recent = request(client, RECENT_HISTORY, profile_ids=json.dumps([profile]))[
        "matchHistoryStats"
    ]
    original = request(client, PROFILE_HISTORY, profile_id=profile)["matchHistoryStats"]
    ids = {row["id"] for row in original}
    common = [row for row in recent if row["id"] in ids]
    # A new game can land between the two history requests.
    match = next(
        row for row in common if is_ranked(row["matchtype_id"], row["description"])
    )
    detail = request(
        client, "leaderboard/getMatchHistory", matchIDs=json.dumps([match["id"]])
    )["matchHistory"]
    if len(detail) != 1 or parse(detail[0]) != parse(match):
        raise ValueError("Ranked match differs between recent history and match lookup")
    print(
        f"Leaderboard OK. Batched {len(recent)}, Redux {len(original)}, shared {len(common)}. Match lookup OK."
    )


if __name__ == "__main__":
    with httpx.Client(base_url=COMMUNITY_URL, timeout=20) as client:
        verify(client)
