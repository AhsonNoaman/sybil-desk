"""The README's numbers against the committed results.

Every number in the README comes from `data/eval/results.json`, which `make eval` writes. A
stale percentage in a README is indistinguishable from a made-up one to anybody reading it, so
the policy table is parsed and compared row by row, and the headline figures in the prose are
checked against the same file. If the eval is re-run and the README is not updated, this fails
and names what drifted.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from sybildesk import paths
from sybildesk.eval.report import num, pct, times

README = paths.ROOT / "README.md"
RESULTS = paths.EVAL_DIR / "results.json"

ROW = re.compile(r"^\|(?P<cells>.+)\|\s*$")

POLICY_ROWS = {
    "every member of every cluster": "shared_funder",
    "a funding signal fires": "funding_fires",
    "the behaviour signal fires": "behaviour_fires",
    "exactly one family fires": "one_family_only",
    "both families fire: the rule": "both_families",
}
INTERVALS = {
    "shared_funder": "shared_funder_agreement",
    "both_families": "both_families_agreement",
}


def _cells(line: str) -> list[str]:
    match = ROW.match(line)
    assert match is not None
    return [cell.strip().strip("*") for cell in match.group("cells").split("|")]


def _rows(markdown: str) -> list[list[str]]:
    return [
        _cells(line)
        for line in markdown.splitlines()
        if ROW.match(line) and not set(line) <= set("|-: ")
    ]


@pytest.fixture(scope="module")
def results() -> dict[str, Any]:
    if not RESULTS.exists():
        pytest.skip("no committed results; run `make eval`")
    return dict(json.loads(RESULTS.read_text()))


@pytest.fixture(scope="module")
def readme() -> str:
    return README.read_text()


@pytest.fixture(scope="module")
def prose(readme: str) -> str:
    """The README with line wrapping removed, so a phrase check is not a line-length check."""
    return " ".join(readme.split())


def test_the_policy_table_matches_the_results(readme: str, results: dict[str, Any]) -> None:
    rows = {cells[0]: cells for cells in _rows(readme) if cells[0] in POLICY_ROWS}
    assert set(rows) == set(POLICY_ROWS), "the README policy table has drifted from the eval"
    for label, cells in rows.items():
        key = POLICY_ROWS[label]
        measured = results["policies"][key]["all"]
        assert cells[1] == num(measured["clusters"]), f"{label}: clusters"
        assert cells[2] == num(measured["wallets"]), f"{label}: wallets"
        assert cells[3] == pct(measured["agreement"]), f"{label}: agreement"
        if key in INTERVALS:
            lo, hi = results["bootstrap"][INTERVALS[key]]
            assert cells[4] == f"{pct(lo)} to {pct(hi)}", f"{label}: interval"
        else:
            assert cells[4] == ""


def test_the_headline_figures_match_the_results(prose: str, results: dict[str, Any]) -> None:
    u, p = results["universe"], results["policies"]
    gated, naive = p["both_families"], p["shared_funder"]
    premise = {row["funded_by"]: row for row in results["premise"]}
    group = results["operator_groups"][0]
    fanout = {row["band"]: row for row in results["fanout"]}
    sweep = {row["threshold"]: row for row in results["threshold_sweep"]}
    expected = [
        f"{num(u['wallets'])} Ethereum addresses",
        f"The base rate across all {num(u['wallets'])} wallets is {pct(u['base_rate'])}",
        f"flags {num(gated['all']['clusters'])} clusters holding {num(gated['all']['wallets'])}",
        f"{pct(gated['all']['agreement'])} of those wallets are on LayerZero's lists",
        f"listed only {pct(group['agreement'])} of their wallets",
        f"{pct(naive['all']['share_of_listed'])} of what LayerZero listed",
        f"the rule's flags hold {pct(gated['all']['share_of_listed'])} of it",
        f"{pct(premise['a labelled exchange']['share_of_listed'])} of LayerZero's listed wallets",
        f"removes {pct(results['gate_effect']['unlisted_flags_removed'], 0)} of the flags",
        f"keeps {pct(results['gate_effect']['listed_flags_kept'], 0)} of those it did",
        f"agrees {pct(gated['dev']['agreement'])} on one half "
        f"and {pct(gated['holdout']['agreement'])} on the other",
        f"({pct(naive['dev']['agreement'])} against {pct(naive['holdout']['agreement'])})",
        f"from {pct(fanout['1']['rate'])} where it funded one "
        f"to {pct(fanout['20-49']['rate'])} where it funded 20 to 49",
        f"At a threshold of 0.3 the rule agrees {pct(sweep[0.3]['agreement'])}",
        f"at 0.8, {pct(sweep[0.8]['agreement'])}",
        f"{num(group['wallets'])} wallets, all first funded",
        f"{num(group['in_first_use'])} of them sent their first LayerZero message",
        f"exactly one family fires sit at {pct(p['one_family_only']['all']['agreement'])}",
    ]
    for phrase in expected:
        assert phrase in prose, phrase


def test_the_lift_is_the_same_on_both_halves(prose: str, results: dict[str, Any]) -> None:
    p = results["policies"]
    dev = p["both_families"]["dev"]["agreement"] / p["shared_funder"]["dev"]["agreement"]
    holdout = (
        p["both_families"]["holdout"]["agreement"] / p["shared_funder"]["holdout"]["agreement"]
    )
    assert times(dev) == times(holdout)
    assert f"multiple over shared-funder membership is {times(dev)} on both" in prose


def test_the_counts_the_readme_states(prose: str) -> None:
    tests = sum(
        len(re.findall(r"^def test_", path.read_text(), re.M))
        for path in (paths.ROOT / "tests").glob("test_*.py")
    )
    assert prose.count(f"{tests} tests") == 2, f"the README should say {tests} tests, twice"
    decisions = len(re.findall(r"^### D\d+\.", (paths.ROOT / "DECISIONS.md").read_text(), re.M))
    assert f"{decisions} decisions" in prose
