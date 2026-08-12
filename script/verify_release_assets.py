#!/usr/bin/env python3
"""Validate the public release bundle before GitHub publication."""

from __future__ import annotations

import argparse
import hashlib
import tarfile
import zipfile
from pathlib import Path, PurePosixPath


EXPECTED_ASSETS = (
    "DriveRescueAssistant-linux-x64.tar.gz",
    "DriveRescueAssistant-macOS.zip",
    "DriveRescueAssistant-windows-x64.zip",
)


class ReleaseValidationError(RuntimeError):
    """Raised when an asset is unsafe, missing, or structurally invalid."""


def _safe_member(name: str) -> PurePosixPath:
    normalized = name.replace("\\", "/")
    member = PurePosixPath(normalized)
    if member.is_absolute() or ".." in member.parts:
        raise ReleaseValidationError(f"Unsafe archive member: {name}")
    return member


def _validate_zip(path: Path, required_member: str) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            files = {
                str(_safe_member(item.filename)): item.file_size
                for item in archive.infolist()
                if not item.is_dir() and not item.filename.startswith("__MACOSX/")
            }
    except zipfile.BadZipFile as exc:
        raise ReleaseValidationError(f"Invalid ZIP archive: {path.name}") from exc

    if not files:
        raise ReleaseValidationError(f"ZIP archive is empty: {path.name}")
    if required_member not in files or files[required_member] <= 0:
        raise ReleaseValidationError(
            f"{path.name} is missing non-empty member {required_member}"
        )


def _validate_linux_tar(path: Path) -> None:
    try:
        with tarfile.open(path, mode="r:gz") as archive:
            members = archive.getmembers()
            for item in members:
                _safe_member(item.name)
                if item.issym() or item.islnk():
                    raise ReleaseValidationError(
                        f"Links are not allowed in {path.name}: {item.name}"
                    )
            executable = next(
                (
                    item
                    for item in members
                    if item.name == "DriveRescueAssistant" and item.isfile()
                ),
                None,
            )
    except tarfile.TarError as exc:
        raise ReleaseValidationError(f"Invalid tar archive: {path.name}") from exc

    if executable is None or executable.size <= 0:
        raise ReleaseValidationError(
            f"{path.name} is missing non-empty DriveRescueAssistant executable"
        )


def validate_release_directory(directory: Path) -> list[Path]:
    if not directory.is_dir():
        raise ReleaseValidationError(f"Release directory does not exist: {directory}")

    actual = sorted(
        path.name
        for path in directory.iterdir()
        if path.is_file() and path.name != "SHA256SUMS"
    )
    expected = sorted(EXPECTED_ASSETS)
    if actual != expected:
        missing = sorted(set(expected) - set(actual))
        unexpected = sorted(set(actual) - set(expected))
        raise ReleaseValidationError(
            f"Release asset set mismatch; missing={missing}, unexpected={unexpected}"
        )

    assets = [directory / name for name in EXPECTED_ASSETS]
    for asset in assets:
        if asset.stat().st_size <= 0:
            raise ReleaseValidationError(f"Release asset is empty: {asset.name}")

    _validate_zip(assets[2], "DriveRescueAssistant.exe")
    _validate_linux_tar(assets[0])
    _validate_zip(
        assets[1],
        "DriveRescueAssistant.app/Contents/MacOS/DriveRescueAssistant",
    )
    return assets


def write_checksums(directory: Path, assets: list[Path]) -> Path:
    manifest = directory / "SHA256SUMS"
    lines = []
    for asset in sorted(assets, key=lambda item: item.name):
        hasher = hashlib.sha256()
        with asset.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                hasher.update(chunk)
        digest = hasher.hexdigest()
        lines.append(f"{digest}  {asset.name}\n")
    manifest.write_text("".join(lines), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--write-checksums", action="store_true")
    args = parser.parse_args()

    try:
        assets = validate_release_directory(args.directory)
        manifest = (
            write_checksums(args.directory, assets)
            if args.write_checksums
            else None
        )
    except (OSError, ReleaseValidationError) as exc:
        parser.exit(1, f"release validation failed: {exc}\n")

    print("Validated release assets:")
    for asset in assets:
        print(f"- {asset.name} ({asset.stat().st_size} bytes)")
    if manifest:
        print(f"- {manifest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
