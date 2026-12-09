"""Run the eval: compare what the desk would flag with LayerZero's published lists.

Writes data/eval/results.json and docs/eval.md. Needs both databases, so run
`make build` first.

    python scripts/run_eval.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

from sybildesk import paths
from sybildesk.eval.metrics import evaluate
from sybildesk.eval.report import render, write_results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the eval against LayerZero's lists.")
    parser.add_argument("--desk", type=Path, default=paths.DESK_DB)
    parser.add_argument("--answer-key", type=Path, default=paths.ANSWER_KEY_DB)
    parser.add_argument("--results", type=Path, default=paths.EVAL_DIR / "results.json")
    parser.add_argument("--doc", type=Path, default=paths.DOCS_DIR / "eval.md")
    args = parser.parse_args()

    results = evaluate(args.desk, args.answer_key)
    write_results(results, args.results)
    args.doc.write_text(render(results))
    gated = results["policies"]["both_families"]["all"]
    print(
        f"wrote {args.results} and {args.doc}: {gated['clusters']} clusters, "
        f"{gated['wallets']:,} wallets flagged, {gated['agreement']:.1%} on LayerZero's lists"
    )


if __name__ == "__main__":
    main()
