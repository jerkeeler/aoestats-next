"""Install a per-user macOS collector for the local Compose database."""

import argparse
import os
import plistlib
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[2]

cli = argparse.ArgumentParser()
cli.add_argument("--weekly", action="store_true")
weekly = cli.parse_args().weekly
label = "io.aoestats.next.weekly" if weekly else "io.aoestats.next.collect"
target = Path.home() / "Library/LaunchAgents" / f"{label}.plist"
log = Path.home() / "Library/Logs" / f"{label}.log"
# libpq reads the user's private ~/.pgpass. Keep passwords out of launchd.
env = {"DATABASE_URL": "postgresql://postgres@127.0.0.1:55438/aoe"}
for name in ["LADDERS", "PAGES_PER_LADDER"]:
    if os.getenv(name):
        env[name] = os.environ[name]
job = {
    "Label": label,
    "WorkingDirectory": str(root),
    "ProgramArguments": [
        str(root / ".venv/bin/python"),
        "-u",
        "-m",
        "aoestats.workers.collector",
        "--once",
    ],
    "EnvironmentVariables": env,
    "RunAtLoad": True,
    "StartInterval": 900,
    "StandardOutPath": str(log),
    "StandardErrorPath": str(log),
    "ProcessType": "Background",
}
if weekly:
    job["ProgramArguments"][-2:] = ["aoestats.exports.backup", "--weekly"]
    del job["StartInterval"]
    job["StartCalendarInterval"] = {"Weekday": 0, "Hour": 6, "Minute": 15}
    job["EnvironmentVariables"] = {"DATABASE_URL": env["DATABASE_URL"]}
target.parent.mkdir(exist_ok=True, parents=True)
with target.open("xb") as f:
    plistlib.dump(job, f)
target.chmod(0o600)
subprocess.run(
    ["launchctl", "bootstrap", f"gui/{os.getuid()}", str(target)], check=True
)
print(target, log)
