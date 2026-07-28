"""Persistent, structured diagnostics for PDF ingestion."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DATA_DIR

LOG_FILE = Path(DATA_DIR) / "logs" / "ingestion.jsonl"


def record(source: str, event: str, **details: Any) -> None:
    """Append a bounded-size, machine-readable ingestion event."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "event": event,
        **details,
    }
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")


def recent(limit: int = 100) -> list[dict[str, Any]]:
    if not LOG_FILE.exists():
        return []
    lines = LOG_FILE.read_text(encoding="utf-8").splitlines()[-max(1, min(limit, 500)):]
    events: list[dict[str, Any]] = []
    for line in reversed(lines):
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events
