"""One synthetic build, shared by every test.

The real source files are 380 MB and not in the repository, so the tests run on
`sybildesk.synthetic`: the same file names, headers and defects, with wallets
arranged so each rule has a case on both sides of it. The build runs once per
session; each test gets its own empty decision log.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from sybildesk import synthetic
from sybildesk.actions.log import DecisionLog
from sybildesk.ontology.desk import Desk
from sybildesk.ontology.store import Store
from sybildesk.pipeline import build_answer_key, build_desk


def cluster_id(funder: str) -> str:
    return "cl_" + funder[2:12]


@pytest.fixture(scope="session")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    root = tmp_path_factory.mktemp("synthetic")
    raw = synthetic.write(root / "raw")
    desk_db, answer_key = root / "desk.duckdb", root / "answer_key.duckdb"
    build_desk(raw, desk_db)
    build_answer_key(raw, answer_key)
    return {"root": root, "raw": raw, "desk": desk_db, "answer_key": answer_key}


@pytest.fixture(scope="session")
def store(built: dict[str, Path]) -> Iterator[Store]:
    s = Store(built["desk"])
    yield s
    s.close()


@pytest.fixture
def log_path(tmp_path: Path) -> Path:
    return tmp_path / "decisions.jsonl"


@pytest.fixture
def desk(store: Store, log_path: Path) -> Desk:
    return Desk(store, DecisionLog(log_path))


@pytest.fixture(scope="session")
def ids() -> dict[str, str]:
    """Cluster id for each synthetic group, by name."""
    return {name: cluster_id(f) for name, f in synthetic.FUNDERS.items()}


@pytest.fixture(scope="session")
def members() -> dict[str, list[str]]:
    return {k: sorted(v) for k, v in synthetic.members().items()}
