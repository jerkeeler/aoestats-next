"""Test merged Compose policies with synthetic settings. Never print resolved configs."""

import argparse
import json
import os
import subprocess
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent


def render(repo, files):
    env = {
        "PATH": os.environ["PATH"],
        "HOME": os.environ["HOME"],
        **{
            name: "fixture"
            for name in [
                "POSTGRES_PASSWORD",
                "WORKER_DB_PASSWORD",
                "WEB_DB_PASSWORD",
                "ADMIN_DB_PASSWORD",
                "ADMIN_STEAM_ID",
            ]
        },
    }
    result = subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            "/dev/null",
            "--profile",
            "*",
            *(item for file in files for item in ("-f", str(file))),
            "config",
            "--format",
            "json",
        ],
        cwd=repo,
        env=env,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise SystemExit(
            f"{repo.name} Compose validation failed. Run config --quiet locally."
        )
    return json.loads(result.stdout)


def check(ok, msg):
    if not ok:
        raise SystemExit(f"FAIL {msg}")


def mounts(services, target):
    result = set()
    for name, service in services.items():
        for mount in service.get("volumes", []):
            if mount["target"] == target:
                check(mount.get("read_only"), f"writable {target} on {name}")
                result.add(name)
    return result


def isolated(services, exceptions=()):
    for name, service in services.items():
        check(not service.get("ports") or name in exceptions, f"published {name}")
        check(not service.get("privileged") and not service.get("network_mode"), name)
        check(
            not any("docker.sock" in str(m) for m in service.get("volumes", [])), name
        )


def verify(siblings):
    files = ["compose.yaml", "compose.live.yaml", "compose.caddy.yaml"]
    if siblings:
        files.append(ROOT / "relic-match-codec/deploy/compose.provider.yaml")
    public = render(APP, files)
    check("admin" not in public["services"], "owner in public stack")
    isolated(public["services"])
    cfg = render(APP, files + ["compose.admin.yaml"])
    services = cfg["services"]
    isolated(services)
    admin = services["admin"]
    check(
        set(admin["networks"]) == {"operators", "identity", "aoestats-owner-proxy"}
        and "aoestats-owner" in admin["networks"]["aoestats-owner-proxy"]["aliases"]
        and cfg["networks"]["aoestats-owner-proxy"]["external"],
        "owner network",
    )
    check(
        admin["environment"]["ORIGIN"]
        == admin["environment"]["SITE_ORIGIN"]
        == "https://aoestats.io",
        "owner origin",
    )
    check(
        admin["build"]["target"] == "admin" and not admin["environment"]["REDIS_URL"],
        "owner isolation",
    )
    check(
        set(services["web"]["networks"]) == {"aoestats-proxy", "readers", "cache"},
        "web networks",
    )
    for network in ("readers", "cache", "ingest", "queue", "operators"):
        check(cfg["networks"][network]["internal"], network)
    for name, service in services.items():
        env = service.get("environment", {})
        nets = service.get("networks", {})
        check(("aoestats-proxy" in nets) == (name == "web"), f"{name} on proxy")
        check(
            ("aoestats-owner-proxy" in nets) == (name == "admin"),
            f"{name} on owner proxy",
        )
        if name in {
            "init",
            "admin",
            "web",
            "maintenance",
            "priority",
            "lobby",
            "collector",
            "beat",
        }:
            check(service.get("read_only") and "ALL" in service["cap_drop"], name)
            role = {
                "init": "postgres",
                "web": "aoestats_web",
                "admin": "aoestats_admin",
            }.get(name, "aoestats_worker")
            if name == "beat":
                check(
                    "DATABASE_URL" not in env and set(nets) == {"queue"},
                    "scheduler privileges",
                )
            else:
                check(
                    env["DATABASE_URL"].startswith(f"postgresql://{role}:"),
                    f"{name} role",
                )
        if name == "web":
            check(
                set(env)
                == {"ORIGIN", "SITE_ORIGIN", "DUMP_DIR", "DATABASE_URL", "REDIS_URL"},
                "web environment",
            )
            check(
                len(service["volumes"]) == 1 and service["volumes"][0]["read_only"],
                "web downloads",
            )
    if not siblings:
        return
    check(mounts(services, "/run/relic") == {"lobby"}, "Age II session readers")
    for package in ("relic_fields", "relic_match_codec", "aoestats_provider"):
        check(
            mounts(services, f"/opt/provider/{package}")
            == {"lobby", "priority", "maintenance", "collector"},
            f"private mounts for {package}",
        )
    check(
        cfg["volumes"]["sessions"]["external"]
        and cfg["volumes"]["sessions"]["name"] == "relic-age2-tokens",
        "Age II volume",
    )
    proxy = render(ROOT / "server-caddy", ["compose.yaml"])["services"]
    isolated(proxy, ["caddy"])
    check(
        {p["published"] for p in proxy["caddy"]["ports"]} == {"80", "443"},
        "public ports",
    )
    check(
        set(proxy["caddy"]["networks"])
        == {"aomstats-proxy", "aoestats-proxy", "aoestats-owner-proxy"},
        "proxy isolation",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--siblings",
        action="store_true",
        help="include the private AoE provider and Caddy overlays",
    )
    verify(parser.parse_args().siblings)
    print("PASS merged Compose exposure, roles, networks and mounts")
