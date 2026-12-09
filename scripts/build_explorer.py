"""Build docs/index.html: every cluster as a dandelion, and the numbers behind the rule.

    make explorer

GitHub Pages serves `docs/` as the project site, so the committed page is the deployment. It
is one self-contained HTML file: the data is inlined, nothing is fetched, and it opens with a
double click. CI cannot rebuild it, because rebuilding needs the 380 MB of source files that
are not in the repository; `tests/test_explorer.py` builds it from the synthetic fixture instead.

Each cluster is drawn as a dandelion. The funder is the centre and every wallet it funded is a
seed, spaced around the head in the order the wallets were funded:

- a seed sits **on the ring** when the wallet's first LayerZero message fell inside the
  cluster's busiest day (the `activity_sync` window), and drifts outwards the further away it
  was, on a square-root scale out to two years;
- a seed keeps its **stalk** when the wallet was funded inside the cluster's busiest hour (the
  `funding_burst` window);
- a seed is **coloured** when LayerZero listed the wallet, blue for its own initial list and
  orange for the community bounty, and grey when it did not.

So a cluster that both signal families describe looks like an intact dandelion clock, and an
ordinary shared funder looks like one that has been blown. The colour is the answer key, which
the desk never sees; the page shows it so the reader can judge the rule.

The page embeds derived data only. There is no wallet address anywhere in it: a seed is two
characters, a distance step and a set of flags. A cluster is named by its id, which carries
the first ten hex digits of its funder. `tests/test_explorer.py` fails if a full address
appears.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb

from sybildesk import paths

TEMPLATE = Path(__file__).resolve().parent / "explorer_template.html"

#: A seed this far or further from its cluster's busiest day sits on the outermost ring. The
#: furthest seed in the real data is about 1.6 years out.
FAR_HOURS = 2 * 365 * 24

#: Distance steps outside the window, 1 to 35, so one base-36 character holds a seed's distance
#: and 0 means inside the window.
DISTANCE_STEPS = 35
BASE36 = "0123456789abcdefghijklmnopqrstuvwxyz"

#: One hex character of flags per seed.
FLAG_INITIAL, FLAG_BOUNTY, FLAG_BURST, FLAG_AMOUNT = 1, 2, 4, 8

SIGNAL_ORDER = ("funding_burst", "same_amount", "activity_sync")

SEEDS = """
SELECT
    cm.cluster_id,
    w.first_layerzero_at,
    sync.window_start,
    sync.window_end,
    sm_sync.address IS NOT NULL AS in_sync,
    sm_burst.address IS NOT NULL AS in_burst,
    sm_amount.address IS NOT NULL AS in_amount,
    i.address IS NOT NULL AS on_initial,
    b.address IS NOT NULL AS on_bounty
FROM cluster_member cm
JOIN queue q USING (cluster_id)
JOIN wallet w ON w.address = cm.address
JOIN signal sync ON sync.cluster_id = cm.cluster_id AND sync.kind = 'activity_sync'
LEFT JOIN signal_member sm_sync
    ON sm_sync.signal_id = cm.cluster_id || ':activity_sync' AND sm_sync.address = cm.address
LEFT JOIN signal_member sm_burst
    ON sm_burst.signal_id = cm.cluster_id || ':funding_burst' AND sm_burst.address = cm.address
LEFT JOIN signal_member sm_amount
    ON sm_amount.signal_id = cm.cluster_id || ':same_amount' AND sm_amount.address = cm.address
LEFT JOIN ak.initial_list i ON i.address = cm.address
LEFT JOIN ak.bounty_list b ON b.address = cm.address
ORDER BY q.review_rank, w.funded_at, cm.address
"""

CLUSTERS = """
SELECT q.review_rank, q.cluster_id, q.wallets, q.families, q.funding_evidence,
       q.behaviour_evidence, c.first_funded_at, c.last_funded_at, f.is_wallet
