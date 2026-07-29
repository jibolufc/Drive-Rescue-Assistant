from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class ManifestEntry:
    source_size: int
    source_mtime_ns: int
    status: str
    sha256: str | None = None
    destination_path: str | None = None


@dataclass
class RecoveryManifest:
    source_fingerprint: str
    entries: dict[str, ManifestEntry] = field(default_factory=dict)
    version: int = 1

    @classmethod
    def load(cls, path: Path, source: Path) -> "RecoveryManifest":
        fingerprint = source_fingerprint(source)
        if not path.exists():
            return cls(source_fingerprint=fingerprint)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("version") != 1 or payload.get("source_fingerprint") != fingerprint:
                return cls(source_fingerprint=fingerprint)
            entries = {
                key: ManifestEntry(**value)
                for key, value in payload.get("entries", {}).items()
                if isinstance(key, str) and isinstance(value, dict)
            }
            return cls(source_fingerprint=fingerprint, entries=entries)
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            return cls(source_fingerprint=fingerprint)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(self)
        payload["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        temporary = path.with_suffix(path.suffix + ".partial")
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temporary.replace(path)


def source_fingerprint(source: Path) -> str:
    return hashlib.sha256(str(source.resolve()).encode("utf-8")).hexdigest()


def default_manifest_path(source: Path, report_dir: Path) -> Path:
    short_id = source_fingerprint(source)[:12]
    return report_dir / f"drive-rescue-manifest-{short_id}.json"
