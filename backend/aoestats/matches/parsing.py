import re
from datetime import UTC, datetime

from aoestats.integrations.relic.provider import match_settings
from aoestats.matches.catalog import configs, modes, namespace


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
        "gamemod_id": (
            int(m["gamemod_id"])
            if re.fullmatch(r"[1-9][0-9]{0,8}", str(m.get("gamemod_id")))
            else None
        ),
        "started": start,
        "seconds": (m["completiontime"] - m["startgametime"]) * speed,
        "elo": sum(p["rating"] for p in players) / len(players),
        "map": name,
        "size": len(players),
        "mirror": len(players) == 2 and players[0]["civ"] == players[1]["civ"],
    }, players
