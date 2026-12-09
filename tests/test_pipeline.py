"""The build: every rule in sql/ against a case on each side of it."""

from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pytest

from sybildesk import synthetic
from sybildesk.pipeline import BuildError, build_desk, sql_files


@pytest.fixture(scope="module")
def con(built: dict[str, Path]) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(built["desk"]), read_only=True)


def scalar(con: duckdb.DuckDBPyConnection, sql: str, *params: object) -> object:
    row = con.execute(sql, list(params)).fetchone()
    assert row is not None
    return row[0]


def test_one_row_per_wallet_despite_the_export_defects(con: duckdb.DuckDBPyConnection) -> None:
    # The stray byte-order mark, the burn address and the address split across two
    # files would each add or duplicate a row if they were not handled.
    assert scalar(con, "SELECT count(*) - count(DISTINCT address) FROM wallet") == 0
    assert scalar(con, "SELECT count(*) FROM wallet WHERE address = ?", synthetic.BURN) == 0
    assert scalar(con, "SELECT count(*) FROM wallet WHERE address = ?", synthetic.SPLIT) == 1
    assert scalar(con, "SELECT count(*) FROM wallet WHERE address NOT LIKE '0x%'") == 0


def test_addresses_are_lower_case_whatever_the_file_says(con: duckdb.DuckDBPyConnection) -> None:
    # The synthetic funding file writes activated addresses in upper case.
    assert scalar(con, "SELECT count(*) FROM wallet WHERE address <> lower(address)") == 0
    assert scalar(con, "SELECT count(*) FROM wallet WHERE funding_status = 'funded'") == 83


def test_funding_after_the_snapshot_is_not_evidence(con: duckdb.DuckDBPyConnection) -> None:
    row = con.execute(
        "SELECT funder, funding_status FROM wallet WHERE address = ?", [synthetic.LATE]
    ).fetchone()
    assert row == (None, "after_snapshot")
    funded = scalar(
        con, "SELECT wallets_funded FROM funder WHERE address = ?", synthetic.FUNDERS["both"]
    )
    assert funded == 12  # not 13: the late wallet does not count


def test_every_funding_status_is_recorded_rather_than_guessed(
    con: duckdb.DuckDBPyConnection,
) -> None:
    statuses = dict(
        con.execute(
            "SELECT address, funding_status FROM wallet WHERE address IN (?, ?)",
            [synthetic.NO_RECORD, synthetic.NO_SENDER],
        ).fetchall()
    )
    assert statuses == {synthetic.NO_RECORD: "no_record", synthetic.NO_SENDER: "no_sender"}


def test_services_never_anchor_a_cluster(con: duckdb.DuckDBPyConnection) -> None:
    for name in ("exchange", "bridge"):
        funder = synthetic.FUNDERS[name]
        assert scalar(con, "SELECT is_service FROM funder WHERE address = ?", funder) is True
        assert scalar(con, "SELECT count(*) FROM cluster WHERE funder = ?", funder) == 0
    # An Etherscan tag that is a person's name is not a service.
    quiet = synthetic.FUNDERS["quiet"]
    assert scalar(con, "SELECT is_service FROM funder WHERE address = ?", quiet) is False


def test_small_groups_are_not_claims(con: duckdb.DuckDBPyConnection) -> None:
    household = synthetic.FUNDERS["household"]
    assert scalar(con, "SELECT wallets_funded FROM funder WHERE address = ?", household) == 4
    assert scalar(con, "SELECT count(*) FROM cluster WHERE funder = ?", household) == 0


def test_the_funder_can_itself_be_a_wallet(con: duckdb.DuckDBPyConnection) -> None:
    funder = synthetic.FUNDERS["both"]
    assert scalar(con, "SELECT is_wallet FROM funder WHERE address = ?", funder) is True


