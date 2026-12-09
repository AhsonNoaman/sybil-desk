"""The typed links between objects.

A link is written down once, here, with its direction, its target type and
whether it returns one object or many. Nothing that uses the desk writes a join:
it asks for a link by name, and `Desk.traverse` knows how to follow it.
"""

from __future__ import annotations

from dataclasses import dataclass

from sybildesk.ontology.objects import ObjectType

W, F, C, S, K, D = (
    ObjectType.WALLET,
    ObjectType.FUNDER,
    ObjectType.CLUSTER,
    ObjectType.SIGNAL,
    ObjectType.CASE,
    ObjectType.DECISION,
)


@dataclass(frozen=True)
class LinkType:
    name: str
    source: ObjectType
    target: ObjectType
    many: bool
    inverse: str
    meaning: str


LINKS: tuple[LinkType, ...] = (
    LinkType("funded_by", W, F, False, "funded", "who sent this wallet its first ETH"),
    LinkType("funded", F, W, True, "funded_by", "the wallets this address sent first ETH to"),
    LinkType("anchored_on", C, F, False, "anchors", "the shared funder the claim rests on"),
    LinkType("anchors", F, C, False, "anchored_on", "the cluster built on this funder, if any"),
    LinkType("members", C, W, True, "member_of", "wallets in the claim, minus any carved out"),
    LinkType("member_of", W, C, False, "members", "the cluster this wallet is in, if any"),
    LinkType("evidence", C, S, True, "about", "the three signals checked for this cluster"),
    LinkType("about", S, C, False, "evidence", "the cluster this signal is evidence about"),
    LinkType("inside", S, W, True, "signals", "the wallets inside this signal's window"),
    LinkType("signals", W, S, True, "inside", "the signals whose window this wallet is in"),
    LinkType("case", C, K, False, "cluster", "the analyst's review of this cluster, if opened"),
    LinkType("cluster", K, C, False, "case", "the cluster under review"),
    LinkType("decisions", K, D, True, "on_case", "every action applied to this case, in order"),
    LinkType("on_case", D, K, False, "decisions", "the case this decision was applied to"),
)

BY_NAME: dict[tuple[ObjectType, str], LinkType] = {(link.source, link.name): link for link in LINKS}


def link(source: ObjectType, name: str) -> LinkType:
    try:
        return BY_NAME[(source, name)]
    except KeyError:
        names = sorted(lt.name for lt in LINKS if lt.source == source)
        raise KeyError(f"{source.value} has no link {name!r}; it has {names}") from None


def links_from(source: ObjectType) -> list[LinkType]:
    return [lt for lt in LINKS if lt.source == source]
