"""
Incident event log.

A tiny JSON-file-backed store, deliberately simple for an MVP. It serves
two purposes:

1. Replay protection — the runner refuses to execute a plan whose
   incident_id has already been recorded as applied.
2. Postmortem input — the postmortem generator reads the full record back.

[VERIFY CLANKER CAPABILITY]: if Clanker Cloud provides its own audit/event
log for agent actions, that could replace or supplement this local store.
Not confirmed, so not depended upon.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field


@dataclass
class IncidentRecord:
    incident_id: str
    evidence: dict
    diagnosis: dict
    plan: dict
    approval: dict | None = None
    run_result: dict | None = None
    verification: dict | None = None
    timeline: list[dict] = field(default_factory=list)

    def mark(self, event: str) -> None:
        self.timeline.append({"event": event, "at": time.time()})

    def to_dict(self) -> dict:
        return asdict(self)


class EventStore:
    """File-backed store: one JSON file per incident, under state_dir/."""

    def __init__(self, state_dir: str):
        self.state_dir = state_dir
        os.makedirs(self.state_dir, exist_ok=True)

    def _path(self, incident_id: str) -> str:
        return os.path.join(self.state_dir, f"{incident_id}.json")

    def save(self, record: IncidentRecord) -> None:
        with open(self._path(record.incident_id), "w", encoding="utf-8") as fh:
            json.dump(record.to_dict(), fh, indent=2, default=str)

    def load(self, incident_id: str) -> IncidentRecord | None:
        path = self._path(incident_id)
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return IncidentRecord(**data)

    def is_already_applied(self, incident_id: str) -> bool:
        """Replay protection check: has this incident_id already been executed?"""
        record = self.load(incident_id)
        if record is None:
            return False
        return bool(record.run_result and record.run_result.get("status") == "applied")
