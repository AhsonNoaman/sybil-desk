"""Serve the desk, the analyst's page and its API, on this machine only.

python scripts/serve.py          # the real build (make serve)
python scripts/serve.py --desk data/demo/desk.duckdb --log data/demo/decisions.jsonl
"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from sybildesk import paths
from sybildesk.api.app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the desk on 127.0.0.1.")
    parser.add_argument("--desk", type=Path, default=paths.DESK_DB)
    parser.add_argument("--log", type=Path, default=paths.DECISIONS_LOG)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not args.desk.exists():
        raise SystemExit(f"{args.desk} does not exist. Run `make build` first, or `make demo`.")
    print(f"desk: {args.desk}\ndecisions: {args.log}")
    app = create_app(args.desk, args.log, paths.WEB_DIR)
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
