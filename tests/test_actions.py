"""Actions: each precondition refuses what it should, and the log only ever grows."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sybildesk.actions.actions import (
    ACTION_TYPES,
    ActionRequest,
    Actor,
    apply,
    evidence_now,
    simulate,
)
from sybildesk.actions.log import DecisionLog
from sybildesk.ontology.desk import Desk
from sybildesk.ontology.objects import ActionName, ObjectType, Wallet
from sybildesk.ontology.store import Store

ANALYST = Actor("analyst", "human")
REASON = "Funded in one hour and active within one day."


def act(desk: Desk, action: ActionName, cluster_id: str, **kw: str) -> list[str]:
    """Apply as a person; return the names of any failed preconditions."""
    result = apply(desk, action, ActionRequest(cluster_id=cluster_id, **kw), ANALYST)
    return [f.precondition for f in result.failures]


def failed(desk: Desk, action: ActionName, cluster_id: str, **kw: str) -> list[str]:
    result = simulate(desk, action, ActionRequest(cluster_id=cluster_id, **kw))
    return [f.precondition for f in result.failures]


def test_every_declared_precondition_can_fail(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> None:
    seen: set[str] = set()
    seen |= set(failed(desk, "open_case", "cl_nonexistent"))  # cluster_exists
    seen |= set(failed(desk, "exclude_cluster", ids["funding"], reason="short"))  # case, reason
    assert act(desk, "open_case", ids["funding"]) == []
    seen |= set(failed(desk, "open_case", ids["funding"]))  # no_case_yet
    seen |= set(failed(desk, "exclude_cluster", ids["funding"], reason=REASON))  # families
    seen |= set(failed(desk, "reopen_case", ids["funding"], reason=REASON))  # case_is_decided
    other = members["both"][0]
    seen |= set(failed(desk, "remove_wallet", ids["funding"], address=other, reason=REASON))
    assert act(desk, "clear_cluster", ids["funding"], reason=REASON) == []
    seen |= set(failed(desk, "clear_cluster", ids["funding"], reason=REASON))  # case_is_open
    assert act(desk, "open_case", ids["quiet"]) == []
    for address in members["quiet"][1:]:
        assert act(desk, "remove_wallet", ids["quiet"], address=address, reason=REASON) == []
    seen |= set(failed(desk, "exclude_cluster", ids["quiet"], reason=REASON))  # one wallet left
    declared = {p for a in ACTION_TYPES.values() for p in a.preconditions}
    assert declared <= seen, declared - seen


def test_exclude_needs_both_families(desk: Desk, ids: dict[str, str]) -> None:
    for name in ("funding", "behaviour", "quiet"):
        act(desk, "open_case", ids[name])
        assert "two_evidence_families" in failed(desk, "exclude_cluster", ids[name], reason=REASON)
    act(desk, "open_case", ids["both"])
    assert act(desk, "exclude_cluster", ids["both"], reason=REASON) == []


def test_exclusion_reaches_every_member(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> None:
    act(desk, "open_case", ids["both"])
    act(desk, "exclude_cluster", ids["both"], reason=REASON)
    for address in members["both"]:
        wallet = desk.get(ObjectType.WALLET, address)
        assert isinstance(wallet, Wallet) and wallet.status == "excluded"
    assert {a for a, _ in desk.excluded_wallets()} == set(members["both"])


def test_carving_out_can_only_weaken_evidence(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> None:
    act(desk, "open_case", ids["edge"])
    before = evidence_now(desk, ids["edge"])
    # The edge cluster's outside wallets are the last five. Removing them leaves every
    # signal exactly where it was: the denominator does not shrink with carve-outs.
    for address in members["edge"][5:]:
        assert (
            act(
                desk,
                "remove_wallet",
                ids["edge"],
                address=address,
                reason="Not part of it, per review.",
            )
            == []
        )
    after = evidence_now(desk, ids["edge"])
    assert [s["strength_now"] for s in after["signals"]] == [
        s["strength_now"] for s in before["signals"]
    ]
    # One wallet from inside every window takes all three below half.
    assert (
        act(
            desk,
            "remove_wallet",
            ids["edge"],
            address=members["edge"][0],
            reason="Owner proved separate.",
        )
        == []
    )
    assert failed(desk, "exclude_cluster", ids["edge"], reason=REASON) == ["two_evidence_families"]


def test_remove_wallet_shows_what_it_would_do_to_the_evidence(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> None:
    act(desk, "open_case", ids["edge"])
    result = simulate(
        desk,
        "remove_wallet",
        ActionRequest(cluster_id=ids["edge"], address=members["edge"][0], reason=REASON),
    )
    assert result.ok
    assert result.diff["families_now"] == {"before": ["behaviour", "funding"], "after": []}


def test_an_agent_can_simulate_but_never_apply(desk: Desk, ids: dict[str, str]) -> None:
    agent = Actor("drafter", "agent")
    assert simulate(desk, "open_case", ActionRequest(cluster_id=ids["both"])).ok
    result = apply(desk, "open_case", ActionRequest(cluster_id=ids["both"]), agent)
    assert not result.ok and not result.applied
    assert [f.precondition for f in result.failures] == ["actor_is_human"]
    assert len(desk.log) == 0


def test_a_person_has_to_give_a_name(desk: Desk, ids: dict[str, str]) -> None:
    result = apply(desk, "open_case", ActionRequest(cluster_id=ids["both"]), Actor("  ", "human"))
    assert [f.precondition for f in result.failures] == ["actor_is_human"]


def test_simulate_writes_nothing(desk: Desk, ids: dict[str, str], log_path: Path) -> None:
    for action in ACTION_TYPES:
        simulate(desk, action, ActionRequest(cluster_id=ids["both"], reason=REASON))
    assert len(desk.log) == 0
    assert not log_path.exists()


def test_reopening_restores_wallets_and_keeps_the_history(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> None:
    act(desk, "open_case", ids["both"])
    act(desk, "exclude_cluster", ids["both"], reason=REASON)
    assert act(desk, "reopen_case", ids["both"], reason="Appeal received from one holder.") == []
    assert desk.excluded_wallets() == []
    case = desk.case_for(ids["both"])
    assert case is not None and case.status == "open" and case.decisions == 3
    assert [d.action for d in desk.log.read()] == ["open_case", "exclude_cluster", "reopen_case"]


def test_the_log_only_grows(desk: Desk, ids: dict[str, str], log_path: Path) -> None:
    act(desk, "open_case", ids["both"])
    first = log_path.read_bytes()
    act(desk, "exclude_cluster", ids["both"], reason=REASON)
    act(desk, "reopen_case", ids["both"], reason="Appeal received from one holder.")
    assert log_path.read_bytes().startswith(first)
    assert len(log_path.read_text().splitlines()) == 3


def test_state_is_the_log_folded_again(
    desk: Desk, store: Store, ids: dict[str, str], members: dict[str, list[str]], log_path: Path
) -> None:
    act(desk, "open_case", ids["both"])
    act(
        desk,
        "remove_wallet",
        ids["both"],
        address=members["both"][3],
        reason="Owner proved separate.",
    )
    act(desk, "exclude_cluster", ids["both"], reason=REASON)
    fresh = Desk(store, DecisionLog(log_path))
    assert fresh.state.cases == desk.state.cases
    assert fresh.removed(ids["both"]) == {members["both"][3]}


def test_decisions_record_who_when_and_why(desk: Desk, ids: dict[str, str]) -> None:
    at = datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    apply(desk, "open_case", ActionRequest(cluster_id=ids["both"]), ANALYST, clock=lambda: at)
    result = apply(
        desk,
        "exclude_cluster",
        ActionRequest(cluster_id=ids["both"], reason=REASON),
        ANALYST,
        clock=lambda: at,
    )
    decision = desk.log.get(result.decision_id or "")
    assert decision is not None
    assert (decision.actor, decision.actor_kind, decision.at, decision.reason) == (
        "analyst",
        "human",
        at,
        REASON,
    )
    assert decision.diff["wallets_excluded"] == 12


def test_two_people_cannot_both_decide_the_same_case(desk: Desk, ids: dict[str, str]) -> None:
    act(desk, "open_case", ids["both"])
    results = []

    def decide(action: ActionName) -> None:
        results.append(
            apply(desk, action, ActionRequest(cluster_id=ids["both"], reason=REASON), ANALYST)
        )

    threads = [
        threading.Thread(target=decide, args=(a,)) for a in ("exclude_cluster", "clear_cluster") * 4
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(r.applied for r in results) == 1
    assert len(desk.log) == 2


def test_a_corrupt_log_line_is_refused_with_its_line_number(log_path: Path, store: Store) -> None:
    log_path.write_text('{"not": "a decision"}\n')
    with pytest.raises(ValueError, match=":1 is not a valid decision"):
        DecisionLog(log_path)
