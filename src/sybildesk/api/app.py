"""The HTTP API, and the analyst's page.

Everything here is a thin translation from HTTP to the desk: objects and links
come from `Desk`, decisions go through `simulate` and `apply`. The API adds no
rules of its own, so the page, the tests and an agent's tools all hit the same
preconditions.

There is no login. The person applying an action types their name, and that name
is what the decision log records. That is enough for a desk one team runs on one
machine, and it is the first thing a real deployment would replace.

    uvicorn sybildesk.api.app:app        # or: make serve
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from sybildesk import paths
from sybildesk.actions.actions import ACTION_TYPES, ActionRequest, Actor, apply, simulate
from sybildesk.actions.log import DecisionLog
from sybildesk.agent.brief import draft_brief
from sybildesk.agent.tools import TOOLS, serialise
from sybildesk.ontology.desk import MAX_PAGE, Desk
from sybildesk.ontology.links import LINKS
from sybildesk.ontology.objects import (
    ActionName,
    Case,
    Cluster,
    Decision,
    Funder,
    ObjectType,
    Signal,
    Wallet,
)

#: The timeline draws every wallet up to this many, then an even sample.
TIMELINE_MAX_POINTS = 3000

MODELS: dict[ObjectType, type[BaseModel]] = {
    ObjectType.WALLET: Wallet,
    ObjectType.FUNDER: Funder,
    ObjectType.CLUSTER: Cluster,
    ObjectType.SIGNAL: Signal,
    ObjectType.CASE: Case,
    ObjectType.DECISION: Decision,
}


class ApplyRequest(ActionRequest):
    actor: str = Field(description="The name of the person applying the action.")


def ontology() -> dict[str, Any]:
    """The schema of the desk, served so the page and any client can read it."""
    return {
        "object_types": [
            {
                "name": t.value,
                "summary": (MODELS[t].__doc__ or "").strip().splitlines()[0],
                "properties": list(MODELS[t].model_fields),
                "links": [lt.name for lt in LINKS if lt.source == t],
            }
            for t in ObjectType
        ],
        "links": [
            {
                "name": lt.name,
                "source": lt.source.value,
                "target": lt.target.value,
                "many": lt.many,
                "inverse": lt.inverse,
                "meaning": lt.meaning,
            }
            for lt in LINKS
        ],
        "action_types": [
            {
                "name": a.name,
                "summary": a.summary,
                "parameters": list(a.parameters),
                "preconditions": list(a.preconditions),
            }
            for a in ACTION_TYPES.values()
        ],
        "agent_tools": [t["name"] for t in TOOLS],
    }


def create_app(
    desk_db: Path = paths.DESK_DB,
    log_path: Path = paths.DECISIONS_LOG,
    web_dir: Path = paths.WEB_DIR,
) -> FastAPI:
    app = FastAPI(title="sybil-desk", version="0.1.0")
    state: dict[str, Desk] = {}

    def desk() -> Desk:
        # Opened on first use rather than at import, so importing the app (as the
        # tests and `uvicorn --reload` do) never needs a built database.
        if "desk" not in state:
            from sybildesk.ontology.store import Store

            state["desk"] = Desk(Store(desk_db), DecisionLog(log_path))
        return state["desk"]

    def cluster_or_404(cluster_id: str) -> Cluster:
        cluster = desk().get(ObjectType.CLUSTER, cluster_id)
        if not isinstance(cluster, Cluster):
            raise HTTPException(404, f"no cluster {cluster_id}")
        return cluster

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        d = desk()
        return {"ok": True, "counts": d.store.counts(), "decisions": len(d.log)}

    @app.get("/api/ontology")
    def get_ontology() -> dict[str, Any]:
        return ontology()

    @app.get("/api/parameters")
    def parameters() -> dict[str, str]:
        return desk().store.parameters

    @app.get("/api/queue")
    def queue(
        limit: int = Query(50, ge=1, le=MAX_PAGE), offset: int = Query(0, ge=0)
    ) -> dict[str, Any]:
        d = desk()
        return {
            "total": d.store.counts()["cluster"],
            "clusters": [serialise(c) for c in d.queue(limit, offset)],
        }

    @app.get("/api/objects/{object_type}/{object_id}")
    def get_object(object_type: ObjectType, object_id: str) -> dict[str, Any]:
        obj = desk().get(object_type, object_id)
        if obj is None:
            raise HTTPException(404, f"no {object_type.value} {object_id}")
        return serialise(obj)

    @app.get("/api/objects/{object_type}/{object_id}/links/{link}")
    def traverse(
        object_type: ObjectType,
        object_id: str,
        link: str,
        limit: int = Query(50, ge=1, le=MAX_PAGE),
        offset: int = Query(0, ge=0),
    ) -> dict[str, Any]:
        try:
            out = desk().traverse(object_type, object_id, link, limit, offset)
        except KeyError as e:
            raise HTTPException(400, str(e.args[0])) from None
        except LookupError as e:
            raise HTTPException(404, str(e.args[0])) from None
        return {"objects": [serialise(o) for o in out]}

    @app.get("/api/clusters/{cluster_id}/brief")
    def brief(cluster_id: str) -> dict[str, Any]:
        cluster_or_404(cluster_id)
        return draft_brief(desk(), cluster_id).model_dump(mode="json")

    @app.get("/api/clusters/{cluster_id}/timeline")
    def timeline(cluster_id: str) -> dict[str, Any]:
        """Each wallet's first funding and first LayerZero message, and which signals it is in."""
        cluster_or_404(cluster_id)
        d = desk()
        members = d.store.members(cluster_id)
        sampled = len(members) > TIMELINE_MAX_POINTS
        if sampled:
            step = len(members) / TIMELINE_MAX_POINTS
            members = [members[int(i * step)] for i in range(TIMELINE_MAX_POINTS)]
        inside = {
            s.kind: set(d.store.signal_members(s.signal_id))
            for s in d.store.signals_for(cluster_id)
        }
        removed = d.removed(cluster_id)
        points = [
            {
                "address": w.address,
                "funded_at": w.funded_at.isoformat() if w.funded_at else None,
                "first_layerzero_at": (
                    w.first_layerzero_at.isoformat() if w.first_layerzero_at else None
                ),
                "amount_eth": w.amount_eth,
                "signals": sorted(k for k, s in inside.items() if w.address in s),
                "removed": w.address in removed,
            }
            for w in d.store.wallets(members)
        ]
        return {"cluster_id": cluster_id, "sampled": sampled, "points": points}

    @app.get("/api/actions")
    def action_types() -> list[dict[str, Any]]:
        return ontology()["action_types"]  # type: ignore[no-any-return]

    @app.post("/api/actions/{action}/simulate")
    def simulate_action(action: ActionName, req: ActionRequest) -> dict[str, Any]:
        return simulate(desk(), action, req).model_dump(mode="json")

    @app.post("/api/actions/{action}/apply")
    def apply_action(action: ActionName, req: ApplyRequest) -> JSONResponse:
        actor = Actor(name=req.actor, kind="human")
        body = ActionRequest(cluster_id=req.cluster_id, reason=req.reason, address=req.address)
        result = apply(desk(), action, body, actor)
        return JSONResponse(result.model_dump(mode="json"), status_code=200 if result.ok else 409)

    @app.get("/api/decisions")
    def decisions(
        limit: int = Query(100, ge=1, le=MAX_PAGE), offset: int = Query(0, ge=0)
    ) -> dict[str, Any]:
        log = desk().log.read()
        newest_first = list(reversed(log))[offset : offset + limit]
        return {"total": len(log), "decisions": [serialise(x) for x in newest_first]}

    @app.get("/api/export/excluded.csv")
    def export_excluded() -> Response:
        """The deliverable: every excluded wallet, with the decision behind it."""
        d = desk()
        excluded_by = {
            x.case_id: x.decision_id
            for x in d.log.read()
            if x.action == "exclude_cluster"  # the latest one wins, which is the live one
        }
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "address",
                "cluster_id",
                "case_id",
                "decision_id",
                "decided_by",
                "decided_at",
                "reason",
            ]
        )
        for address, case in d.excluded_wallets():
            writer.writerow(
                [
                    address,
                    case.cluster_id,
                    case.case_id,
                    excluded_by.get(case.case_id, ""),
                    case.decided_by,
                    case.decided_at.isoformat() if case.decided_at else "",
                    case.reason,
                ]
            )
        return Response(
            buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=excluded.csv"},
        )

    @app.get("/", include_in_schema=False)
    def page() -> FileResponse:
        return FileResponse(web_dir / "index.html")

    return app


app = create_app()
