.DEFAULT_GOAL := help

VENV    := .venv
PY      := $(VENV)/bin/python
PIP     := $(VENV)/bin/pip

# Pinned so that `make setup` installs from the same place on every machine, whatever pip has
# been configured to use locally.
INDEX   := https://pypi.org/simple/

# The demo builds the synthetic fixture here, beside the real data rather than over it.
DEMO    := data/demo

.PHONY: help setup check demo fetch build eval explorer serve test typecheck lint clean

help:
	@echo "setup      create $(VENV) and install from public PyPI"
	@echo "check      lint + typecheck + test, all on the synthetic fixture"
	@echo "demo       the desk on the synthetic fixture, at http://127.0.0.1:8000. No download"
	@echo "fetch      download the 13 source files (380 MB), each checked against a pinned SHA-256"
	@echo "build      data/desk.duckdb and data/answer_key.duckdb from data/raw"
	@echo "eval       measure the desk against LayerZero's lists: docs/eval.md, data/eval/results.json"
	@echo "explorer   rebuild docs/index.html, the cluster explorer, from the build and the eval"
	@echo "serve      the desk on the real build, at http://127.0.0.1:8000"
	@echo "test       pytest"
	@echo "typecheck  mypy --strict"
	@echo "lint       ruff format --check and ruff check"
	@echo "clean      remove the venv, the caches and the demo build"

setup:
	python3 -m venv $(VENV)
	$(PIP) install --quiet --index-url $(INDEX) --upgrade pip
	$(PIP) install --quiet --index-url $(INDEX) -e '.[dev]'
	@echo "ready. run 'make check'"

check: lint typecheck test

# The whole desk on made-up wallets, with a decision log of its own. Decide a few cases, then
# look at data/demo/decisions.jsonl: that file is the record.
demo:
	$(PY) -m sybildesk.synthetic $(DEMO)/raw
	$(PY) -m sybildesk.pipeline --raw $(DEMO)/raw --desk $(DEMO)/desk.duckdb \
		--answer-key $(DEMO)/answer_key.duckdb
	$(PY) scripts/serve.py --desk $(DEMO)/desk.duckdb --log $(DEMO)/decisions.jsonl

fetch:
	$(PY) scripts/fetch_data.py

build:
	$(PY) -m sybildesk.pipeline

# Writes the results file and the report from it. The README is tested against the results
# file, so a change here that moves a number fails `make check` until the README says so too.
eval:
	$(PY) scripts/run_eval.py

explorer:
	$(PY) scripts/build_explorer.py

serve:
	$(PY) scripts/serve.py

test:
	$(VENV)/bin/pytest

typecheck:
	$(VENV)/bin/mypy

lint:
	$(VENV)/bin/ruff format --check src tests scripts
	$(VENV)/bin/ruff check src tests scripts

clean:
	rm -rf $(VENV) .mypy_cache .pytest_cache .ruff_cache $(DEMO)
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
