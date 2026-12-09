"""The files the SQL reads, the files `make fetch` verifies, and the files the fixture writes
must be the same set. A file read but never verified would be a hole in the provenance."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from sybildesk import paths
from sybildesk.sources import COMMIT, SOURCES

READ = re.compile(r"getvariable\('raw_dir'\) \|\| '/([^']+)'")


def read_by_sql() -> list[str]:
    patterns: list[str] = []
    for sql in sorted(paths.SQL_DIR.rglob("*.sql")):
        patterns += READ.findall(sql.read_text())
    return patterns


def test_every_file_the_sql_reads_is_fetched_and_verified() -> None:
    names = {s.name for s in SOURCES}
    patterns = read_by_sql()
    assert patterns, "no raw reads found: has the SQL's path convention changed?"
    for pattern in patterns:
        assert fnmatch.filter(names, pattern), f"{pattern} is read but not in SOURCES"


def test_every_fetched_file_is_read() -> None:
    patterns = read_by_sql()
    for source in SOURCES:
        assert any(fnmatch.fnmatch(source.name, p) for p in patterns), source.name


def test_sources_are_pinned_to_one_commit_and_hashed() -> None:
    assert re.fullmatch(r"[0-9a-f]{40}", COMMIT)
    for source in SOURCES:
        assert re.fullmatch(r"[0-9a-f]{64}", source.sha256), source.name
        assert source.size > 0
        assert COMMIT in source.url


def test_the_fixture_writes_what_the_sql_reads(built: dict[str, Path]) -> None:
    written = {p.name for p in built["raw"].iterdir()}
    for pattern in read_by_sql():
        assert fnmatch.filter(written, pattern), f"the synthetic fixture has no {pattern}"


def test_the_data_doc_states_what_is_pinned() -> None:
    doc = (paths.DOCS_DIR / "data.md").read_text()
    assert COMMIT in doc
    for source in SOURCES:
        assert f"| `{source.name}` | {source.size:,} | `{source.sha256}` |" in doc, source.name
    assert f"{sum(s.size for s in SOURCES):,} bytes in all" in doc
