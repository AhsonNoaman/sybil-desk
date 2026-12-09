"""Fetch the source files into data/raw, from the pinned commit, and check every hash.

A file already present with the right hash is left alone, so this is safe to
re-run. A file with the wrong hash is refused and deleted, never built from.
About 380 MB in all.

    python scripts/fetch_data.py
"""

from __future__ import annotations

import argparse
import hashlib
import urllib.request
from pathlib import Path

from sybildesk import paths
from sybildesk.sources import COMMIT, REPOSITORY, SOURCES, Source


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(source: Source, raw_dir: Path) -> str:
    target = raw_dir / source.name
    if target.exists() and target.stat().st_size == source.size and sha256(target) == source.sha256:
        return "present"
    partial = target.with_name(target.name + ".part")
    with urllib.request.urlopen(source.url, timeout=120) as response, partial.open("wb") as out:
        while block := response.read(1 << 20):
            out.write(block)
    got = sha256(partial)
    if got != source.sha256:
        partial.unlink()
        raise SystemExit(
            f"{source.name}: expected sha256 {source.sha256}, got {got}. "
            "Refusing to use it; nothing was built."
        )
    partial.replace(target)
    return "fetched"


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch and verify the source files.")
    parser.add_argument("--raw", type=Path, default=paths.RAW_DIR)
    args = parser.parse_args()
    args.raw.mkdir(parents=True, exist_ok=True)
    print(f"{REPOSITORY} at {COMMIT[:12]}")
    for source in SOURCES:
        print(f"  {fetch(source, args.raw):8} {source.name}", flush=True)
    print(f"all {len(SOURCES)} files verified in {args.raw}")


if __name__ == "__main__":
    main()
