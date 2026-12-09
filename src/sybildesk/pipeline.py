"""Build the desk database from the raw files.

The work is in `sql/`, run in filename order. This module only runs those files,
checks the result, and refuses to replace a good database with a broken one: the
build writes to a temporary file and moves it into place after every check passes.

    python -m sybildesk.pipeline
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

from sybildesk import paths


class BuildError(RuntimeError):
    """The pipeline produced a database that breaks one of its own invariants."""


def sql_files(sql_dir: Path = paths.SQL_DIR) -> list[Path]:
    return sorted(sql_dir.glob("[0-9][0-9]_*.sql"))


def _set_raw_dir(con: duckdb.DuckDBPyConnection, raw_dir: Path) -> None:
    quoted = str(raw_dir.resolve()).replace("'", "''")
    con.execute(f"SET VARIABLE raw_dir = '{quoted}'")


def build_desk(
    raw_dir: Path = paths.RAW_DIR,
    desk_db: Path = paths.DESK_DB,
    sql_dir: Path = paths.SQL_DIR,
) -> dict[str, int]:
    """Run every numbered SQL file into a fresh database and return its row counts."""
    desk_db.parent.mkdir(parents=True, exist_ok=True)
    building = desk_db.with_name(desk_db.name + ".building")
    building.unlink(missing_ok=True)
    con = duckdb.connect(str(building))
    try:
        _set_raw_dir(con, raw_dir)
        for path in sql_files(sql_dir):
            con.execute(path.read_text())
        counts = check_desk(con)
    except BaseException:
        con.close()
        building.unlink(missing_ok=True)
        raise
    con.close()
    building.replace(desk_db)
    return counts


def build_answer_key(
    raw_dir: Path = paths.RAW_DIR,
    answer_key_db: Path = paths.ANSWER_KEY_DB,
    sql_dir: Path = paths.SQL_DIR,
) -> dict[str, int]:
    """Build LayerZero's two lists into their own database, apart from the desk."""
    answer_key_db.parent.mkdir(parents=True, exist_ok=True)
    building = answer_key_db.with_name(answer_key_db.name + ".building")
    building.unlink(missing_ok=True)
    con = duckdb.connect(str(building))
    try:
        _set_raw_dir(con, raw_dir)
        con.execute((sql_dir / "eval" / "answer_key.sql").read_text())
        counts = {t: _count(con, t) for t in ("initial_list", "bounty_list")}
        _expect(
            con, "SELECT count(*) - count(DISTINCT address) FROM bounty_list", 0, "bounty dupes"
        )
    except BaseException:
        con.close()
        building.unlink(missing_ok=True)
        raise
    con.close()
    building.replace(answer_key_db)
    return counts


def _count(con: duckdb.DuckDBPyConnection, table: str) -> int:
    row = con.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])


def _expect(con: duckdb.DuckDBPyConnection, sql: str, expected: object, what: str) -> None:
    row = con.execute(sql).fetchone()
    got = row[0] if row is not None else None
    if got != expected:
        raise BuildError(f"{what}: expected {expected!r}, got {got!r}")


def check_desk(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """The invariants every later layer relies on. Any failure aborts the build."""
    # One row per wallet. A duplicating join anywhere upstream shows up here first.
    _expect(con, "SELECT count(*) - count(DISTINCT address) FROM wallet", 0, "wallet grain")
    # Every funded wallet has a funder, and only funded wallets do.
    _expect(
        con,
        "SELECT count(*) FROM wallet WHERE (funder IS NOT NULL) <> (funding_status = 'funded')",
        0,
        "funder agrees with funding_status",
    )
    # No cluster is anchored on a known service.
    _expect(
        con,
        "SELECT count(*) FROM cluster c JOIN service s ON s.address = c.funder",
        0,
        "service-anchored clusters",
    )
    # Ids built from a funder prefix must not collide.
    _expect(
        con,
        "SELECT count(*) - count(DISTINCT cluster_id) FROM cluster",
        0,
        "cluster id collisions",
    )
    # Membership agrees with the cluster's recorded size and its funder.
    _expect(
        con,
        """SELECT count(*) FROM cluster c WHERE c.wallets <>
           (SELECT count(*) FROM cluster_member m WHERE m.cluster_id = c.cluster_id)""",
        0,
        "cluster size matches membership",
    )
    _expect(
        con,
        """SELECT count(*) FROM cluster_member m JOIN cluster c USING (cluster_id)
           JOIN wallet w USING (address) WHERE w.funder <> c.funder""",
        0,
        "members share the cluster's funder",
    )
    # Three signals per cluster, and each signal's count is its member list.
    _expect(
        con,
        "SELECT count(*) FROM (SELECT cluster_id FROM signal GROUP BY 1 HAVING count(*) <> 3)",
        0,
        "three signals per cluster",
    )
    _expect(
        con,
        """SELECT count(*) FROM signal s
           WHERE s.wallets_inside <> (SELECT count(*) FROM signal_member m
                                      WHERE m.signal_id = s.signal_id)""",
        0,
        "signal count matches its members",
    )
    # The queue holds every cluster exactly once.
    _expect(
        con,
        "SELECT (SELECT count(*) FROM queue) - (SELECT count(*) FROM cluster)",
        0,
        "queue covers every cluster",
    )
    tables = ("wallet", "service", "funder", "cluster", "cluster_member", "signal", "queue")
    counts = {t: _count(con, t) for t in tables}
    row = con.execute("SELECT count(*) FROM signal WHERE fired").fetchone()
    assert row is not None
    counts["signals_fired"] = int(row[0])
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=paths.RAW_DIR)
    parser.add_argument("--desk", type=Path, default=paths.DESK_DB)
    parser.add_argument("--answer-key", type=Path, default=paths.ANSWER_KEY_DB)
    args = parser.parse_args()
    counts = build_desk(args.raw, args.desk)
    for name, n in counts.items():
        print(f"  {name:<16} {n:>9,}")
    key = build_answer_key(args.raw, args.answer_key)
    for name, n in key.items():
        print(f"  {name:<16} {n:>9,}")


if __name__ == "__main__":
    main()
