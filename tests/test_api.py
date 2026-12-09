"""The HTTP API: the same rules as the desk, and the export an operator would hand over."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sybildesk import paths
from sybildesk.api.app import create_app

REASON = "Funded in one hour and active within one day."


@pytest.fixture
def client(built: dict[str, Path], log_path: Path) -> TestClient:
    return TestClient(create_app(built["desk"], log_path, paths.WEB_DIR))


def test_health_and_ontology(client: TestClient) -> None:
    assert client.get("/api/health").json()["counts"]["cluster"] == 5
    onto = client.get("/api/ontology").json()
    assert {t["name"] for t in onto["object_types"]} == {
        "wallet",
        "funder",
        "cluster",
        "signal",
        "case",
        "decision",
    }
    assert onto["agent_tools"] == ["find_objects", "traverse_links", "simulate_action"]


def test_queue_and_objects(client: TestClient, ids: dict[str, str]) -> None:
    queue = client.get("/api/queue").json()
    assert queue["total"] == 5 and queue["clusters"][0]["id"] == ids["both"]
    assert client.get(f"/api/objects/cluster/{ids['both']}").json()["wallets"] == 12
    assert client.get("/api/objects/cluster/cl_nope").status_code == 404
    assert client.get("/api/objects/planet/x").status_code == 422


def test_links_over_http(client: TestClient, ids: dict[str, str]) -> None:
    members = client.get(f"/api/objects/cluster/{ids['both']}/links/members?limit=5").json()
    assert len(members["objects"]) == 5
    assert client.get(f"/api/objects/cluster/{ids['both']}/links/bogus").status_code == 400


def test_apply_returns_409_with_the_failed_preconditions(
    client: TestClient, ids: dict[str, str]
) -> None:
    r = client.post(
        "/api/actions/exclude_cluster/apply",
        json={"cluster_id": ids["both"], "reason": "x", "actor": "analyst"},
    )
    assert r.status_code == 409
    assert {f["precondition"] for f in r.json()["failures"]} == {"case_exists", "reason_given"}


def test_the_whole_flow_and_the_export(client: TestClient, ids: dict[str, str]) -> None:
    body = {"cluster_id": ids["both"], "actor": "analyst"}
    assert client.post("/api/actions/open_case/apply", json=body).status_code == 200
    sim = client.post("/api/actions/exclude_cluster/simulate", json={**body, "reason": REASON})
    assert sim.json()["ok"] and sim.json()["diff"]["wallets_excluded"] == 12
    assert (
        client.post(
            "/api/actions/exclude_cluster/apply", json={**body, "reason": REASON}
        ).status_code
        == 200
    )

    rows = list(csv.DictReader(io.StringIO(client.get("/api/export/excluded.csv").text)))
    assert len(rows) == 12
    assert {r["decided_by"] for r in rows} == {"analyst"}
    assert {r["decision_id"] for r in rows} == {"d00002"}
    assert client.get("/api/decisions").json()["total"] == 2


def test_brief_and_timeline(client: TestClient, ids: dict[str, str]) -> None:
    brief = client.get(f"/api/clusters/{ids['both']}/brief").json()
    assert brief["proposal"] == "exclude_cluster"
    timeline = client.get(f"/api/clusters/{ids['both']}/timeline").json()
    assert len(timeline["points"]) == 12
    assert all("funding_burst" in p["signals"] for p in timeline["points"])


def test_the_page_is_served(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200 and "sybil-desk" in r.text
