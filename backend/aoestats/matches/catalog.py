import json
import tomllib
from pathlib import Path

DATA = Path(__file__).with_name("data")
configs = [
    tomllib.loads(p.read_text())
    for p in sorted((DATA / "confs_by_date").glob("*.toml"))
]


modes = {
    i: k
    for k, v in tomllib.loads((DATA / "relic_match_types.toml").read_text())[
        "match_types"
    ].items()
    if not k.startswith("ror_")
    for i in v["match_type_ids"]
}


# Relic identifies ranked Death Match lobbies by type alone. Players choose the title.
RANKED_CUSTOM_DM = {60, 61}


def is_ranked(match_type, description):
    return match_type in modes and (
        description == "AUTOMATCH" or match_type in RANKED_CUSTOM_DM
    )


def namespace(conf):
    return "age2-" + str(conf.get("effective_start", "original")) + ":"


def catalog_labels():
    labels = {
        "redux:" + k: v for k, v in json.loads((DATA / "civ.json").read_text()).items()
    }
    for conf in configs:
        labels.update(
            {namespace(conf) + str(i): name for name, i in conf["civs"].items()}
        )
    labels.update(json.loads((DATA / "aliases.json").read_text()))
    return labels
