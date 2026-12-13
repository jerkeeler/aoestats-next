import hashlib

import pytest

from aoestats.exports.parquets import load_pair
from scripts.migration.archive_dumps import archive_dumps


def test_archive_is_separate_from_ranked_stats(conn, tmp_path):
    src = tmp_path / "original"
    dst = tmp_path / "private"
    src.mkdir()
    with pytest.raises(ValueError, match="PostgreSQL dump first"):
        archive_dumps(conn, src, dst)
    run = conn.exec_driver_sql
    run("create schema legacy")
    run("create table legacy.web_match(id int)")
    run(
        "create table legacy.web_dbdump(match_file text,match_checksum text,player_file text,player_checksum text)"
    )
    run(
        """insert into legacy.web_dbdump values('db_dumps/old/matches.parquet',md5('old'),'db_dumps/old/players.parquet',null)"""
    )
    (src / "old").mkdir()
    original = src / "old/matches.parquet"
    original.write_bytes(b"old")
    with pytest.raises(ValueError, match="Missing original"):
        archive_dumps(conn, src, dst)
    (src / "old/players.parquet").write_bytes(b"players")
    (src / "older-export.parquet").write_bytes(b"unknown schema")
    for _ in range(2):
        assert archive_dumps(conn, src, dst) == 3
    assert run("select count(*) from legacy.dump_archive").scalar() == 3
    assert (
        run(
            "select sha256 from legacy.dump_archive where path='db_dumps/older-export.parquet'"
        ).scalar()
        == hashlib.sha256(b"unknown schema").hexdigest()
    )
    with pytest.raises(ValueError, match="archive_dumps"):
        load_pair(conn, src / "old")
    original.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Redux checksum mismatch"):
        archive_dumps(conn, src, dst)
    assert (dst / "db_dumps/old/matches.parquet").read_bytes() == b"old"
    original.write_bytes(b"old")
    (src / "old/players.parquet").write_bytes(b"different")
    with pytest.raises(ValueError, match="Archived hash changed"):
        archive_dumps(conn, src, dst)
    assert run("select count(*) from game").scalar() == 0
    assert run("select count(*) from seat").scalar() == 0
