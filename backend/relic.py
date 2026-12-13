"""Fetch Age II history, preserving rejected payloads for later reprocessing."""

import argparse
import re
import time
import tomllib
from datetime import UTC, datetime

import httpx
import sqlalchemy as sa

from db import configs, engine, game, insert, namespace, raw, root, seat
from match_source import match_settings, require_provider
from patches import resolve_patch

# https://librematch.github.io/wiki/rlink/
COMMUNITY_URL = "https://aoe-api.worldsedgelink.com/community/"
TITLE = "age2"
LEADERBOARD = "leaderboard/getLeaderBoard2"
RECENT_HISTORY = "leaderboard/getRecentMatchHistory"
PROFILE_HISTORY = "leaderboard/getRecentMatchHistoryByProfileId"

modes = {
    i: k
    for k, v in tomllib.loads((root / "relic_match_types.toml").read_text())[
        "match_types"
    ].items()
    if not k.startswith("ror_")
    for i in v["match_type_ids"]
}


def parse(m):
    start = datetime.fromtimestamp(m["startgametime"], UTC)
    conf = next(
        x
        for x in reversed(configs)
        if "effective_start" not in x or x["effective_start"] <= start.date()
    )
    mode = modes[m["matchtype_id"]]
    speed, name = match_settings(m)
    name = name or m["mapname"].split(".")[0]
    name = re.sub(r"^Dlc\d?", "", name)
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name).lower().replace(" ", "_")
    gid = "r:" + str(m["id"])
    ratings = {p["profile_id"]: p["oldrating"] for p in m["matchhistorymember"]}
    players = [
        {
            "game": gid,
            "civ": namespace(conf) + str(p["civilization_id"]),
            "team": p["teamid"],
            "won": p["resulttype"] == 1,
            "rating": ratings[p["profile_id"]],
            "profile_id": p["profile_id"],
        }
        for p in m["matchhistoryreportresults"]
    ]
    if (
        len(players) < 2
        or len(players) != len(ratings)
        or {p["resulttype"] for p in m["matchhistoryreportresults"]} != {0, 1}
        or m["completiontime"] <= m["startgametime"]
    ):
        raise ValueError("Incomplete match")
    teams = {p["team"] for p in players}
    if (
        len(teams) != 2
        or len({p["profile_id"] for p in players}) != len(players)
        or any(
            len({p["won"] for p in players if p["team"] == team}) != 1
            or 2 * sum(p["team"] == team for p in players) != len(players)
            for team in teams
        )
    ):
        raise ValueError("Inconsistent teams")
    return {
        "id": gid,
        "mode": mode,
        "gamemod_id": int(m["gamemod_id"])
        if re.fullmatch(r"[1-9][0-9]{0,8}", str(m.get("gamemod_id")))
        else None,
        "started": start,
        "seconds": (m["completiontime"] - m["startgametime"]) * speed,
        "elo": sum(p["rating"] for p in players) / len(players),
        "map": name,
        "size": len(players),
        "mirror": len(players) == 2 and players[0]["civ"] == players[1]["civ"],
    }, players


def ingest(c, m):
    if m.get("matchtype_id") not in modes or m.get("description") != "AUTOMATCH":
        return "skipped"
    gid = str(m["id"])
    reason = None
    try:
        row, players = parse(m)
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
    ) as e:
        reason = f"{type(e).__name__}: {e}"
    # Keep resolution and insertion on one calendar version across a rollover.
    c.exec_driver_sql("select pg_advisory_xact_lock_shared(491725)")
    stmt = insert(raw).values(id=gid, payload=m, problem=reason)
    c.execute(
        stmt.on_conflict_do_update(
            index_elements=["id"],
            set_={"payload": stmt.excluded.payload, "problem": reason},
            where=raw.c.problem.is_not(None),
        )
    )
    if reason:
        return "held " + reason
    row["patch"] = resolve_patch(c, row["started"], row["gamemod_id"])
    if c.execute(
        insert(game).values(**row).on_conflict_do_nothing().returning(game.c.id)
    ).scalar():
        c.execute(seat.insert(), players)
        c.execute(
            sa.text("insert into pending_game values(:id) on conflict do nothing"),
            {"id": row["id"]},
        )
        return "added"
    return "existing"


def request(client, path, **params):
    try:
        response = require_provider().community(
            client, path, dict(title=TITLE, **params)
        )
        response.raise_for_status()
    except httpx.HTTPError:
        raise RuntimeError("Relic request failed") from None
    data = response.json()
    if data["result"]["code"] != 0:
        raise RuntimeError("Relic rejected request")
    return data


if __name__ == "__main__":
    from collections import Counter

    cli = argparse.ArgumentParser()
    cli.add_argument("profiles", nargs="*", type=int)
    cli.add_argument("--start", type=int, default=1)
    cli.add_argument(
        "--count", type=int, choices=range(1, 201), metavar="1..200", default=10
    )
    cli.add_argument("--retry", action="store_true")
    args = cli.parse_args()
    require_provider()
    db = engine()
    counts = Counter()
    if args.retry:
        with db.begin() as c:
            for m in (
                c.execution_options(stream_results=True)
                .execute(sa.select(raw.c.payload).where(raw.c.problem.is_not(None)))
                .scalars()
            ):
                c.execution_options(stream_results=False)
                counts[ingest(c, m)] += 1
    else:
        with httpx.Client(base_url=COMMUNITY_URL, timeout=20) as client:
            profiles = args.profiles or [
                p["profile_id"]
                for g in request(
                    client,
                    LEADERBOARD,
                    leaderboard_id=3,
                    start=args.start,
                    count=args.count,
                )["statGroups"]
                for p in g["members"]
            ]
            for profile in profiles:
                time.sleep(0.25)
                data = request(
                    client,
                    PROFILE_HISTORY,
                    profile_id=profile,
                )
                with db.begin() as c:
                    for m in data["matchHistoryStats"]:
                        counts[ingest(c, m)] += 1
    from summary import refresh

    with db.begin() as c:
        refresh(c)
    print(counts)