FROM queue q
JOIN cluster c USING (cluster_id)
JOIN funder f ON f.address = c.funder
ORDER BY q.review_rank
"""

SIGNALS = """
SELECT cluster_id, kind, wallets_inside, strength, fired, window_start, amount_wei
FROM signal
"""


def distance_step(hours: float) -> int:
    """0 inside the window; otherwise 1 to DISTANCE_STEPS on a square-root scale, never 0.

    Square root rather than log: most seeds that miss the busiest day miss it by weeks or
    months, and a log scale piles them all against the outer edge, where they read as a second
    head. A square root spreads a day, a week, a month and a year across the radius.
    """
    if hours <= 0:
        return 0
    share = math.sqrt(min(hours, FAR_HOURS) / FAR_HOURS)
    return min(DISTANCE_STEPS, max(1, math.ceil(share * DISTANCE_STEPS)))


def hours_outside(t: datetime, start: datetime, end: datetime) -> float:
    if t < start:
        return (start - t).total_seconds() / 3600
    if t > end:
        return (t - end).total_seconds() / 3600
    return 0.0


def _minute(t: datetime | None) -> str | None:
    return None if t is None else t.strftime("%Y-%m-%d %H:%M")


def _open(desk_db: Path, answer_key_db: Path) -> duckdb.DuckDBPyConnection:
    """Both databases, read-only, in a connection of their own, as the eval opens them.

    Attaching the answer key to a connection opened on the desk file would attach it
    to every connection this process has open on that file.
    """
    con = duckdb.connect()
    for path, alias in ((desk_db, "desk"), (answer_key_db, "ak")):
        quoted = str(path.resolve()).replace("'", "''")
        con.execute(f"ATTACH '{quoted}' AS {alias} (READ_ONLY)")
    con.execute("USE desk")
    return con


def collect(desk_db: Path, answer_key_db: Path, results: dict[str, Any]) -> dict[str, Any]:
    """Everything the page draws, from the two databases and the eval's results."""
    con = _open(desk_db, answer_key_db)
    try:
        seeds: dict[str, list[str]] = {}
        listed: dict[str, list[int]] = {}
        for cid, first_use, start, end, in_sync, in_burst, in_amount, ini, bty in con.execute(
            SEEDS
        ).fetchall():
            step = 0 if in_sync else distance_step(hours_outside(first_use, start, end))
            flags = (
                (FLAG_INITIAL if ini else 0)
                | (FLAG_BOUNTY if bty else 0)
                | (FLAG_BURST if in_burst else 0)
                | (FLAG_AMOUNT if in_amount else 0)
            )
            seeds.setdefault(cid, []).append(BASE36[step] + format(flags, "x"))
            counts = listed.setdefault(cid, [0, 0])
            counts[0] += bool(ini)
            counts[1] += bool(bty)

        signals: dict[str, dict[str, tuple[Any, ...]]] = {}
        for cid, kind, inside, strength, fired, start, amount in con.execute(SIGNALS).fetchall():
            signals.setdefault(cid, {})[kind] = (inside, strength, fired, start, amount)

        group_of: dict[str, int] = {}
        for g, group in enumerate(results["operator_groups"]):
            for cid in group["cluster_ids"]:
                group_of[cid] = g

        clusters = []
        for rank, cid, n, fam, fe, be, first, last, funder_is_wallet in con.execute(
            CLUSTERS
        ).fetchall():
            sig = signals[cid]
            amount = sig["same_amount"][4]
            clusters.append(
                {
                    "r": rank,
                    "id": cid,
                    "n": n,
                    "fam": fam,
                    "fe": bool(fe),
                    "be": bool(be),
                    "sig": [
                        [sig[k][0], round(sig[k][1], 4), int(bool(sig[k][2]))] for k in SIGNAL_ORDER
                    ],
                    "wb": _minute(sig["funding_burst"][3]),
                    "ws": _minute(sig["activity_sync"][3]),
                    "amt": None if amount is None else f"{int(amount) / 10**18:.6g}",
                    "f0": first.date().isoformat(),
                    "f1": last.date().isoformat(),
                    "li": listed[cid][0],
                    "lb": listed[cid][1],
                    "g": group_of.get(cid),
                    "fw": bool(funder_is_wallet),
                    "s": "".join(seeds[cid]),
                }
            )
        parameters = dict(con.execute("SELECT name, value FROM parameter").fetchall())
    finally:
        con.close()

    keep = (
        "universe",
        "premise",
        "policies",
        "bootstrap",
        "gate_effect",
        "threshold_sweep",
        "top_k",
        "cluster_spread",
        "operator_groups",
    )
    return {
        "clusters": clusters,
        "results": {k: results[k] for k in keep},
        "parameters": parameters,
        "far_hours": FAR_HOURS,
        "steps": DISTANCE_STEPS,
    }


def render(data: dict[str, Any], template: str) -> str:
    """Inline the data into the template.

    `<` is escaped inside the JSON so no string in it can close the script element, whatever
    the data holds; JSON.parse reads the escape back as the same character.
    """
    payload = json.dumps(data, separators=(",", ":"), sort_keys=True).replace("<", "\\u003c")
    if template.count("__DATA__") != 1:
        raise ValueError("the template must hold exactly one __DATA__ placeholder")
    return template.replace("__DATA__", payload)


def build(desk_db: Path, answer_key_db: Path, results_path: Path, out: Path) -> dict[str, Any]:
    results = json.loads(results_path.read_text())
    data = collect(desk_db, answer_key_db, results)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data, TEMPLATE.read_text()))
    (out.parent / ".nojekyll").touch()
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the explorer page for GitHub Pages.")
    parser.add_argument("--desk", type=Path, default=paths.DESK_DB)
    parser.add_argument("--answer-key", type=Path, default=paths.ANSWER_KEY_DB)
    parser.add_argument("--results", type=Path, default=paths.EVAL_DIR / "results.json")
    parser.add_argument("--out", type=Path, default=paths.DOCS_DIR / "index.html")
    args = parser.parse_args()
    data = build(args.desk, args.answer_key, args.results, args.out)
    size = args.out.stat().st_size
    print(f"wrote {args.out}: {len(data['clusters'])} clusters, {size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
