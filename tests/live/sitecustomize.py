"""Intercept only the offline Compose project's Relic calls."""

import json
from pathlib import Path

import httpx
import redis


def row(mid, title):
    result = [None] * 19
    result[0], result[5], result[13], result[14] = mid, title, 6, [[None, 123]]
    return result


def send(self, request, **kwargs):
    path = request.url.path
    state = redis.Redis(host="broker", db=15)
    data = {"result": {"code": 0}}
    if path == "/games":
        start = int(request.url.params["start"])
        rows = [row(1, "custom"), row(2, "custom")]
        if start == 0:
            state.incr("scan")
        elif state.get("scan") == b"1":
            rows.append(row(777001, "AUTOMATCH"))
        data = [[0], rows[start : start + 2], []]
    elif path.endswith("/getMatchHistory"):
        assert request.url.params["matchIDs"] == "[777001]"
        match = json.loads(Path(__file__).with_name("sample.json").read_text())
        # Exercise first-install patch assignment without changing the shared sample.
        match.update(
            gamemod_id=1824, startgametime=1793491200, completiontime=1793493039
        )
        match["matchhistoryreportresults"].append(
            {"profile_id": 7002, "civilization_id": 555, "teamid": 1, "resulttype": 0}
        )
        data["matchHistory"] = [] if state.incr("lookup") == 1 else [match]
    elif path.endswith("/getLeaderBoard2"):
        data.update(leaderboardStats=[], statGroups=[], rankTotal=0)
    else:
        raise AssertionError(path)
    return httpx.Response(200, request=request, json=data)


httpx.Client.send = send
