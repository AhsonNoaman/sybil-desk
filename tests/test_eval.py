"""The eval on the synthetic build, where every number can be worked out by hand."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from sybildesk.eval.metrics import evaluate
from sybildesk.eval.report import render


@pytest.fixture(scope="module")
def results(built: dict[str, Path]) -> dict[str, Any]:
    return evaluate(built["desk"], built["answer_key"])


def test_universe(results: dict[str, Any]) -> None:
    # 86 wallets; 13 on the initial list and 6 on the bounty list (see synthetic.write).
    u = results["universe"]
    assert (u["wallets"], u["initial"], u["bounty"], u["listed"]) == (86, 13, 6, 19)


def test_policies_count_what_they_should(results: dict[str, Any]) -> None:
    p = results["policies"]
    # Every member of the five clusters: 12 + 10 * 4.
    assert p["shared_funder"]["all"]["wallets"] == 52
    # Both families: "both" (12) and "edge" (10). Listed: 9 of "both", 2 of "edge".
    gated = p["both_families"]["all"]
    assert (gated["clusters"], gated["wallets"], gated["listed"]) == (2, 22, 11)
    assert gated["agreement"] == pytest.approx(11 / 22)
    # The halves partition the clusters.
    for policy in p.values():
        assert policy["dev"]["wallets"] + policy["holdout"]["wallets"] == policy["all"]["wallets"]


def test_premise_puts_the_exchange_wallets_where_the_desk_cannot_see(
    results: dict[str, Any],
) -> None:
    rows = {r["funded_by"]: r for r in results["premise"]}
    # 15 synthetic exchange wallets plus the funder f1, which an exchange funded.
    assert rows["a labelled exchange"]["wallets"] == 16
    assert rows["a labelled exchange"]["listed"] == 5


def test_threshold_sweep_reproduces_the_build_at_its_own_threshold(results: dict[str, Any]) -> None:
    at_half = next(r for r in results["threshold_sweep"] if r["threshold"] == 0.5)
    assert at_half["wallets"] == results["policies"]["both_families"]["all"]["wallets"]
    # Above one half, the edge cluster (every signal at exactly 0.5) drops out.
    above = next(r for r in results["threshold_sweep"] if r["threshold"] == 0.6)
    assert above["wallets"] == 12


def test_the_report_renders_every_section(results: dict[str, Any]) -> None:
    doc = render(results)
    for heading in (
        "## 1.",
        "## 3. The policies",
        "## 6. Other thresholds",
        "## What this does not show",
    ):
        assert heading in doc
    assert "50.0%" in doc  # the gated agreement above
