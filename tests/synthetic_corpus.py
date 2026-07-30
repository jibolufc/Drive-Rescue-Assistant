from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SyntheticDriveCorpus:
    source: Path
    destination: Path
    manifest_path: Path
    unreadable_relative_path: Path
    malformed_media_relative_path: Path
    conflict_relative_path: Path


def create_synthetic_drive_corpus(root: Path) -> SyntheticDriveCorpus:
    source = root / "Synthetic Source Drive"
    destination = root / "Synthetic Destination Drive"
    source.mkdir()
    destination.mkdir()

    files = {
        Path("Documents/production-notes.txt"): b"Synthetic production notes\n",
        Path("Photos/frame-001.jpg"): b"\xff\xd8\xff\xe0synthetic-jpeg\xff\xd9",
        Path("Video/scene-001.mov"): b"synthetic-movie-data",
        Path("Damaged/malformed-frame.jpg"): b"not-a-valid-jpeg-stream",
        Path("Damaged/unreadable.bin"): b"simulated-unreadable-content",
        Path("Conflicts/existing.txt"): b"source-version",
        Path(".hidden-metadata"): b"synthetic-hidden-file",
    }
    for relative_path, payload in files.items():
        target = source / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)

    conflict_relative_path = Path("Conflicts/existing.txt")
    conflict_target = destination / conflict_relative_path
    conflict_target.parent.mkdir(parents=True, exist_ok=True)
    conflict_target.write_bytes(b"destination-version")

    return SyntheticDriveCorpus(
        source=source,
        destination=destination,
        manifest_path=destination / "Drive Rescue Reports" / "synthetic-manifest.json",
        unreadable_relative_path=Path("Damaged/unreadable.bin"),
        malformed_media_relative_path=Path("Damaged/malformed-frame.jpg"),
        conflict_relative_path=conflict_relative_path,
    )
