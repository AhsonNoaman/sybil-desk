"""Where everything lives.

Defaults assume an editable install from a clone (`make setup`). Every function
that touches a file takes its path as an argument, so tests build into a
temporary directory and never touch these.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "sql"
WEB_DIR = ROOT / "web"
DOCS_DIR = ROOT / "docs"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
EVAL_DIR = DATA_DIR / "eval"

# Three stores, kept apart on purpose:
DESK_DB = DATA_DIR / "desk.duckdb"  # built from the raw files; read-only once built
DECISIONS_LOG = DATA_DIR / "decisions.jsonl"  # the decision log; the only thing that writes
ANSWER_KEY_DB = DATA_DIR / "answer_key.duckdb"  # LayerZero's lists; only the eval opens it
