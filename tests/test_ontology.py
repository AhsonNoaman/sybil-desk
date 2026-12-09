"""Objects and links: every link resolves, inverses agree, and the store cannot write."""

from __future__ import annotations

import duckdb
import pytest

from sybildesk.agent.tools import TYPE_OF
from sybildesk.ontology.desk import Desk
from sybildesk.ontology.links import BY_NAME, LINKS, link, links_from
from sybildesk.ontology.objects import ObjectType
from sybildesk.ontology.store import Store


def test_every_link_has_a_declared_inverse_going_back() -> None:
    for lt in LINKS:
        inverse = BY_NAME[(lt.target, lt.inverse)]
        assert inverse.target == lt.source
        assert inverse.inverse == lt.name


def test_every_object_type_has_links() -> None:
    for t in ObjectType:
        assert links_from(t), f"{t.value} has no links"


def test_unknown_link_names_the_ones_that_exist() -> None:
    with pytest.raises(KeyError, match="funded_by"):
        link(ObjectType.WALLET, "members")


def _sample(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> dict[ObjectType, str]:
    from sybildesk.actions.actions import ActionRequest, Actor, apply

    apply(desk, "open_case", ActionRequest(cluster_id=ids["both"]), Actor("tester", "human"))
    case = desk.case_for(ids["both"])
    assert case is not None
    return {
        ObjectType.WALLET: members["both"][0],
        ObjectType.FUNDER: desk.store.cluster(ids["both"]).funder,  # type: ignore[union-attr]
        ObjectType.CLUSTER: ids["both"],
        ObjectType.SIGNAL: f"{ids['both']}:funding_burst",
        ObjectType.CASE: case.case_id,
        ObjectType.DECISION: "d00001",
    }


def test_every_link_resolves_to_its_declared_type(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> None:
    sample = _sample(desk, ids, members)
    for lt in LINKS:
        out = desk.traverse(lt.source, sample[lt.source], lt.name, limit=200)
        assert out, f"{lt.source.value}.{lt.name} returned nothing"
        assert all(TYPE_OF[type(o)] == lt.target for o in out)
        if not lt.many:
            assert len(out) == 1


def test_following_a_link_and_its_inverse_comes_back(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> None:
    sample = _sample(desk, ids, members)
    for lt in LINKS:
        for target in desk.traverse(lt.source, sample[lt.source], lt.name, limit=200):
            back = desk.traverse(lt.target, target.object_id, lt.inverse, limit=200)
            assert sample[lt.source] in {o.object_id for o in back}, f"{lt.name} / {lt.inverse}"


def test_members_are_exactly_the_wallets_with_that_funder(
    desk: Desk, ids: dict[str, str], members: dict[str, list[str]]
) -> None:
    out = desk.traverse(ObjectType.CLUSTER, ids["both"], "members", limit=200)
    assert [w.object_id for w in out] == members["both"]


def test_paging_never_returns_more_than_asked(desk: Desk, ids: dict[str, str]) -> None:
    first = desk.traverse(ObjectType.CLUSTER, ids["both"], "members", limit=5)
    second = desk.traverse(ObjectType.CLUSTER, ids["both"], "members", limit=5, offset=5)
    assert len(first) == len(second) == 5
    assert not {w.object_id for w in first} & {w.object_id for w in second}


def test_lookups_ignore_address_case(desk: Desk, members: dict[str, list[str]]) -> None:
    address = members["both"][0]
    assert desk.get(ObjectType.WALLET, address.upper().replace("0X", "0x")) is not None


def test_find_only_filters_on_whitelisted_properties(desk: Desk) -> None:
    with pytest.raises(ValueError, match="cannot filter"):
        desk.find(ObjectType.WALLET, {"address; DROP TABLE wallet": "x"})
    with pytest.raises(ValueError, match="cannot filter"):
        desk.find(ObjectType.CASE, {"reason": "x"})


def test_find_clusters_by_evidence(desk: Desk, ids: dict[str, str]) -> None:
    both = desk.find(ObjectType.CLUSTER, {"families": 2})
    assert {c.object_id for c in both} == {ids["both"], ids["edge"]}


def test_the_store_cannot_write(store: Store) -> None:
    with pytest.raises(duckdb.Error):
        store._con.execute("DELETE FROM wallet")
