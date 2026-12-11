"""Append-only JSONL event logger with optional durable fsync."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import os


class EventLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, durable: bool = False, **data) -> None:
        record = {"timestamp": datetime.now(timezone.utc).isoformat(), "event": event, **data}
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
            if durable:
                stream.flush()
                os.fsync(stream.fileno())

    def replay(self):
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    yield json.loads(line)
