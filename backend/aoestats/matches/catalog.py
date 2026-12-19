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


def is_ranked_custom_dm(match_type):
    # Players choose the lobby title, so Relic's match type alone identifies ranked DM.
    return match_type in (60, 61)


def is_ranked(match_type, description):
    return match_type in modes and (
        description == "AUTOMATCH" or is_ranked_custom_dm(match_type)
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
