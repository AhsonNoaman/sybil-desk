"""The five actions, and the preconditions each one has to pass.

An action is the only way anything on the desk changes. Each is declared once
below with its parameters and its preconditions, and every call goes through the
same two steps:

* `simulate` checks the preconditions and computes what would change. It writes
  nothing, and anyone may call it, including the agent.
* `apply` takes the log's lock, runs the same checks again against the current
  state, refuses any actor that is not a person, and appends one decision.

A failed precondition comes back as data: its name and a sentence a person can
act on. Nothing raises at the caller over a business rule, because the caller
(an analyst, or an agent drafting a proposal) is meant to read the failure and
respond to it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from sybildesk.ontology.desk import Desk, case_id_for
from sybildesk.ontology.objects import ActionName, ActorKind, Case, Decision

#: A reason is what an appeal reads later, so it has to be a sentence, not "sybil".
MIN_REASON_CHARS = 12

#: A cluster of one is a wallet, not a claim about an operator.
MIN_WALLETS_TO_EXCLUDE = 2


@dataclass(frozen=True)
class Actor:
    name: str
    kind: ActorKind


class ActionRequest(BaseModel):
    """The parameters every action takes. Unused ones are ignored."""

    cluster_id: str
    reason: str | None = None
    address: str | None = None


class Failure(BaseModel):
    precondition: str
    message: str


class ActionResult(BaseModel):
    action: ActionName
    cluster_id: str
    ok: bool
    failures: list[Failure]
    diff: dict[str, Any]
    applied: bool = False
    decision_id: str | None = None
    #: Always true. Here so that every result says it, including the agent's.
    requires_human: bool = True


@dataclass(frozen=True)
class ActionType:
    name: ActionName
    summary: str
    parameters: tuple[str, ...]
    preconditions: tuple[str, ...]


ACTION_TYPES: dict[ActionName, ActionType] = {
    t.name: t
    for t in (
        ActionType(
            "open_case",
            "Start reviewing a cluster. Changes nothing for any wallet.",
            ("cluster_id",),
            ("cluster_exists", "no_case_yet"),
        ),
        ActionType(
            "exclude_cluster",
            "Exclude every wallet still in the cluster from the airdrop.",
            ("cluster_id", "reason"),
            (
                "cluster_exists",
                "case_exists",
                "case_is_open",
                "reason_given",
                "enough_wallets_remain",
                "two_evidence_families",
            ),
        ),
        ActionType(
            "clear_cluster",
            "Close the case with every wallet left eligible.",
            ("cluster_id", "reason"),
            ("cluster_exists", "case_exists", "case_is_open", "reason_given"),
        ),
        ActionType(
            "remove_wallet",
            "Carve one wallet out of the cluster before deciding it.",
            ("cluster_id", "address", "reason"),
            ("cluster_exists", "case_exists", "case_is_open", "wallet_is_member", "reason_given"),
        ),
        ActionType(
            "reopen_case",
            "Undo a decision. The original stays in the log; this is another entry.",
            ("cluster_id", "reason"),
            ("cluster_exists", "case_exists", "case_is_decided", "reason_given"),
        ),
    )
}

#: Checked by `apply` only. Simulating is open to anyone; deciding is not.
APPLY_PRECONDITION = "actor_is_human"


class _Checks:
    def __init__(self, action: ActionName) -> None:
        self.declared = ACTION_TYPES[action].preconditions
        self.failures: list[Failure] = []

    def require(self, ok: bool, name: str, message: str) -> bool:
        assert name in self.declared, f"{name} is not declared for this action"
        if not ok:
            self.failures.append(Failure(precondition=name, message=message))
        return ok


# -- evidence, re-checked against what is left of the cluster --------------------------------


def evidence_now(
    desk: Desk, cluster_id: str, without: frozenset[str] = frozenset()
) -> dict[str, Any]:
    """Each signal, counted again over the wallets still in the cluster.

    The denominator stays the cluster's size when it was built. Carving a wallet
    out can therefore only lower a signal's strength, never raise it: an analyst
    cannot manufacture evidence by removing the wallets that do not fit it.
    """
    removed = desk.removed(cluster_id) | without
    signals: list[dict[str, Any]] = []
    for s in desk.store.signals_for(cluster_id):
        inside = sum(1 for a in desk.store.signal_members(s.signal_id) if a not in removed)
        strength = inside / s.cluster_wallets
        signals.append(
            {
                "signal_id": s.signal_id,
                "family": s.family,
                "inside_now": inside,
                "cluster_wallets": s.cluster_wallets,
                "strength_now": round(strength, 4),
                "fires_now": strength >= desk.store.evidence_threshold,
            }
        )
    families = sorted({s["family"] for s in signals if s["fires_now"]})
    return {"families_now": families, "signals": signals}


# -- the checks, one function per action --------------------------------------------------


def _reason_ok(checks: _Checks, reason: str | None) -> None:
    checks.require(
        reason is not None and len(reason.strip()) >= MIN_REASON_CHARS,
        "reason_given",
        f"Give a reason of at least {MIN_REASON_CHARS} characters. It is what anyone "
        "reviewing or appealing this decision will read.",
    )


def _cluster_ok(checks: _Checks, desk: Desk, req: ActionRequest) -> bool:
    """The one check every other check depends on."""
    return checks.require(
        desk.store.cluster(req.cluster_id) is not None,
        "cluster_exists",
        f"No cluster {req.cluster_id}.",
    )


def _case_ok(checks: _Checks, desk: Desk, req: ActionRequest, need: str) -> Case | None:
    """case_exists, then the status the action needs. Returns the case if there is one."""
    case = desk.case_for(req.cluster_id)
    if not checks.require(
        case is not None, "case_exists", f"No case is open on {req.cluster_id}; open one first."
    ):
        return None
    assert case is not None
    if need == "case_is_open":
        checks.require(
            case.status == "open",
            "case_is_open",
            f"{case.case_id} is {case.status}. Reopen it before changing it.",
        )
    else:
        checks.require(
            case.status in ("excluded", "cleared"),
            "case_is_decided",
            f"{case.case_id} is still open; there is no decision to undo.",
        )
    return case


# Every check runs, not just the first to fail, so a simulation reports everything
# that stands between the request and a decision at once. Only a missing cluster
# stops the rest, because nothing else can be computed without it.


def _check_open_case(desk: Desk, req: ActionRequest) -> tuple[list[Failure], dict[str, Any]]:
    checks = _Checks("open_case")
    if not _cluster_ok(checks, desk, req):
        return checks.failures, {}
    case = desk.case_for(req.cluster_id)
    if case is not None:
        checks.require(
            False,
            "no_case_yet",
            f"{case.case_id} already exists and is {case.status}. A cluster has one case; "
            "reopen it instead.",
        )
    diff = {
        "case_id": case_id_for(req.cluster_id),
        "status": {"before": case.status if case else None, "after": "open"},
        "members_now": len(desk.members_now(req.cluster_id)),
    }
    return checks.failures, diff


def _check_exclude_cluster(desk: Desk, req: ActionRequest) -> tuple[list[Failure], dict[str, Any]]:
    checks = _Checks("exclude_cluster")
    if not _cluster_ok(checks, desk, req):
        return checks.failures, {}
    case = _case_ok(checks, desk, req, "case_is_open")
    _reason_ok(checks, req.reason)
    members = desk.members_now(req.cluster_id)
    checks.require(
        len(members) >= MIN_WALLETS_TO_EXCLUDE,
        "enough_wallets_remain",
        f"Only {len(members)} wallet(s) remain after carve-outs; that is not a cluster.",
    )
    evidence = evidence_now(desk, req.cluster_id)
    families = evidence["families_now"]
    checks.require(
        len(families) >= 2,
        "two_evidence_families",
        "Excluding needs a funding signal and a behaviour signal that both still fire over "
        f"the wallets left in the cluster. Firing now: {', '.join(families) or 'none'}.",
    )
    diff = {
        "case_id": case_id_for(req.cluster_id),
        "status": {"before": case.status if case else None, "after": "excluded"},
        "wallets_excluded": len(members),
        "evidence": evidence,
    }
    return checks.failures, diff


def _check_clear_cluster(desk: Desk, req: ActionRequest) -> tuple[list[Failure], dict[str, Any]]:
    checks = _Checks("clear_cluster")
    if not _cluster_ok(checks, desk, req):
        return checks.failures, {}
    case = _case_ok(checks, desk, req, "case_is_open")
    _reason_ok(checks, req.reason)
    diff = {
        "case_id": case_id_for(req.cluster_id),
        "status": {"before": case.status if case else None, "after": "cleared"},
        "wallets_excluded": 0,
    }
    return checks.failures, diff


def _check_remove_wallet(desk: Desk, req: ActionRequest) -> tuple[list[Failure], dict[str, Any]]:
    checks = _Checks("remove_wallet")
    if not _cluster_ok(checks, desk, req):
        return checks.failures, {}
    _case_ok(checks, desk, req, "case_is_open")
    _reason_ok(checks, req.reason)
    address = (req.address or "").strip().lower()
    members = desk.members_now(req.cluster_id)
    if not checks.require(
        address in members,
        "wallet_is_member",
        f"{address or 'No address given'} is not in {req.cluster_id}"
        + (" (already carved out)." if address in desk.removed(req.cluster_id) else "."),
    ):
        return checks.failures, {}
    before = evidence_now(desk, req.cluster_id)
    after = evidence_now(desk, req.cluster_id, frozenset({address}))
    diff = {
        "case_id": case_id_for(req.cluster_id),
        "address": address,
        "members_now": {"before": len(members), "after": len(members) - 1},
        "families_now": {"before": before["families_now"], "after": after["families_now"]},
        "evidence_after": after,
    }
    return checks.failures, diff


def _check_reopen_case(desk: Desk, req: ActionRequest) -> tuple[list[Failure], dict[str, Any]]:
    checks = _Checks("reopen_case")
    if not _cluster_ok(checks, desk, req):
        return checks.failures, {}
    case = _case_ok(checks, desk, req, "case_is_decided")
    _reason_ok(checks, req.reason)
    if case is None:
        return checks.failures, {}
    restored = len(desk.members_now(req.cluster_id)) if case.status == "excluded" else 0
    diff = {
        "case_id": case.case_id,
        "status": {"before": case.status, "after": "open"},
        "wallets_restored": restored,
    }
    return checks.failures, diff


_CHECKS: dict[ActionName, Callable[[Desk, ActionRequest], tuple[list[Failure], dict[str, Any]]]] = {
    "open_case": _check_open_case,
    "exclude_cluster": _check_exclude_cluster,
    "clear_cluster": _check_clear_cluster,
    "remove_wallet": _check_remove_wallet,
    "reopen_case": _check_reopen_case,
}


# -- the two entry points ------------------------------------------------------------------


def simulate(desk: Desk, action: ActionName, req: ActionRequest) -> ActionResult:
    """What `apply` would do, without doing it. Writes nothing."""
    if action not in _CHECKS:
        raise KeyError(f"unknown action {action!r}; actions are {sorted(_CHECKS)}")
    failures, diff = _CHECKS[action](desk, req)
    return ActionResult(
        action=action, cluster_id=req.cluster_id, ok=not failures, failures=failures, diff=diff
    )


def apply(
    desk: Desk,
    action: ActionName,
    req: ActionRequest,
    actor: Actor,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> ActionResult:
    """Check again under the lock, and append a decision if everything passes."""
    with desk.log.lock:
        result = simulate(desk, action, req)
        if actor.kind != "human" or not actor.name.strip():
            result.failures.append(
                Failure(
                    precondition=APPLY_PRECONDITION,
                    message="Only a named person can apply an action. An agent can find, "
                    "traverse and simulate, and its proposals go to a person.",
                )
            )
        if result.failures:
            return result.model_copy(update={"ok": False})
        params: dict[str, Any] = {}
        if action == "remove_wallet":
            params["address"] = str(result.diff["address"])

        def make(decision_id: str) -> Decision:
            return Decision(
                decision_id=decision_id,
                at=clock(),
                action=action,
                case_id=case_id_for(req.cluster_id),
                cluster_id=req.cluster_id,
                actor=actor.name.strip(),
                actor_kind=actor.kind,
                reason=req.reason.strip() if req.reason else None,
                params=params,
                diff=result.diff,
            )

        decision = desk.log.append(make)
    return result.model_copy(update={"applied": True, "decision_id": decision.decision_id})
