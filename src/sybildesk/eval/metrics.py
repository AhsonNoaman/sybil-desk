"""Every number the eval reports, computed from the two databases.

The desk never opens the answer key. This module is the only code that holds
both at once: it attaches them read-only to an in-memory connection and compares
what the desk would flag with what LayerZero listed.

"Listed" means on either of LayerZero's published lists. It is not ground truth.
LayerZero's lists are one reviewer's judgement: the bounty existed because the
first list had missed wallets, and both were drawn with evidence this data does
not hold. So the measure here is agreement with a careful outside reviewer, not
precision. A flag the
lists do not contain is unconfirmed, not wrong.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import duckdb

#: The policies compared, as a filter over cluster members. Cheapest first.
POLICIES: dict[str, str] = {
    "shared_funder": "TRUE",
    "funding_fires": "funding_evidence",
    "behaviour_fires": "behaviour_evidence",
    "one_family_only": "families = 1",
    "both_families": "families = 2",
}

TOP_K = (10, 25, 50, 100)
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20240501  # the snapshot date; any fixed seed would do
THRESHOLDS = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
FANOUT_BANDS = (
    (1, 1, "1"),
    (2, 4, "2-4"),
    (5, 9, "5-9"),
    (10, 19, "10-19"),
    (20, 49, "20-49"),
    (50, 99, "50-99"),
    (100, 10**9, "100+"),
)


def connect(desk_db: Path, answer_key_db: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for path, alias in ((desk_db, "desk"), (answer_key_db, "answer_key")):
        quoted = str(path.resolve()).replace("'", "''")
        con.execute(f"ATTACH '{quoted}' AS {alias} (READ_ONLY)")
    con.execute(
        """
        CREATE TEMP VIEW listed AS
        SELECT w.address,
               i.address IS NOT NULL                          AS on_initial,
               b.address IS NOT NULL                          AS on_bounty,
               i.address IS NOT NULL OR b.address IS NOT NULL AS on_any,
               b.report
        FROM desk.wallet AS w
        LEFT JOIN answer_key.initial_list AS i USING (address)
        LEFT JOIN answer_key.bounty_list AS b USING (address)
        """
    )
    # The split is by funder, so a cluster is never in both halves. md5 rather than
    # DuckDB's hash() because md5 gives the same split on every machine and version.
    con.execute(
        """
        CREATE TEMP VIEW flagged AS
        SELECT m.address, m.cluster_id, c.funder, q.review_rank, q.families,
               q.funding_evidence, q.behaviour_evidence,
               CASE WHEN substr(md5(c.funder), 1, 1) < '8' THEN 'dev' ELSE 'holdout' END AS half
        FROM desk.cluster_member AS m
        JOIN desk.cluster AS c USING (cluster_id)
        JOIN desk.queue AS q USING (cluster_id)
        """
    )
    return con


def _rows(
    con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None
) -> list[dict[str, Any]]:
    result = con.execute(sql, params or [])
    columns = [d[0] for d in result.description]
    return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]


def _one(
    con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None
) -> dict[str, Any]:
    return _rows(con, sql, params)[0]


def _rate(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def universe(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    u = _one(
        con,
        """SELECT count(*) AS wallets,
                  count(*) FILTER (WHERE on_initial) AS initial,
                  count(*) FILTER (WHERE on_bounty) AS bounty,
                  count(*) FILTER (WHERE on_initial AND on_bounty) AS both_lists,
                  count(*) FILTER (WHERE on_any) AS listed
           FROM listed""",
    )
    u["base_rate"] = _rate(u["listed"], u["wallets"])
    return u


def premise(con: duckdb.DuckDBPyConnection, total_listed: int) -> list[dict[str, Any]]:
    """Where LayerZero's listed wallets sit, by who sent them their first ETH."""
    rows = _rows(
        con,
        """SELECT CASE WHEN w.funder IS NULL THEN 'no usable first funding'
                       WHEN f.is_service THEN 'a labelled ' || f.service_kind
                       WHEN f.wallets_funded >= 10 THEN 'an unlabelled address that funded 10+'
                       ELSE 'an unlabelled address that funded under 10' END AS funded_by,
                  count(*) AS wallets,
                  count(*) FILTER (WHERE l.on_any) AS listed
           FROM desk.wallet AS w
           LEFT JOIN desk.funder AS f ON f.address = w.funder
           JOIN listed AS l ON l.address = w.address
           GROUP BY 1
           ORDER BY listed DESC""",
    )
    for r in rows:
        r["rate"] = _rate(r["listed"], r["wallets"])
        r["share_of_listed"] = _rate(r["listed"], total_listed)
    return rows


