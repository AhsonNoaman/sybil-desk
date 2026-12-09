"""The agent surface: three tools, read-only, errors as data, and a brief with citations."""

from __future__ import annotations

from typing import Any

from sybildesk.agent.brief import draft_brief
from sybildesk.agent.tools import AGENT_MAX_ROWS, TOOLS, ToolBox, filterable
from sybildesk.ontology.desk import Desk
from sybildesk.ontology.objects import ObjectType


def test_there_are_exactly_three_tools_and_none_applies() -> None:
    assert [t["name"] for t in TOOLS] == ["find_objects", "traverse_links", "simulate_action"]
    for tool in TOOLS:
        assert tool["input_schema"]["additionalProperties"] is False
        assert "apply" not in tool["name"]


def test_tool_descriptions_are_generated_from_the_ontology() -> None:
    traverse = next(t for t in TOOLS if t["name"] == "traverse_links")
    simulate = next(t for t in TOOLS if t["name"] == "simulate_action")
    find = next(t for t in TOOLS if t["name"] == "find_objects")
    assert "anchored_on -> funder" in traverse["description"]
    assert "two_evidence_families" in simulate["description"]
    # Every type is described, with exactly the properties the desk accepts.
    for object_type, properties in filterable().items():
        assert f"- {object_type.value}: {', '.join(properties)}" in find["description"]
    assert set(filterable()) == set(ObjectType)


def test_a_tool_never_raises_at_the_agent(desk: Desk) -> None:
    tools = ToolBox(desk)
    bad: list[tuple[str, dict[str, Any]]] = [
        ("apply_action", {"action": "exclude_cluster"}),
        ("find_objects", {"object_type": "wallet", "filters": {"bogus": 1}}),
        ("find_objects", {"object_type": "planet"}),
        ("find_objects", {"object_type": "wallet", "limit": AGENT_MAX_ROWS + 1}),
        ("find_objects", {"object_type": "funder", "filters": {"is_service": "maybe"}}),
        ("find_objects", {"object_type": "cluster", "filters": {"families": "two"}}),
        ("find_objects", {"object_type": "decision", "filters": {"actor": "x"}}),
        ("traverse_links", {"object_type": "wallet", "object_id": "0xnone", "link": "funded_by"}),
        ("traverse_links", {"object_type": "wallet", "object_id": "0x1", "link": "members"}),
        ("simulate_action", {"action": "exclude_cluster", "cluster_id": "cl_x", "extra": 1}),
    ]
    for name, args in bad:
        result = tools.call(name, args)
        assert result["ok"] is False and result["error"], (name, args)
    assert [c["ok"] for c in tools.transcript] == [False] * len(bad)


def test_simulating_through_the_tools_changes_nothing(desk: Desk, ids: dict[str, str]) -> None:
    tools = ToolBox(desk)
    for action in ("open_case", "exclude_cluster", "clear_cluster", "reopen_case"):
        tools.call(
            "simulate_action", {"action": action, "cluster_id": ids["both"], "reason": "x" * 20}
        )
    assert len(desk.log) == 0


def test_every_object_comes_back_with_a_citable_id(desk: Desk, ids: dict[str, str]) -> None:
    out = ToolBox(desk).call(
        "traverse_links", {"object_type": "cluster", "object_id": ids["both"], "link": "evidence"}
    )
    assert {o["id"] for o in out["objects"]} == {
        f"{ids['both']}:{k}" for k in ("funding_burst", "same_amount", "activity_sync")
    }
    assert {o["type"] for o in out["objects"]} == {"signal"}


def test_brief_proposes_exclusion_only_with_both_families(desk: Desk, ids: dict[str, str]) -> None:
    assert draft_brief(desk, ids["both"]).proposal == "exclude_cluster"
    assert draft_brief(desk, ids["edge"]).proposal == "exclude_cluster"
    for name in ("funding", "behaviour", "quiet"):
        brief = draft_brief(desk, ids[name])
        assert brief.proposal is None
        assert "not a reason to clear" in brief.markdown


def test_brief_cites_only_objects_that_exist(desk: Desk, ids: dict[str, str]) -> None:
    brief = draft_brief(desk, ids["both"])
    for cited in brief.citations:
        kind = (
            ObjectType.SIGNAL
            if ":" in cited
            else ObjectType.CLUSTER
            if cited.startswith("cl_")
            else ObjectType.FUNDER
        )
        assert desk.get(kind, cited) is not None, cited


def test_brief_uses_only_the_three_tools_and_never_writes(desk: Desk, ids: dict[str, str]) -> None:
    brief = draft_brief(desk, ids["both"])
    assert {c["tool"] for c in brief.tool_calls} <= {t["name"] for t in TOOLS}
    assert len(desk.log) == 0


def test_brief_names_the_margin_that_would_change_the_call(desk: Desk, ids: dict[str, str]) -> None:
    # Every edge signal is at 5 of 10 with a threshold of half: one wallet flips it.
    brief = draft_brief(desk, ids["edge"])
    assert "carving 1 of its wallets" in brief.markdown


def test_brief_on_a_decided_case_proposes_nothing(desk: Desk, ids: dict[str, str]) -> None:
    from sybildesk.actions.actions import ActionRequest, Actor, apply

    person = Actor("analyst", "human")
    apply(desk, "open_case", ActionRequest(cluster_id=ids["both"]), person)
    reason = "Funded in one hour and active within one day."
    apply(desk, "exclude_cluster", ActionRequest(cluster_id=ids["both"], reason=reason), person)
    brief = draft_brief(desk, ids["both"])
    assert brief.proposal is None
    assert "already excluded" in brief.markdown
