"""The three tools an agent gets, and nothing else.

`find_objects`, `traverse_links` and `simulate_action`. With these an agent can
read everything an analyst reads and test any action against its preconditions.
It cannot change anything: there is no apply tool, and `apply` refuses an actor
that is not a person even if it is reached some other way.

A tool never raises at the agent. A bad argument, an unknown link or a failed
precondition comes back as a result with `"ok": false` and a sentence saying
why, so the agent can read it and try again. Every object in a result carries
its type and id, so anything the agent says can be traced to what it read.

No model is wired in. The schemas are in the Messages API tool format so one
could be; `brief.py` drives the same three tools with a fixed procedure, which
is how the boundary is tested without a key.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from sybildesk.actions.actions import ACTION_TYPES, ActionRequest, simulate
from sybildesk.ontology.desk import LOG_FILTERABLE, Desk
from sybildesk.ontology.links import links_from
from sybildesk.ontology.objects import (
    ActionName,
    Case,
    Cluster,
    Decision,
    DeskObject,
    Funder,
    ObjectType,
    Signal,
    Wallet,
)
from sybildesk.ontology.store import FILTERABLE

#: Most rows one call returns. An agent that needs more pages through them.
AGENT_MAX_ROWS = 40

TYPE_OF: dict[type, ObjectType] = {
    Wallet: ObjectType.WALLET,
    Funder: ObjectType.FUNDER,
    Cluster: ObjectType.CLUSTER,
    Signal: ObjectType.SIGNAL,
    Case: ObjectType.CASE,
    Decision: ObjectType.DECISION,
}


def serialise(obj: DeskObject) -> dict[str, Any]:
    """An object as JSON, led by the type and id it can be cited by."""
    return {"type": TYPE_OF[type(obj)].value, "id": obj.object_id, **obj.model_dump(mode="json")}


def _ontology_text() -> str:
    lines = []
    for t in ObjectType:
        links = ", ".join(
            f"{lt.name} -> {lt.target.value}{' (many)' if lt.many else ''}" for lt in links_from(t)
        )
        lines.append(f"- {t.value}: {links}")
    return "\n".join(lines)


def filterable() -> dict[ObjectType, list[str]]:
    """Every property `find_objects` accepts, by type: the store's, then the log's."""
    out = {t: sorted(cols) for t, cols in FILTERABLE.items()}
    out |= {t: sorted(cols) for t, cols in LOG_FILTERABLE.items()}
    return out


def _filters_text() -> str:
    return "\n".join(f"- {t.value}: {', '.join(cols)}" for t, cols in filterable().items())


def _actions_text() -> str:
    return "\n".join(
        f"- {a.name}({', '.join(a.parameters)}): {a.summary} "
        f"Preconditions: {', '.join(a.preconditions)}."
        for a in ACTION_TYPES.values()
    )


_PAGING = {
    "limit": {"type": "integer", "minimum": 1, "maximum": AGENT_MAX_ROWS},
    "offset": {"type": "integer", "minimum": 0},
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "find_objects",
        "description": (
            "Find objects of one type, optionally filtered by exact property values. "
            "Use it to look one object up by id (filter on its id property) or to list "
            f"candidates. Returns at most {AGENT_MAX_ROWS} objects; page with offset.\n\n"
            f"Filterable properties by type:\n{_filters_text()}"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "object_type": {"type": "string", "enum": [t.value for t in ObjectType]},
                "filters": {
                    "type": "object",
                    "additionalProperties": {"type": ["string", "number", "boolean"]},
                },
                **_PAGING,
            },
            "required": ["object_type"],
            "additionalProperties": False,
        },
    },
    {
        "name": "traverse_links",
        "description": (
            "Follow a named link from one object to the objects it points at. "
            "Links by source type:\n"
            f"{_ontology_text()}"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "object_type": {"type": "string", "enum": [t.value for t in ObjectType]},
                "object_id": {"type": "string"},
                "link": {"type": "string"},
                **_PAGING,
            },
            "required": ["object_type", "object_id", "link"],
            "additionalProperties": False,
        },
    },
    {
        "name": "simulate_action",
        "description": (
            "Check an action against its preconditions and show what it would change. "
            "Nothing is applied. There is no tool that applies an action: a person reads "
            "your proposal and decides. Every precondition is checked, so one call shows "
            "everything standing between the request and a decision.\n\n"
            f"Actions:\n{_actions_text()}"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": list(ACTION_TYPES)},
                "cluster_id": {"type": "string"},
                "reason": {"type": "string"},
                "address": {"type": "string"},
            },
            "required": ["action", "cluster_id"],
            "additionalProperties": False,
        },
    },
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FindArgs(_Strict):
    object_type: ObjectType
    filters: dict[str, str | int | float | bool] = Field(default_factory=dict)
    limit: int = Field(default=20, ge=1, le=AGENT_MAX_ROWS)
    offset: int = Field(default=0, ge=0)


class TraverseArgs(_Strict):
    object_type: ObjectType
    object_id: str
    link: str
    limit: int = Field(default=20, ge=1, le=AGENT_MAX_ROWS)
    offset: int = Field(default=0, ge=0)


class SimulateArgs(_Strict):
    action: ActionName
    cluster_id: str
    reason: str | None = None
    address: str | None = None


class ToolBox:
    """Runs tool calls against the desk as an agent, and keeps a transcript of them."""

    def __init__(self, desk: Desk) -> None:
        self.desk = desk
        self.transcript: list[dict[str, Any]] = []

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            result = self._dispatch(name, arguments)
        except ValidationError as e:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or 'arguments'}: {err['msg']}"
                for err in e.errors()
            )
            result = {"ok": False, "error": f"bad arguments: {problems}"}
        except (KeyError, LookupError, ValueError) as e:
            result = {"ok": False, "error": str(e.args[0]) if e.args else repr(e)}
        self.transcript.append({"tool": name, "arguments": arguments, "ok": result["ok"]})
        return result

    def _dispatch(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "find_objects":
            f = FindArgs.model_validate(arguments)
            found = self.desk.find(f.object_type, dict(f.filters), f.limit, f.offset)
            return {"ok": True, "objects": [serialise(o) for o in found]}
        if name == "traverse_links":
            t = TraverseArgs.model_validate(arguments)
            out = self.desk.traverse(t.object_type, t.object_id, t.link, t.limit, t.offset)
            return {"ok": True, "objects": [serialise(o) for o in out]}
        if name == "simulate_action":
            s = SimulateArgs.model_validate(arguments)
            req = ActionRequest(cluster_id=s.cluster_id, reason=s.reason, address=s.address)
            result = simulate(self.desk, s.action, req)
            return {"ok": True, "simulation": result.model_dump(mode="json")}
        names = [t["name"] for t in TOOLS]
        return {"ok": False, "error": f"no tool {name!r}; the tools are {names}"}
