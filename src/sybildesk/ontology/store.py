"""The read-only store over the built desk database.

This is the only code that queries `desk.duckdb`, and it opens the file
read-only, so nothing above it can change the base data however it is called.
It knows nothing about cases or decisions; `Desk` layers those on top.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import duckdb

from sybildesk.ontology.objects import Cluster, Funder, ObjectType, Signal, Wallet

_WALLET_COLUMNS = """address, funder, funding_status, funded_at,
    CAST(amount_wei AS VARCHAR) AS amount_wei, amount_eth, funding_tx,
    first_layerzero_at, last_layerzero_at, layerzero_messages,
    source_chains, destination_chains, projects"""

_CLUSTER_SELECT = """SELECT c.cluster_id, c.funder, c.wallets, c.first_funded_at, c.last_funded_at,
    q.review_rank, q.funding_evidence, q.behaviour_evidence, q.families
    FROM cluster c JOIN queue q USING (cluster_id)"""

_SIGNAL_SELECT = """SELECT signal_id, cluster_id, kind, family, wallets_inside, cluster_wallets,
    strength, fired, window_start, window_end, CAST(amount_wei AS VARCHAR) AS amount_wei, detail
    FROM signal"""

# The properties each object type can be filtered on through `find`. A whitelist,
# because these names are placed into SQL and callers include an agent.
FILTERABLE: dict[ObjectType, dict[str, str]] = {
    ObjectType.WALLET: {
        "address": "address",
        "funder": "funder",
        "funding_status": "funding_status",
    },
    ObjectType.FUNDER: {
        "address": "address",
        "is_service": "is_service",
        "service_kind": "service_kind",
    },
    ObjectType.CLUSTER: {
        "cluster_id": "c.cluster_id",
        "funder": "c.funder",
        "families": "q.families",
        "funding_evidence": "q.funding_evidence",
        "behaviour_evidence": "q.behaviour_evidence",
    },
    ObjectType.SIGNAL: {
        "signal_id": "signal_id",
        "cluster_id": "cluster_id",
        "kind": "kind",
        "family": "family",
        "fired": "fired",
    },
}


class Store:
    def __init__(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(f"{path} does not exist; run `make build` first")
        self.path = path
        self._con = duckdb.connect(str(path), read_only=True)
        self.parameters: dict[str, str] = {
            str(r["name"]): str(r["value"]) for r in self._rows("SELECT name, value FROM parameter")
        }
        self.evidence_threshold = float(self.parameters["evidence_threshold"])

    def close(self) -> None:
        self._con.close()

    # A cursor per query: one DuckDB connection is not safe to share across the
    # API's worker threads, and cursors are cheap.
    def _rows(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        cur = self._con.cursor()
        try:
            result = cur.execute(sql, list(params))
            columns = [d[0] for d in result.description]
            return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]
        finally:
            cur.close()

    def _scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        rows = self._rows(sql, params)
        return next(iter(rows[0].values())) if rows else None

    # -- single objects -----------------------------------------------------------------

    def wallet(self, address: str) -> Wallet | None:
        rows = self._rows(f"SELECT {_WALLET_COLUMNS} FROM wallet WHERE address = ?", [address])
        return Wallet(**rows[0]) if rows else None

    def wallets(self, addresses: Sequence[str]) -> list[Wallet]:
        """Several wallets, returned in the order asked for."""
        if not addresses:
            return []
        rows = self._rows(
            f"SELECT {_WALLET_COLUMNS} FROM wallet WHERE address IN (SELECT unnest(?))",
            [list(addresses)],
        )
        by_address = {r["address"]: Wallet(**r) for r in rows}
        return [by_address[a] for a in addresses if a in by_address]

    def funder(self, address: str) -> Funder | None:
        rows = self._rows("SELECT * FROM funder WHERE address = ?", [address])
        return Funder(**rows[0]) if rows else None

    def cluster(self, cluster_id: str) -> Cluster | None:
        rows = self._rows(f"{_CLUSTER_SELECT} WHERE c.cluster_id = ?", [cluster_id])
        return Cluster(**rows[0]) if rows else None

    def signal(self, signal_id: str) -> Signal | None:
        rows = self._rows(f"{_SIGNAL_SELECT} WHERE signal_id = ?", [signal_id])
        return Signal(**rows[0]) if rows else None

    # -- what links resolve to --------------------------------------------------------

    def members(self, cluster_id: str) -> list[str]:
        rows = self._rows(
            "SELECT address FROM cluster_member WHERE cluster_id = ? ORDER BY address", [cluster_id]
        )
        return [r["address"] for r in rows]

    def cluster_of(self, address: str) -> str | None:
        value = self._scalar("SELECT cluster_id FROM cluster_member WHERE address = ?", [address])
        return str(value) if value is not None else None

    def cluster_anchored_on(self, funder: str) -> str | None:
        value = self._scalar("SELECT cluster_id FROM cluster WHERE funder = ?", [funder])
        return str(value) if value is not None else None

    def signals_for(self, cluster_id: str) -> list[Signal]:
        rows = self._rows(f"{_SIGNAL_SELECT} WHERE cluster_id = ? ORDER BY signal_id", [cluster_id])
        return [Signal(**r) for r in rows]

    def signal_members(self, signal_id: str) -> list[str]:
        rows = self._rows(
            "SELECT address FROM signal_member WHERE signal_id = ? ORDER BY address", [signal_id]
        )
        return [r["address"] for r in rows]

    def signals_containing(self, address: str) -> list[Signal]:
        rows = self._rows(
            f"""{_SIGNAL_SELECT} WHERE signal_id IN
                (SELECT signal_id FROM signal_member WHERE address = ?) ORDER BY signal_id""",
            [address],
        )
        return [Signal(**r) for r in rows]

    def funded_by(self, funder: str, limit: int, offset: int) -> list[str]:
        rows = self._rows(
            "SELECT address FROM wallet WHERE funder = ? ORDER BY address LIMIT ? OFFSET ?",
            [funder, limit, offset],
        )
        return [r["address"] for r in rows]

    # -- search and the queue -----------------------------------------------------------

    def queue(self, limit: int, offset: int) -> list[Cluster]:
        rows = self._rows(
            f"{_CLUSTER_SELECT} ORDER BY q.review_rank LIMIT ? OFFSET ?", [limit, offset]
        )
        return [Cluster(**r) for r in rows]

    def find(
        self, object_type: ObjectType, filters: dict[str, Any], limit: int, offset: int
    ) -> list[Wallet | Funder | Cluster | Signal]:
        allowed = FILTERABLE.get(object_type)
        if allowed is None:
            raise ValueError(f"{object_type.value} objects are not in the store")
        unknown = sorted(set(filters) - set(allowed))
        if unknown:
            raise ValueError(
                f"cannot filter {object_type.value} on {unknown}; can on {sorted(allowed)}"
            )
        where = " AND ".join(f"{allowed[k]} = ?" for k in sorted(filters)) or "TRUE"
        params = [filters[k] for k in sorted(filters)] + [limit, offset]
        queries: dict[ObjectType, tuple[str, type[Wallet | Funder | Cluster | Signal]]] = {
            ObjectType.WALLET: (
                f"SELECT {_WALLET_COLUMNS} FROM wallet WHERE {where} ORDER BY address",
                Wallet,
            ),
            ObjectType.FUNDER: (
                f"SELECT * FROM funder WHERE {where} ORDER BY wallets_funded DESC, address",
                Funder,
            ),
            ObjectType.CLUSTER: (
                f"{_CLUSTER_SELECT} WHERE {where} ORDER BY q.review_rank",
                Cluster,
            ),
            ObjectType.SIGNAL: (f"{_SIGNAL_SELECT} WHERE {where} ORDER BY signal_id", Signal),
        }
        sql, model = queries[object_type]
        try:
            rows = self._rows(f"{sql} LIMIT ? OFFSET ?", params)
        except duckdb.ConversionException as e:
            # A value of the wrong type ("maybe" for a boolean) is the caller's mistake,
            # and an agent has to be able to read it and try again.
            reason = str(e).splitlines()[0]
            raise ValueError(f"a {object_type.value} filter has the wrong type: {reason}") from None
        return [model(**r) for r in rows]

    def counts(self) -> dict[str, int]:
        tables = ("wallet", "funder", "service", "cluster", "signal")
        return {t: int(self._scalar(f"SELECT count(*) FROM {t}")) for t in tables}
