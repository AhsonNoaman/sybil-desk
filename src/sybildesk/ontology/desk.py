"""The desk: the read-only store plus the decision log, as one set of objects.

This is the single interface everything else uses. The API, the agent's tools
and the actions all ask the desk for objects and links, and none of them sees a
table. The current state of every case is not stored anywhere: it is the
decision log folded in order, recomputed whenever the log grows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sybildesk.actions.log import DecisionLog
from sybildesk.ontology.links import link
from sybildesk.ontology.objects import (
    Case,
    Cluster,
    Decision,
    DeskObject,
    ObjectType,
    Signal,
    Wallet,
)
from sybildesk.ontology.store import Store

MAX_PAGE = 200

#: What cases and decisions can be filtered on. They are folded from the log rather
#: than read from the store, so the store's FILTERABLE does not cover them.
LOG_FILTERABLE: dict[ObjectType, tuple[str, ...]] = {
    ObjectType.CASE: ("status", "cluster_id"),
    ObjectType.DECISION: ("case_id", "action", "actor_kind"),
}


def case_id_for(cluster_id: str) -> str:
    """A cluster has at most one case, so the case id is derived from the cluster's."""
    return "case_" + cluster_id.removeprefix("cl_")


@dataclass
class DeskState:
    """What the log says right now. Rebuilt from scratch each time the log grows."""

    log_length: int
    cases: dict[str, Case] = field(default_factory=dict)  # by cluster id
    removed: dict[str, set[str]] = field(default_factory=dict)  # cluster id -> carved out


def fold(decisions: list[Decision]) -> DeskState:
    state = DeskState(log_length=len(decisions))
    for d in decisions:
        current = state.cases.get(d.cluster_id)
        if d.action == "open_case":
            state.cases[d.cluster_id] = Case(
                case_id=d.case_id,
                cluster_id=d.cluster_id,
                status="open",
                opened_by=d.actor,
                opened_at=d.at,
                decided_by=None,
                decided_at=None,
                reason=None,
                removed_wallets=(),
                decisions=1,
            )
            continue
        if current is None:  # every other action is refused without an open case
            raise ValueError(f"{d.decision_id} acts on {d.case_id}, which was never opened")
        changes: dict[str, Any] = {"decisions": current.decisions + 1}
        if d.action == "exclude_cluster":
            changes |= {"status": "excluded", "decided_by": d.actor, "decided_at": d.at}
            changes["reason"] = d.reason
        elif d.action == "clear_cluster":
            changes |= {"status": "cleared", "decided_by": d.actor, "decided_at": d.at}
            changes["reason"] = d.reason
        elif d.action == "reopen_case":
            changes |= {"status": "open", "decided_by": None, "decided_at": None, "reason": None}
        elif d.action == "remove_wallet":
            address = str(d.params["address"])
            state.removed.setdefault(d.cluster_id, set()).add(address)
            changes["removed_wallets"] = (*current.removed_wallets, address)
        state.cases[d.cluster_id] = current.model_copy(update=changes)
    return state


