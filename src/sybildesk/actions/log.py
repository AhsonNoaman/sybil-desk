"""The decision log: the only thing on the desk that writes.

One JSON object per line, appended, never edited and never deleted. Undoing a
decision is another decision (`reopen_case`), so the history of every wallet stays
readable after the fact: who excluded it, when, on what evidence, and whether that
was later reversed.

One desk process owns a log file. Appends are serialised by a lock, and each line
is flushed to disk before the decision is reported as applied.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from pathlib import Path

from sybildesk.ontology.objects import Decision


class DecisionLog:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._decisions: list[Decision] = []
        if path.exists():
            for number, line in enumerate(path.read_text().splitlines(), start=1):
                if line.strip():
                    try:
                        self._decisions.append(Decision.model_validate_json(line))
                    except ValueError as e:
                        raise ValueError(f"{path}:{number} is not a valid decision: {e}") from e

    @property
    def lock(self) -> threading.Lock:
        """Held by `apply` across check-then-append, so two people cannot both
        pass a precondition that only one of them should."""
        return self._lock

    def __len__(self) -> int:
        return len(self._decisions)

    def read(self) -> list[Decision]:
        return list(self._decisions)

    def get(self, decision_id: str) -> Decision | None:
        return next((d for d in self._decisions if d.decision_id == decision_id), None)

    def next_id(self) -> str:
        return f"d{len(self._decisions) + 1:05d}"

    def append(self, make: Callable[[str], Decision]) -> Decision:
        """Append the decision `make` builds for the next id. Caller holds `lock`."""
        decision = make(self.next_id())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(decision.model_dump(mode="json"), sort_keys=True)
        with self.path.open("a") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._decisions.append(decision)
        return decision