def test_signals_fire_where_they_were_built_to(
    con: duckdb.DuckDBPyConnection, ids: dict[str, str]
) -> None:
    fired = {
        (c, k) for c, k in con.execute("SELECT cluster_id, kind FROM signal WHERE fired").fetchall()
    }
    expect = {
        (ids["both"], "funding_burst"),
        (ids["both"], "same_amount"),
        (ids["both"], "activity_sync"),
        (ids["funding"], "funding_burst"),
        (ids["behaviour"], "activity_sync"),
        (ids["edge"], "funding_burst"),
        (ids["edge"], "same_amount"),
        (ids["edge"], "activity_sync"),
    }
    assert fired == expect


def test_a_signal_at_exactly_the_threshold_fires(
    con: duckdb.DuckDBPyConnection, ids: dict[str, str]
) -> None:
    rows = con.execute(
        "SELECT strength, fired FROM signal WHERE cluster_id = ?", [ids["edge"]]
    ).fetchall()
    assert rows == [(0.5, True)] * 3


def test_queue_puts_both_families_first(
    con: duckdb.DuckDBPyConnection, ids: dict[str, str]
) -> None:
    order = [
        r[0] for r in con.execute("SELECT cluster_id FROM queue ORDER BY review_rank").fetchall()
    ]
    # Both families first, largest first; then one family by size then id; then none.
    assert order == [ids["both"], ids["edge"], ids["funding"], ids["behaviour"], ids["quiet"]]


def test_signal_membership_matches_the_counts(con: duckdb.DuckDBPyConnection) -> None:
    mismatched = scalar(
        con,
        """SELECT count(*) FROM signal s
           WHERE s.wallets_inside <> (SELECT count(*) FROM signal_member m
                                      WHERE m.signal_id = s.signal_id)""",
    )
    assert mismatched == 0


def test_the_build_is_deterministic(built: dict[str, Path], tmp_path: Path) -> None:
    again = tmp_path / "again.duckdb"
    build_desk(built["raw"], again)
    tables = ("wallet", "funder", "cluster", "cluster_member", "signal", "signal_member", "queue")
    a = duckdb.connect(str(built["desk"]), read_only=True)
    b = duckdb.connect(str(again), read_only=True)
    for t in tables:
        assert (
            a.execute(f"SELECT * FROM {t}").fetchall() == b.execute(f"SELECT * FROM {t}").fetchall()
        )


def test_a_broken_build_never_replaces_a_good_database(
    built: dict[str, Path], tmp_path: Path
) -> None:
    sql = tmp_path / "sql"
    sql.mkdir()
    for f in sql_files():
        shutil.copy(f, sql / f.name)
    # Duplicate a wallet after the fact: the grain check has to catch it.
    (sql / "99_break.sql").write_text("INSERT INTO wallet SELECT * FROM wallet LIMIT 1;")
    target = tmp_path / "desk.duckdb"
    shutil.copy(built["desk"], target)
    before = target.read_bytes()
    with pytest.raises(BuildError, match="wallet grain"):
        build_desk(built["raw"], target, sql)
    assert target.read_bytes() == before
    assert not list(tmp_path.glob("*.building"))


def test_the_desk_cannot_see_the_answer_key(
    con: duckdb.DuckDBPyConnection, built: dict[str, Path]
) -> None:
    # LayerZero's lists are built into their own file, and only the eval opens it.
    key = duckdb.connect(str(built["answer_key"]), read_only=True)
    key_tables = {r[0] for r in key.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    key.close()
    desk_tables = {r[0] for r in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    assert key_tables == {"initial_list", "bounty_list"}
    assert not desk_tables & key_tables
    columns = {r[0] for r in con.execute("SELECT column_name FROM duckdb_columns()").fetchall()}
    assert not [c for c in columns if "list" in c or "bounty" in c or "sybil" in c]
    # Nor does any code on the desk's side of the line name it.
    desk_side = Path(synthetic.__file__).parent
    for folder in ("ontology", "actions", "agent", "api"):
        for source in (desk_side / folder).glob("*.py"):
            text = source.read_text()
            assert "answer_key" not in text and "ANSWER_KEY" not in text, source
