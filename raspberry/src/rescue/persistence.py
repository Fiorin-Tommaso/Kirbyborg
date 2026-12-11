"""Atomic JSON state snapshots protected by SHA-256 checksums."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile

SCHEMA_VERSION = 1


def canonical_json(data: dict) -> bytes:
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


class Persistence:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def save(self, data: dict, name: str = "live") -> None:
        if name not in ("live", "checkpoint"):
            raise ValueError("Invalid snapshot name")
        payload = canonical_json(data)
        envelope = {"schema": SCHEMA_VERSION, "sha256": hashlib.sha256(payload).hexdigest(), "state": data}
        path = self.directory / f"{name}.json"
        descriptor, temporary = tempfile.mkstemp(prefix=f".{name}-", dir=self.directory)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(canonical_json(envelope))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
            if os.name == "posix":
                descriptor = os.open(str(self.directory), os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def load(self, name: str = "live") -> dict | None:
        if name not in ("live", "checkpoint"):
            raise ValueError("Invalid snapshot name")
        path = self.directory / f"{name}.json"
        if not path.exists():
            return None
        envelope = json.loads(path.read_text(encoding="utf-8"))
        actual_hash = hashlib.sha256(canonical_json(envelope["state"])).hexdigest()
        if envelope["schema"] != SCHEMA_VERSION or actual_hash != envelope["sha256"]:
            raise ValueError("Snapshot version or checksum invalid")
        return envelope["state"]