class Desk:
    def __init__(self, store: Store, log: DecisionLog) -> None:
        self.store = store
        self.log = log
        self._state = fold(log.read())

    @property
    def state(self) -> DeskState:
        if self._state.log_length != len(self.log):
            self._state = fold(self.log.read())
        return self._state

    # -- derived state --------------------------------------------------------------------

    def case_for(self, cluster_id: str) -> Case | None:
        return self.state.cases.get(cluster_id)

    def case(self, case_id: str) -> Case | None:
        return next((c for c in self.state.cases.values() if c.case_id == case_id), None)

    def removed(self, cluster_id: str) -> set[str]:
        return set(self.state.removed.get(cluster_id, set()))

    def members_now(self, cluster_id: str) -> list[str]:
        removed = self.removed(cluster_id)
        return [a for a in self.store.members(cluster_id) if a not in removed]

    def excluded_wallets(self) -> list[tuple[str, Case]]:
        """Every wallet the desk currently excludes, with the case that excluded it."""
        out: list[tuple[str, Case]] = []
        for case in sorted(self.state.cases.values(), key=lambda c: c.case_id):
            if case.status == "excluded":
                out += [(a, case) for a in self.members_now(case.cluster_id)]
        return out

    def _wallet_status(self, wallet: Wallet) -> Wallet:
        cluster_id = self.store.cluster_of(wallet.address)
        if cluster_id is None:
            return wallet
        case = self.case_for(cluster_id)
        excluded = (
            case is not None
            and case.status == "excluded"
            and wallet.address not in self.removed(cluster_id)
        )
        return wallet.model_copy(update={"status": "excluded" if excluded else "eligible"})

    def _cluster_state(self, cluster: Cluster) -> Cluster:
        case = self.case_for(cluster.cluster_id)
        return cluster.model_copy(
            update={
                "members_now": cluster.wallets - len(self.removed(cluster.cluster_id)),
                "case_status": case.status if case else "none",
            }
        )

    # -- the object interface ----------------------------------------------------------------

    def get(self, object_type: ObjectType, object_id: str) -> DeskObject | None:
        if object_type in (ObjectType.WALLET, ObjectType.FUNDER):
            object_id = object_id.strip().lower()  # addresses are stored lower-case
        if object_type is ObjectType.WALLET:
            wallet = self.store.wallet(object_id)
            return self._wallet_status(wallet) if wallet else None
        if object_type is ObjectType.FUNDER:
            return self.store.funder(object_id)
        if object_type is ObjectType.CLUSTER:
            cluster = self.store.cluster(object_id)
            return self._cluster_state(cluster) if cluster else None
        if object_type is ObjectType.SIGNAL:
            return self.store.signal(object_id)
        if object_type is ObjectType.CASE:
            return self.case(object_id)
        return self.log.get(object_id)

    def queue(self, limit: int = 50, offset: int = 0) -> list[Cluster]:
        limit = min(limit, MAX_PAGE)
        return [self._cluster_state(c) for c in self.store.queue(limit, offset)]

    def find(
        self,
        object_type: ObjectType,
        filters: dict[str, Any] | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[DeskObject]:
        filters = filters or {}
        limit = min(limit, MAX_PAGE)
        allowed = LOG_FILTERABLE.get(object_type)
        if allowed is not None:
            unknown = sorted(set(filters) - set(allowed))
            if unknown:
                raise ValueError(
                    f"cannot filter {object_type.value} on {unknown}; can on {sorted(allowed)}"
                )
        if object_type is ObjectType.CASE:
            cases = sorted(self.state.cases.values(), key=lambda c: c.case_id)
            matched = [c for c in cases if all(getattr(c, k) == v for k, v in filters.items())]
            return list(matched[offset : offset + limit])
        if object_type is ObjectType.DECISION:
            decisions = self.log.read()
            matched_d = [
                d for d in decisions if all(getattr(d, k) == v for k, v in filters.items())
            ]
            return list(matched_d[offset : offset + limit])
        found = self.store.find(object_type, filters, limit, offset)
        return [self._enrich(o) for o in found]

    def _enrich(self, obj: DeskObject) -> DeskObject:
        if isinstance(obj, Wallet):
            return self._wallet_status(obj)
        if isinstance(obj, Cluster):
            return self._cluster_state(obj)
        return obj

    def traverse(
        self,
        object_type: ObjectType,
        object_id: str,
        link_name: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list[DeskObject]:
        """Follow a named link from one object. Raises KeyError for an unknown link
        and LookupError for an object that does not exist."""
        lt = link(object_type, link_name)
        source = self.get(object_type, object_id)
        if source is None:
            raise LookupError(f"no {object_type.value} {object_id!r}")
        page = slice(offset, offset + min(limit, MAX_PAGE)) if lt.many else slice(0, 1)
        return self._resolve(lt.name, source, page)

    def _resolve(self, name: str, source: DeskObject, page: slice) -> list[DeskObject]:
        def wallets(addresses: list[str]) -> list[DeskObject]:
            return [self._wallet_status(w) for w in self.store.wallets(addresses[page])]

        def one(obj: DeskObject | None) -> list[DeskObject]:
            return [obj] if obj is not None else []

        if name == "funded_by":
            assert isinstance(source, Wallet)
            return one(self.store.funder(source.funder)) if source.funder else []
        if name == "funded":
            assert page.stop is not None
            addresses = self.store.funded_by(source.object_id, page.stop - page.start, page.start)
            return [self._wallet_status(w) for w in self.store.wallets(addresses)]
        if name == "anchored_on":
            assert isinstance(source, Cluster)
            return one(self.store.funder(source.funder))
        if name == "anchors":
            cluster_id = self.store.cluster_anchored_on(source.object_id)
            return one(self.get(ObjectType.CLUSTER, cluster_id)) if cluster_id else []
        if name == "members":
            return wallets(self.members_now(source.object_id))
        if name == "member_of":
            cluster_id = self.store.cluster_of(source.object_id)
            if cluster_id is None or source.object_id in self.removed(cluster_id):
                return []
            return one(self.get(ObjectType.CLUSTER, cluster_id))
        if name == "evidence":
            evidence: list[DeskObject] = list(self.store.signals_for(source.object_id))
            return evidence[page]
        if name == "about":
            assert isinstance(source, Signal)
            return one(self.get(ObjectType.CLUSTER, source.cluster_id))
        if name == "inside":
            return wallets(self.store.signal_members(source.object_id))
        if name == "signals":
            signals: list[DeskObject] = list(self.store.signals_containing(source.object_id))
            return signals[page]
        if name == "case":
            return one(self.case_for(source.object_id))
        if name == "cluster":
            assert isinstance(source, Case)
            return one(self.get(ObjectType.CLUSTER, source.cluster_id))
        if name == "decisions":
            decisions: list[DeskObject] = [
                d for d in self.log.read() if d.case_id == source.object_id
            ]
            return decisions[page]
        if name == "on_case":
            assert isinstance(source, Decision)
            return one(self.case(source.case_id))
        raise KeyError(name)
