"""docs/eval.md, written from the results file and nothing else.

Every number in the eval document comes from `results.json` through this module,
so the document cannot drift from the run. The README's tables are checked
against the same file by `tests/test_readme.py`.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any


def jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    return value


def write_results(results: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(results), indent=2, sort_keys=True) + "\n")


def pct(x: float | None, places: int = 1) -> str:
    return "n/a" if x is None else f"{x * 100:.{places}f}%"


def num(n: int | None) -> str:
    return "n/a" if n is None else f"{n:,}"


def times(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1f}×"


def ratio(a: float | None, b: float | None) -> float | None:
    """a / b, or None when either is missing or b is zero (an empty half, say)."""
    return None if a is None or not b else a / b


POLICY_LABELS = {
    "shared_funder": "Shared funder only (every cluster member)",
    "funding_fires": "A funding signal fires",
    "behaviour_fires": "The behaviour signal fires",
    "one_family_only": "Exactly one family fires",
    "both_families": "**Both families fire (the desk's rule)**",
}


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return out


def _largest_group(grp: dict[str, Any]) -> list[str]:
    funded_from = datetime.fromisoformat(str(grp["funded_from"]))
    funded_to = datetime.fromisoformat(str(grp["funded_to"]))
    used_from = datetime.fromisoformat(str(grp["first_use_from"]))
    used_to = datetime.fromisoformat(str(grp["first_use_to"]))
    top = " It includes the top of the queue." if 1 in grp["ranks"] else ""
    same_day = funded_from.date() == funded_to.date()
    span = (
        f"between {funded_from:%H:%M} and {funded_to:%H:%M} UTC on {funded_from.day} "
        f"{funded_from:%B %Y}"
        if same_day
        else f"between {funded_from:%Y-%m-%d %H:%M} and {funded_to:%Y-%m-%d %H:%M} UTC"
    )
    return [
        f"The largest group is {num(grp['clusters'])} clusters and {num(grp['wallets'])} wallets."
        f"{top} Its wallets were first funded from {num(grp['clusters'])} different addresses "
        f"{span}. {num(grp['in_first_use'])} of the {num(grp['wallets'])} sent their first "
        f"LayerZero message between {used_from.day} and {used_to.day} {used_to:%B %Y}, "
        f"{(used_from - funded_from).days} days later. LayerZero listed "
        f"{pct(grp['agreement'])} of them.",
        "",
    ]


def render(r: dict[str, Any]) -> str:
    u = r["universe"]
    p = r["policies"]
    gated, naive = p["both_families"]["all"], p["shared_funder"]["all"]
    b = r["bootstrap"]
    lines = [
        "# Eval",
        "",
        "What the desk would flag, compared with what LayerZero listed. Written by `make eval` "
        "from `data/desk.duckdb` and `data/answer_key.duckdb`; every number below is also in "
        "[`data/eval/results.json`](../data/eval/results.json), which the README is tested "
        "against.",
        "",
        '## What "listed" means, and what it does not',
        "",
        f"A wallet is *listed* if it is on either of LayerZero's published lists: the initial list "
        f"({num(u['initial'])} of the desk's {num(u['wallets'])} wallets) or the bounty list "
        f"({num(u['bounty'])}). The two share no address. Together they list {num(u['listed'])} "
        f"wallets, a base rate of {pct(u['base_rate'])}.",
        "",
        "Listed is not the same as sybil. The bounty existed because LayerZero knew its own list "
        "had missed wallets, and both lists were drawn with evidence this data does not hold, "
        "such as activity on other chains. So the measure throughout is "
        "**agreement** with a careful outside reviewer, not precision: a flag the lists do not "
        "contain is unconfirmed, not wrong, and a listed wallet the desk does not flag may have "
        "been listed for a reason this data cannot show.",
        "",
        "The desk never opens the answer key. Only this eval holds both databases at once.",
        "",
        "## 1. Where LayerZero's listed wallets are",
        "",
        "By who sent each wallet its first ETH. The desk's only link between wallets is a shared "
        "first funder, and it deliberately ignores funders that are exchanges or bridges, because "
        "a thousand withdrawals from one exchange are a thousand customers, not one operator.",
        "",
    ]
    lines += _table(
        ["First funded by", "Wallets", "Listed", "Listing rate", "Share of all listed"],
        [
            [
                x["funded_by"],
                num(x["wallets"]),
                num(x["listed"]),
                pct(x["rate"]),
                pct(x["share_of_listed"]),
            ]
            for x in r["premise"]
        ],
    )
    visible = next(
        (x for x in r["premise"] if x["funded_by"] == "an unlabelled address that funded 10+"), None
    )
    lines += [
        "",
        f"The desk's clusters are the row *an unlabelled address that funded 10+*: at most "
        f"{pct(visible['share_of_listed'] if visible else None)} of what LayerZero listed is "
        "anywhere the desk can look. Most listed wallets were funded straight from an exchange, "
        "and whatever tied them together (deposit addresses, cross-chain patterns, behaviour on "
        "other chains) is not in this data.",
        "",
        "## 2. Does a shared funder mean anything on its own?",
        "",
        "Listing rate by how many wallets an unlabelled first funder funded.",
        "",
    ]
    lo = r["fanout"][0]
    hi = max(r["fanout"], key=lambda x: x["rate"] or 0)
    lines += _table(
        ["Funder funded", "Funders", "Wallets", "Listed", "Listing rate"],
        [
            [x["band"], num(x["funders"]), num(x["wallets"]), num(x["listed"]), pct(x["rate"])]
            for x in r["fanout"]
        ],
    )
    lines += [
        "",
        f"The listing rate rises with the funder's fan-out, from {pct(lo['rate'])} for wallets "
        f"whose funder funded only them to {pct(hi['rate'])} at {hi['band']}, then levels off. "
        "Even the best band is listed less than one time in five, which is why sharing a funder "
        "is where a claim starts, not evidence for it.",
        "",
        "## 3. The policies",
        "",
        "Each policy flags the members of the clusters it selects. *Dev* and *holdout* split the "
        "clusters by a hash of the funder address, so no cluster is in both.",
        "",
    ]
    rows = []
    for key, label in POLICY_LABELS.items():
        a, d, h = p[key]["all"], p[key]["dev"], p[key]["holdout"]
        rows.append(
            [
                label,
                num(a["clusters"]),
                num(a["wallets"]),
                num(a["listed"]),
                pct(a["agreement"]),
                times(a["lift"]),
                pct(d["agreement"]),
                pct(h["agreement"]),
                pct(a["share_of_listed"]),
            ]
        )
    lines += _table(
        [
            "Policy",
            "Clusters",
            "Wallets",
            "Listed",
            "Agreement",
            "× base rate",
            "Dev",
            "Holdout",
            "Share of all listed",
        ],
        rows,
    )
    gd, gh = p["both_families"]["dev"], p["both_families"]["holdout"]
    nd, nh = p["shared_funder"]["dev"], p["shared_funder"]["holdout"]
    lines += [
        "",
        f"Requiring both families moves agreement from {pct(naive['agreement'])} to "
        f"{pct(gated['agreement'])}. The halves disagree on the level ({pct(gd['agreement'])} "
        f"against {pct(gh['agreement'])}) because they disagree before the rule is applied "
        f"({pct(nd['agreement'])} against {pct(nh['agreement'])}); the rule's multiple over "
        f"shared-funder membership is {times(ratio(gd['agreement'], nd['agreement']))} in dev and "
        f"{times(ratio(gh['agreement'], nh['agreement']))} in holdout.",
        "",
        f"**Intervals.** {num(b['resamples'])} bootstrap resamples of whole clusters, because "
        "wallets in one cluster are listed or not together and are not independent draws:",
        "",
    ]
    lines += _table(
        ["Quantity", "Point", "95% interval"],
        [
            [
                "Agreement, shared funder only",
                pct(naive["agreement"]),
                f"{pct(b['shared_funder_agreement'][0])} to {pct(b['shared_funder_agreement'][1])}",
            ],
            [
                "Agreement, both families",
                pct(gated["agreement"]),
                f"{pct(b['both_families_agreement'][0])} to {pct(b['both_families_agreement'][1])}",
            ],
            [
                "Both families, × base rate",
                times(gated["lift"]),
                f"{times(b['both_families_lift_over_base_rate'][0])} to "
                f"{times(b['both_families_lift_over_base_rate'][1])}",
            ],
            [
                "Both families, × shared funder only",
                times(ratio(gated["agreement"], naive["agreement"])),
                f"{times(b['both_families_over_shared_funder'][0])} to "
                f"{times(b['both_families_over_shared_funder'][1])}",
            ],
        ],
    )
    g = r["gate_effect"]
    lines += [
        "",
        "## 4. What the rule throws away",
        "",
        f"Against flagging every cluster member, the two-family rule removes "
        f"**{pct(g['unlisted_flags_removed'], 0)} of the flags LayerZero did not make** and keeps "
        f"**{pct(g['listed_flags_kept'], 0)} of the ones it did**. That trade is the design: a "
        "wrongly excluded wallet loses an allocation and costs an appeal, so the desk asks for two "
        "independent kinds of evidence before it lets anyone exclude, and accepts missing most of "
        "what the lists caught.",
        "",
        "## 5. Down the queue",
        "",
        "The queue puts clusters with both families first, largest first. Agreement for the "
        "first *k* of them:",
        "",
    ]
    lines += _table(
        ["First k clusters", "Wallets", "Listed", "Agreement"],
        [
            [num(x["clusters"]), num(x["wallets"]), num(x["listed"]), pct(x["agreement"])]
            for x in r["top_k"]
        ],
    )
    lines += [
        "",
        "Size is a weak ordering. The top of the queue agrees a little more than the bottom, "
        "not enough to skip the bottom.",
        "",
        "## 6. Other thresholds",
        "",
        "A signal fires when at least half the cluster's wallets are inside it. The same rule at "
        "other thresholds, recomputed from the stored signal strengths:",
        "",
    ]
    strict = r["threshold_sweep"][-1]
    desk_t = next(x for x in r["threshold_sweep"] if x["threshold"] == 0.5)
    lines += _table(
        ["Threshold", "Clusters", "Wallets", "Listed", "Agreement"],
        [
            [
                f"{x['threshold']:.1f}" + (" (the desk's)" if x["threshold"] == 0.5 else ""),
                num(x["clusters"]),
                num(x["wallets"]),
                num(x["listed"]),
                pct(x["agreement"]),
            ]
            for x in r["threshold_sweep"]
        ],
    )
    lines += [
        "",
        (
            "Raising the bar does not raise agreement. The clusters with the tightest evidence "
            "include some of the ones LayerZero listed least, so a stricter threshold keeps "
            "proportionally more of them. "
            if strict["agreement"] < desk_t["agreement"]
            else "A stricter threshold flags fewer wallets and agrees more often. "
        )
        + "The threshold was not chosen blind: exploration looked at 0.3, 0.5 and 0.7 over all "
        "clusters before it was fixed at one half, and the table above is what that choice "
        "sits on.",
        "",
        "## 7. All or nothing",
        "",
        "How listing is spread across the clusters with both families:",
        "",
    ]
    lines += _table(
        ["Clusters where", "Clusters", "Wallets"],
        [[x["band"], num(x["clusters"]), num(x["wallets"])] for x in r["cluster_spread"]],
    )
    c = r["report_coherence"]
    spread = {x["band"]: x["clusters"] for x in r["cluster_spread"]}
    lines += [
        "",
        f"{num(spread.get('none listed', 0))} of the {num(gated['clusters'])} clusters have no "
        f"listed wallet and {num(spread.get('all listed', 0))} have every wallet listed. Where "
        "LayerZero's lists touch a cluster, they often take it whole, which is what they would "
        "look like if they were drawn around the same operators the desk draws. The clusters with "
        "none listed are the open question: missed by LayerZero, or wrongly flagged by the desk. "
        "This data cannot say which.",
        "",
        "## 8. Do bounty hunters draw the same lines?",
        "",
        "Bounty reports were written by independent hunters, each grouping wallets their own "
        f"way. Of the {num(c['clusters'])} clusters with both families and at least two "
        f"bounty-listed wallets, {num(c['one_report'])} had all of them in a single report, "
        f"and {pct(c['modal_share'])} of the {num(c['bounty_wallets'])} bounty-listed "
        "wallets in these clusters sit in their cluster's most common report. Where a hunter "
        "found part of a cluster, they mostly found it as one group.",
        "",
        "## 9. Claims that may be one operator",
        "",
        "The desk's only link between wallets is a shared first funder, so an operator who used "
        "several funders appears as several claims. Joining clusters with both families whose "
        "busiest funding hours start within three hours of each other, and whose busiest days of "
        "first use start within two days of each other, gives these groups of three or more:",
        "",
    ]
    lines += _table(
        ["Ranks", "Wallets", "Listed", "Agreement", "First funded", "First used LayerZero"],
        [
            [
                ", ".join(str(x) for x in grp["ranks"]),
                num(grp["wallets"]),
                num(grp["listed"]),
                pct(grp["agreement"]),
                f"{str(grp['funded_from'])[:16]} to {str(grp['funded_to'])[11:16]}"
                if str(grp["funded_from"])[:10] == str(grp["funded_to"])[:10]
                else f"{str(grp['funded_from'])[:16]} to {str(grp['funded_to'])[:16]}",
                f"{num(grp['in_first_use'])} between {str(grp['first_use_from'])[:10]} and "
                f"{str(grp['first_use_to'])[:10]}",
            ]
            for grp in r["operator_groups"]
        ],
    )
    lines += [
        "",
        *(_largest_group(r["operator_groups"][0]) if r["operator_groups"] else []),
        "Either the lists missed most of an operation, or this is something legitimate that "
        "looks coordinated, such as a team onboarding testers. Nothing in this data tells those "
        "apart, and that is the call the desk leaves to a person. Linking claims like these is "
        "the next signal the desk needs; it is not used yet.",
        "",
        "## What this does not show",
        "",
        "- That the desk is right. Agreement with LayerZero is agreement with another reviewer.",
        "- That the desk would have caught what LayerZero caught. It sees at most the share in "
        "section 1, by construction.",
        "- That the parameters are optimal. They are round numbers set before the final split, "
        "and section 6 shows the result is not robust to tightening them.",
        "- Anything about an agent. No language model is in the loop; the agent surface is "
        "tested for what it can and cannot do, not for judgement.",
        "",
    ]
    return "\n".join(lines)
