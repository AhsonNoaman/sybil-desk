"""The explorer page, built from the synthetic fixture.

Three things could go wrong without a glance at the page revealing them: the seeds could
disagree with the desk (a dandelion drawn intact when its signal did not fire), the page could
leak the addresses it is meant to leave out, and a string in the data could break out of the
inlined JSON and take the page with it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.build_explorer import (
    BASE36,
    DISTANCE_STEPS,
    FAR_HOURS,
    FLAG_BOUNTY,
    FLAG_BURST,
    FLAG_INITIAL,
    TEMPLATE,
    build,
    distance_step,
    render,
)
from sybildesk.eval.metrics import evaluate
from sybildesk.eval.report import write_results

ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")


@pytest.fixture(scope="module")
def page(built: dict[str, Path], tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("explorer")
    results = root / "results.json"
    write_results(evaluate(built["desk"], built["answer_key"]), results)
    out = root / "docs" / "index.html"
    build(built["desk"], built["answer_key"], results, out)
    return out


def payload(page: Path) -> dict[str, Any]:
    text = page.read_text()
    match = re.search(r'<script id="data" type="application/json">(.*?)</script>', text, re.S)
    assert match, "the data block is missing"
    data: dict[str, Any] = json.loads(match.group(1))
    return data


def seeds(cluster: dict[str, Any]) -> list[tuple[int, int]]:
    s = cluster["s"]
    return [(BASE36.index(s[i]), int(s[i + 1], 16)) for i in range(0, len(s), 2)]


def test_one_dandelion_per_cluster_and_one_seed_per_wallet(page: Path, ids: dict[str, str]) -> None:
    clusters = {c["id"]: c for c in payload(page)["clusters"]}
    assert set(clusters) == {ids[k] for k in ("both", "funding", "behaviour", "edge", "quiet")}
    for c in clusters.values():
        assert len(seeds(c)) == c["n"]
    assert [c["r"] for c in payload(page)["clusters"]] == [1, 2, 3, 4, 5]


def test_seeds_agree_with_the_signals(page: Path, ids: dict[str, str]) -> None:
    clusters = {c["id"]: c for c in payload(page)["clusters"]}
    for c in clusters.values():
        burst, _, sync = c["sig"]
        on_ring = sum(1 for step, _ in seeds(c) if step == 0)
        stalks = sum(1 for _, flags in seeds(c) if flags & FLAG_BURST)
        assert (on_ring, stalks) == (sync[0], burst[0]), c["id"]
    # Every edge signal is at exactly half: five seeds on the ring, five with stalks.
    edge = clusters[ids["edge"]]
    assert sum(1 for step, _ in seeds(edge) if step == 0) == 5


def test_colours_are_the_answer_key(page: Path, ids: dict[str, str]) -> None:
    clusters = {c["id"]: c for c in payload(page)["clusters"]}
    # synthetic.write lists both[:6] and funding[:2] on the initial list, and
    # both[6:9], behaviour[:1] and edge[:2] on the bounty list.
    expected = {
        "both": (6, 3),
        "funding": (2, 0),
        "behaviour": (0, 1),
        "edge": (0, 2),
        "quiet": (0, 0),
    }
    for name, (initial, bounty) in expected.items():
        c = clusters[ids[name]]
        flags = [f for _, f in seeds(c)]
        assert (c["li"], c["lb"]) == (initial, bounty), name
        assert sum(1 for f in flags if f & FLAG_INITIAL) == initial
        assert sum(1 for f in flags if f & FLAG_BOUNTY) == bounty


def test_the_page_embeds_no_address(page: Path) -> None:
    assert not ADDRESS.search(page.read_text())


def test_nothing_in_the_data_can_close_the_script(tmp_path: Path) -> None:
    hostile = {"clusters": [{"id": "</script><script>alert(1)</script>"}]}
    html = render(hostile, TEMPLATE.read_text())
    assert html.count("</script>") == TEMPLATE.read_text().count("</script>")
    block = re.search(r'type="application/json">(.*?)</script>', html, re.S)
    assert block and json.loads(block.group(1)) == hostile


def test_github_pages_serves_the_folder_as_is(page: Path) -> None:
    assert (page.parent / ".nojekyll").exists()


def test_distance_steps_are_monotone_and_bounded() -> None:
    assert distance_step(0) == 0
    assert distance_step(1 / 60) == 1  # a minute outside still leaves the ring
    assert distance_step(FAR_HOURS) == DISTANCE_STEPS
    assert distance_step(FAR_HOURS * 10) == DISTANCE_STEPS
    dense = [distance_step(h / 4) for h in range(0, 4 * 24 * 800)]
    assert dense == sorted(dense)
    # A day, a week, a month and a year land on visibly different rings.
    steps = [distance_step(h) for h in (24, 24 * 7, 24 * 30, 24 * 365)]
    assert steps == sorted(set(steps))
