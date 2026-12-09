"""A case brief, drafted through the agent's three tools and nothing else.

This is the agent surface driven by a fixed procedure instead of a model: read
the cluster, its funder, its evidence and its case; simulate the action the
evidence supports; write down what a person needs in order to decide. Because it
goes through `ToolBox`, the brief can only say what the agent surface can see,
every statement in it carries the id it came from, and it can propose but never
apply.

The procedure is deliberately conservative. It proposes `exclude_cluster` only
when both evidence families fire, and otherwise proposes nothing: a cluster that
misses the bar is not thereby cleared, so the brief does not suggest clearing it.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel

from sybildesk.agent.tools import ToolBox
from sybildesk.ontology.desk import Desk

#: Said in every brief, because the data cannot rule it out.
CANNOT_SEE = (
    "What this cannot see: whether the funder is a person or an unlabelled service. "
    "A burst of first fundings followed by same-day LayerZero use is also what a quest "
    "campaign, a payroll or a team onboarding its own testers looks like."
)


class Brief(BaseModel):
    cluster_id: str
    proposal: str | None
    simulation: dict[str, Any] | None
    markdown: str
    citations: list[str]
    tool_calls: list[dict[str, Any]]
    drafted_by: str = "the agent surface (find, traverse, simulate); a person decides"


def short(address: str) -> str:
    return f"{address[:6]}…{address[-4:]}"


def _margin(signal: dict[str, Any], threshold: float) -> int:
    """How many of a firing signal's wallets would have to be carved out to stop it."""
    needed = math.ceil(threshold * int(signal["cluster_wallets"]) - 1e-9)
    return int(signal["wallets_inside"]) - needed + 1


def draft_brief(desk: Desk, cluster_id: str) -> Brief:
    tools = ToolBox(desk)
    found = tools.call(
        "find_objects",
        {"object_type": "cluster", "filters": {"cluster_id": cluster_id}, "limit": 1},
    )
    if not found["ok"] or not found["objects"]:
        return Brief(
            cluster_id=cluster_id,
            proposal=None,
            simulation=None,
            markdown=f"No cluster {cluster_id}.",
            citations=[],
            tool_calls=tools.transcript,
        )
    cluster = found["objects"][0]

    def follow(link: str) -> list[dict[str, Any]]:
        out = tools.call(
            "traverse_links", {"object_type": "cluster", "object_id": cluster_id, "link": link}
        )
        return list(out["objects"]) if out["ok"] else []

    funder = follow("anchored_on")[0]
    signals = follow("evidence")
    cases = follow("case")
    case = cases[0] if cases else None

    fired = [s for s in signals if s["fired"]]
    families = sorted({s["family"] for s in fired})
    reason = (
        "Both evidence families fire: "
        + "; ".join(f"{s['kind']} {s['wallets_inside']}/{s['cluster_wallets']}" for s in fired)
        + "."
    )
    sim = tools.call(
        "simulate_action",
        {"action": "exclude_cluster", "cluster_id": cluster_id, "reason": reason},
    )["simulation"]
    blocking = [f["precondition"] for f in sim["failures"]]
    procedural = {"case_exists", "case_is_open"}

    threshold = desk.store.evidence_threshold
    lines = [
        f"### {cluster_id} · rank {cluster['review_rank']} · {cluster['wallets']} wallets",
        "",
        f"**Claim.** {cluster['wallets']} wallets got their first ETH from "
        f"`{short(funder['address'])}`, which is not a labelled exchange, bridge or service, "
        f"between {cluster['first_funded_at'][:10]} and {cluster['last_funded_at'][:10]}."
        + (" The funder also used LayerZero itself." if funder["is_wallet"] else ""),
        "",
        f"**Evidence.** Families firing: {', '.join(families) or 'none'}.",
    ]
    for s in signals:
        state = "fired" if s["fired"] else "did not fire"
        lines.append(f"- `{s['signal_id']}` {state} ({s['strength']:.2f}): {s['detail']}")
    lines.append("")

    proposal: str | None = None
    if case and case["status"] != "open":
        lines.append(
            f"**Proposal.** None. `{case['case_id']}` is already {case['status']} "
            f"by {case['decided_by']}; reopening it is a person's call."
        )
    elif len(families) >= 2 and set(blocking) <= procedural:
        proposal = "exclude_cluster"
        first = "Open a case, then apply" if case is None else "Apply"
        lines.append(
            f"**Proposal.** {first} `exclude_cluster` with the reason below. Simulated: "
            + (
                "every precondition passes except that no case is open yet."
                if blocking
                else "every precondition passes."
            )
            + f" It would exclude {sim['diff']['wallets_excluded']} wallets."
        )
        lines += ["", f"> {reason}"]
        weakest = min(fired, key=lambda s: _margin(s, threshold))
        lines += [
            "",
            f"**What would change the call.** The weakest firing signal is "
            f"`{weakest['signal_id']}`: carving {_margin(weakest, threshold)} of its wallets "
            "out of the cluster would stop it firing, and the exclusion would then be refused.",
        ]
    else:
        missing = sorted({"funding", "behaviour"} - set(families))
        lines.append(
            "**Proposal.** None. Excluding needs both families and "
            f"{', '.join(missing) or 'the evidence'} does not fire. That is not a reason "
            "to clear the cluster either; a person can look further or leave it."
        )
    lines += ["", CANNOT_SEE]

    citations = [cluster_id, funder["address"], *(s["signal_id"] for s in signals)]
    if case:
        citations.append(case["case_id"])
    return Brief(
        cluster_id=cluster_id,
        proposal=proposal,
        simulation=sim,
        markdown="\n".join(lines),
        citations=citations,
        tool_calls=tools.transcript,
    )
