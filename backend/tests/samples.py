import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[2] / "tests/live"


def sample():
    return json.loads((FIXTURES / "sample.json").read_text())


def match(mid=None):
    m = sample()
    if mid is not None:
        m["id"] = mid
    m["matchhistoryreportresults"].append(
        {"profile_id": 7002, "civilization_id": 555, "teamid": 1, "resulttype": 0}
    )
    return m
