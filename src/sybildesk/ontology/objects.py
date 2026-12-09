"""The six object types.

Four are built from the data and never change once built: Wallet, Funder,
Cluster, Signal. Two come from the decision log and are the only things the desk
writes: Case and Decision. Everything an analyst, the API or an agent sees is one
of these six, and every one of them has an id that can be cited.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ObjectType(StrEnum):
    WALLET = "wallet"
    FUNDER = "funder"
    CLUSTER = "cluster"
    SIGNAL = "signal"
    CASE = "case"
    DECISION = "decision"


class _Object(BaseModel):
    model_config = ConfigDict(frozen=True)

    @property
    def object_id(self) -> str:
        raise NotImplementedError


class Wallet(_Object):
    """An Ethereum address that used LayerZero from Ethereum before the snapshot."""

    address: str
    funder: str | None
    funding_status: Literal["funded", "no_record", "no_sender", "after_snapshot"]
    funded_at: datetime | None
    amount_eth: float | None
    # Kept as text: wei amounts overflow JSON numbers.
    amount_wei: str | None
    funding_tx: str | None
    first_layerzero_at: datetime | None
    last_layerzero_at: datetime | None
    layerzero_messages: int | None
    source_chains: int | None
    destination_chains: int | None
    projects: int | None
    # Derived from the decision log: excluded only if its cluster was excluded and
    # it was not carved out first.
    status: Literal["eligible", "excluded"] = "eligible"

    @property
    def object_id(self) -> str:
        return self.address


class Funder(_Object):
    """An address that sent at least one wallet its first ETH."""

    address: str
    wallets_funded: int
    first_funded_at: datetime
    last_funded_at: datetime
    is_service: bool
    service_name: str | None
    service_kind: str | None
    is_wallet: bool

    @property
    def object_id(self) -> str:
        return self.address


class Cluster(_Object):
    """A claim that a group of wallets is one operator. Not a fact: a claim."""

    cluster_id: str
    funder: str
    wallets: int
    first_funded_at: datetime
    last_funded_at: datetime
    review_rank: int
    funding_evidence: bool
    behaviour_evidence: bool
    families: int
    # Derived from the decision log.
    members_now: int | None = None
    case_status: Literal["none", "open", "excluded", "cleared"] = "none"

    @property
    def object_id(self) -> str:
        return self.cluster_id


class Signal(_Object):
    """One piece of evidence about a cluster, with the wallets inside it."""

    signal_id: str
    cluster_id: str
    kind: Literal["funding_burst", "same_amount", "activity_sync"]
    family: Literal["funding", "behaviour"]
    wallets_inside: int
    cluster_wallets: int
    strength: float
    fired: bool
    window_start: datetime | None
    window_end: datetime | None
    amount_wei: str | None
    detail: str

    @property
    def object_id(self) -> str:
        return self.signal_id


CaseStatus = Literal["open", "excluded", "cleared"]


class Case(_Object):
    """An analyst's review of one cluster. Its state is the log folded in order."""

    case_id: str
    cluster_id: str
    status: CaseStatus
    opened_by: str
    opened_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    reason: str | None
    removed_wallets: tuple[str, ...]
    decisions: int

    @property
    def object_id(self) -> str:
        return self.case_id


ActionName = Literal[
    "open_case", "exclude_cluster", "clear_cluster", "remove_wallet", "reopen_case"
]
ActorKind = Literal["human", "agent"]


class Decision(_Object):
    """One applied action. Appended to the log and never edited or deleted."""

    decision_id: str
    at: datetime
    action: ActionName
    case_id: str
    cluster_id: str
    actor: str
    actor_kind: ActorKind
    reason: str | None
    params: dict[str, Any]
    diff: dict[str, Any]

    @property
    def object_id(self) -> str:
        return self.decision_id


DeskObject = Wallet | Funder | Cluster | Signal | Case | Decision