def fanout(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """Listing rate by how many wallets the (unlabelled) first funder funded."""
    case = " ".join(
        f"WHEN f.wallets_funded BETWEEN {lo} AND {hi} THEN '{name}'"
        for lo, hi, name in FANOUT_BANDS
    )
    order = " ".join(f"WHEN '{name}' THEN {i}" for i, (_, _, name) in enumerate(FANOUT_BANDS))
    rows = _rows(
        con,
        f"""SELECT CASE {case} END AS band,
                   count(DISTINCT f.address) AS funders,
                   count(*) AS wallets,
                   count(*) FILTER (WHERE l.on_any) AS listed
            FROM desk.wallet AS w
            JOIN desk.funder AS f ON f.address = w.funder
            JOIN listed AS l ON l.address = w.address
            WHERE NOT f.is_service
            GROUP BY 1
            ORDER BY CASE band {order} END""",
    )
    for r in rows:
        r["rate"] = _rate(r["listed"], r["wallets"])
    return rows


def policies(con: duckdb.DuckDBPyConnection, u: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, where in POLICIES.items():
        per_half: dict[str, Any] = {}
        for half in ("all", "dev", "holdout"):
            half_filter = "TRUE" if half == "all" else f"half = '{half}'"
            r = _one(
                con,
                f"""SELECT count(DISTINCT x.cluster_id) AS clusters,
                           count(*) AS wallets,
                           count(*) FILTER (WHERE l.on_any) AS listed,
                           count(*) FILTER (WHERE l.on_initial) AS initial,
                           count(*) FILTER (WHERE l.on_bounty) AS bounty
                    FROM flagged AS x JOIN listed AS l USING (address)
                    WHERE ({where}) AND {half_filter}""",
            )
            r["agreement"] = _rate(r["listed"], r["wallets"])
            r["lift"] = r["agreement"] / u["base_rate"] if r["agreement"] is not None else None
            r["share_of_listed"] = _rate(r["listed"], u["listed"])
            per_half[half] = r
        out[name] = per_half
    return out


def gate_effect(p: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """What the two-family rule removes, relative to flagging every cluster member."""
    naive, gated = p["shared_funder"]["all"], p["both_families"]["all"]
    naive_unlisted = naive["wallets"] - naive["listed"]
    gated_unlisted = gated["wallets"] - gated["listed"]
    return {
        "unlisted_flags_removed": _rate(naive_unlisted - gated_unlisted, naive_unlisted),
        "listed_flags_kept": _rate(gated["listed"], naive["listed"]),
    }


def top_k(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """Agreement down the queue, for clusters with both families, in review order."""
    rows = []
    total = _one(con, "SELECT count(DISTINCT cluster_id) AS n FROM flagged WHERE families = 2")["n"]
    for k in [k for k in TOP_K if k < total] + [total]:
        r = _one(
            con,
            """WITH ranked AS (
                   SELECT cluster_id, dense_rank() OVER (ORDER BY review_rank) AS pos
                   FROM (SELECT DISTINCT cluster_id, review_rank FROM flagged WHERE families = 2)
               )
               SELECT count(*) AS wallets, count(*) FILTER (WHERE l.on_any) AS listed
               FROM flagged AS x JOIN ranked USING (cluster_id) JOIN listed AS l USING (address)
               WHERE ranked.pos <= ?""",
            [k],
        )
        r["clusters"] = k
        r["agreement"] = _rate(r["listed"], r["wallets"])
        rows.append(r)
    return rows


def threshold_sweep(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """The two-family rule at other evidence thresholds, from the stored strengths."""
    rows = []
    for t in THRESHOLDS:
        r = _one(
            con,
            """WITH fam AS (
                   SELECT cluster_id,
                          count(DISTINCT family) FILTER (WHERE strength >= ?) AS families
                   FROM desk.signal GROUP BY cluster_id
               )
               SELECT count(DISTINCT x.cluster_id) AS clusters,
                      count(*) AS wallets,
                      count(*) FILTER (WHERE l.on_any) AS listed
               FROM flagged AS x JOIN fam USING (cluster_id) JOIN listed AS l USING (address)
               WHERE fam.families = 2""",
            [t],
        )
        r["threshold"] = t
        r["agreement"] = _rate(r["listed"], r["wallets"])
        rows.append(r)
    return rows


def cluster_spread(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """How listing is spread across clusters with both families: mostly all-or-nothing?"""
    return _rows(
        con,
        """WITH per AS (
               SELECT cluster_id, count(*) AS wallets, avg(CAST(l.on_any AS INTEGER)) AS share
               FROM flagged AS x JOIN listed AS l USING (address)
               WHERE families = 2 GROUP BY cluster_id
           )
           SELECT CASE WHEN share = 0 THEN 'none listed'
                       WHEN share < 0.5 THEN 'under half listed'
                       WHEN share < 1 THEN 'half or more listed'
                       ELSE 'all listed' END AS band,
                  count(*) AS clusters, sum(wallets) AS wallets
           FROM per GROUP BY 1
           ORDER BY min(share)""",
    )


def report_coherence(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Do bounty hunters' reports carve up the desk's clusters the same way the desk does?"""
    r = _one(
        con,
        """WITH hits AS (
               SELECT x.cluster_id, l.report, count(*) AS n
               FROM flagged AS x JOIN listed AS l USING (address)
               WHERE x.families = 2 AND l.on_bounty
               GROUP BY ALL
           ),
           per AS (
               SELECT cluster_id, sum(n) AS bounty_wallets, max(n) AS in_modal_report,
                      count(*) AS reports
               FROM hits GROUP BY cluster_id
           )
           SELECT count(*) AS clusters,
                  count(*) FILTER (WHERE reports = 1) AS one_report,
                  sum(bounty_wallets) AS bounty_wallets,
                  sum(in_modal_report) AS in_modal_report
           FROM per WHERE bounty_wallets >= 2""",
    )
    r["modal_share"] = _rate(r["in_modal_report"] or 0, r["bounty_wallets"] or 0)
    return r


def bootstrap(con: duckdb.DuckDBPyConnection, base_rate: float) -> dict[str, Any]:
    """95% intervals for the headline rates, resampling clusters rather than wallets.

    Wallets in one cluster are listed or not together far more often than chance,
    so treating 3,208 wallets as 3,208 independent draws would make the intervals
    look far tighter than they are. The unit that varies is the cluster.
    """
    rows = _rows(
        con,
        """SELECT x.cluster_id, any_value(x.families) AS families, count(*) AS wallets,
                  count(*) FILTER (WHERE l.on_any) AS listed
           FROM flagged AS x JOIN listed AS l USING (address)
           GROUP BY x.cluster_id ORDER BY x.cluster_id""",
    )
    rng = random.Random(BOOTSTRAP_SEED)
    naive: list[float] = []
    gated: list[float] = []
    ratio: list[float] = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        sample = [rows[rng.randrange(len(rows))] for _ in rows]
        w = sum(r["wallets"] for r in sample)
        n = sum(r["listed"] for r in sample)
        gw = sum(r["wallets"] for r in sample if r["families"] == 2)
        gn = sum(r["listed"] for r in sample if r["families"] == 2)
        if not (w and gw and n):
            continue
        naive.append(n / w)
        gated.append(gn / gw)
        ratio.append((gn / gw) / (n / w))

    def interval(xs: list[float]) -> list[float]:
        xs = sorted(xs)
        return [xs[int(0.025 * len(xs))], xs[int(0.975 * len(xs)) - 1]]

    return {
        "resamples": len(naive),
        "unit": "cluster",
        "shared_funder_agreement": interval(naive),
        "both_families_agreement": interval(gated),
        "both_families_lift_over_base_rate": [x / base_rate for x in interval(gated)],
        "both_families_over_shared_funder": interval(ratio),
    }


#: Two claims are linked when their busiest funding hours start this close together
#: and their busiest days of first use start this close together.
LINK_FUNDING_HOURS = 3
LINK_FIRST_USE_DAYS = 2


def operator_groups(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """Clusters with both families that look like one operator behind several funders.

    The desk's only link between wallets is a shared first funder, so an operator
    who used five funders shows up as five claims. This joins claims whose funding
    bursts and whose starts of activity line up (single linkage), and reports the
    groups of three or more. It is an observation for the eval, not yet a signal
    the desk uses.
    """
    rows = _rows(
        con,
        """SELECT q.cluster_id, q.review_rank, c.wallets,
                  b.window_start AS funded_from, b.window_end AS funded_to,
                  s.window_start AS first_use_from, s.window_end AS first_use_to
           FROM desk.queue AS q
           JOIN desk.cluster AS c USING (cluster_id)
           JOIN desk.signal AS b ON b.cluster_id = q.cluster_id AND b.kind = 'funding_burst'
           JOIN desk.signal AS s ON s.cluster_id = q.cluster_id AND s.kind = 'activity_sync'
           WHERE q.families = 2
           ORDER BY q.review_rank""",
    )
    parent = list(range(len(rows)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(rows):
        for j in range(i + 1, len(rows)):
            b = rows[j]
            funding_gap = abs((a["funded_from"] - b["funded_from"]).total_seconds()) / 3600
            use_gap = abs((a["first_use_from"] - b["first_use_from"]).total_seconds()) / 86400
            if funding_gap <= LINK_FUNDING_HOURS and use_gap <= LINK_FIRST_USE_DAYS:
                parent[root(i)] = root(j)

    groups: dict[int, list[dict[str, Any]]] = {}
    for i, r in enumerate(rows):
        groups.setdefault(root(i), []).append(r)
    out = []
    for members in groups.values():
        if len(members) < 3:
            continue
        ids = [m["cluster_id"] for m in members]
        use_from = min(m["first_use_from"] for m in members)
        use_to = max(m["first_use_to"] for m in members)
        counts = _one(
            con,
            """SELECT count(*) AS wallets, count(*) FILTER (WHERE l.on_any) AS listed,
                      min(w.funded_at) AS funded_from, max(w.funded_at) AS funded_to,
                      count(*) FILTER (WHERE w.first_layerzero_at BETWEEN ? AND ?) AS in_first_use
               FROM flagged AS x
               JOIN listed AS l USING (address)
               JOIN desk.wallet AS w USING (address)
               WHERE x.cluster_id IN (SELECT unnest(?))""",
            [use_from, use_to, ids],
        )
        out.append(
            {
                "clusters": len(members),
                "cluster_ids": ids,
                "ranks": sorted(m["review_rank"] for m in members),
                "wallets": counts["wallets"],
                "listed": counts["listed"],
                "agreement": _rate(counts["listed"], counts["wallets"]),
                # When the group's wallets were actually first funded, first to last.
                "funded_from": counts["funded_from"],
                "funded_to": counts["funded_to"],
                # The span of the clusters' busiest days of first use, and how many of
                # the group's wallets made their first LayerZero transfer inside it.
                "first_use_from": use_from,
                "first_use_to": use_to,
                "in_first_use": counts["in_first_use"],
            }
        )
    return sorted(out, key=lambda g: -int(g["wallets"]))


def evaluate(desk_db: Path, answer_key_db: Path) -> dict[str, Any]:
    con = connect(desk_db, answer_key_db)
    try:
        dupes = _one(
            con, "SELECT count(*) - count(DISTINCT address) AS n FROM answer_key.bounty_list"
        )
        assert dupes["n"] == 0, "the bounty list should have one row per address"
        u = universe(con)
        p = policies(con, u)
        sweep = threshold_sweep(con)
        at_half = next(r for r in sweep if r["threshold"] == 0.5)
        gated = p["both_families"]["all"]
        # The sweep recomputes the rule from stored strengths. At the build's own
        # threshold it has to land exactly where the build did.
        assert (at_half["clusters"], at_half["wallets"]) == (gated["clusters"], gated["wallets"])
        return {
            "universe": u,
            "premise": premise(con, u["listed"]),
            "fanout": fanout(con),
            "policies": p,
            "gate_effect": gate_effect(p),
            "top_k": top_k(con),
            "threshold_sweep": sweep,
            "cluster_spread": cluster_spread(con),
            "report_coherence": report_coherence(con),
            "bootstrap": bootstrap(con, u["base_rate"]),
            "operator_groups": operator_groups(con),
        }
    finally:
        con.close()
