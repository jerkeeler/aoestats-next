"""Preserve the original Redux media/db_dumps tree after PostgreSQL migration."""

import argparse
import hashlib
import os
import tempfile
from pathlib import Path

from aoestats.db.connection import engine


def preserve(source, target, expected_md5, prior_sha):
    """Publish a complete copy without ever replacing an existing archive file."""
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    new = not target.exists()
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        staged = Path(temp) / "copy"
        with (
            source.open("rb") as src,
            (staged if new else Path(os.devnull)).open("wb") as out,
        ):
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                md5.update(chunk)
                sha.update(chunk)
                out.write(chunk)
        if expected_md5 and md5.hexdigest() != expected_md5.lower():
            raise ValueError(f"Redux checksum mismatch: {source}")
        if prior_sha and prior_sha != sha.hexdigest():
            raise ValueError(f"Archived hash changed: {target}")
        with (staged if new else target).open("rb") as stored:
            if hashlib.file_digest(stored, "sha256").digest() != sha.digest():
                raise ValueError(f"Archive differs: {target}")
        if new:
            staged.chmod(0o400)
            os.link(staged, target)
    return sha.hexdigest()


def archive_dumps(c, source, destination):
    run = c.exec_driver_sql
    if not run("select to_regclass('legacy.web_dbdump')").scalar():
        raise ValueError("Migrate the Redux PostgreSQL dump first")
    source = source.resolve(strict=True)
    destination = destination.resolve()
    if (
        source == destination
        or source in destination.parents
        or destination in source.parents
    ):
        raise ValueError("Use separate source and archive directories")
    expected = {}
    for path, checksum in run("""
        select match_file, match_checksum from legacy.web_dbdump
        union all select player_file, player_checksum from legacy.web_dbdump
    """):
        if path:
            if expected.get(path) and checksum and expected[path] != checksum:
                raise ValueError(f"Conflicting Redux checksums: {path}")
            expected[path] = checksum or expected.get(path)
    run("""create table if not exists legacy.dump_archive (
        path text primary key, size_bytes bigint not null, sha256 text not null,
        archived_at timestamptz not null default now())""")
    previous = dict(run("select path,sha256 from legacy.dump_archive").all())
    files = {}
    for item in source.rglob("*"):
        if item.is_symlink():
            raise ValueError(f"Unexpected symlink: {item}")
        if item.is_file():
            files["db_dumps/" + item.relative_to(source).as_posix()] = item
    missing = (expected.keys() | previous.keys()) - files.keys()
    if missing:
        raise ValueError(f"Missing original files: {sorted(missing)}")
    if not any(path.lower().endswith(".parquet") for path in files):
        raise ValueError("No historical Parquet files found")
    for path, item in files.items():
        target = destination / path
        if target.resolve() != target:
            raise ValueError(f"Unexpected archive symlink: {target}")
        checksum = preserve(item, target, expected.get(path), previous.get(path))
        run(
            """insert into legacy.dump_archive(path,size_bytes,sha256)
               values (%s,%s,%s) on conflict(path) do nothing""",
            (path, target.stat().st_size, checksum),
        )
    return len(files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path, help="Original db_dumps directory")
    cli.add_argument("destination", type=Path, help="Private destination media root")
    args = cli.parse_args()
    with engine().begin() as conn:
        count = archive_dumps(conn, args.source, args.destination)
    print(f"Verified {count} historical files")
