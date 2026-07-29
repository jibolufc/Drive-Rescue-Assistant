from __future__ import annotations

import json
import platform
import plistlib
import subprocess
from dataclasses import dataclass
from pathlib import Path


FAT32_FILESYSTEMS = {"fat", "fat32", "msdos", "ms-dos", "vfat"}
WINDOWS_STYLE_FILESYSTEMS = FAT32_FILESYSTEMS | {"exfat", "ntfs"}
FAT32_MAX_FILE_BYTES = (4 * 1024 * 1024 * 1024) - 1
WINDOWS_INVALID_FILENAME_CHARS = set('<>:"\\|?*')
WINDOWS_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}"
    for prefix in ("COM", "LPT")
    for number in range(1, 10)
}


@dataclass(frozen=True)
class DestinationCompatibility:
    filesystem: str | None
    warnings: tuple[str, ...] = ()
    blocking_reason: str | None = None


def inspect_destination_compatibility(
    destination: Path,
    plan: list[tuple[Path, Path, int]],
    compressed: bool,
    filesystem: str | None = None,
) -> DestinationCompatibility:
    normalized = normalize_filesystem(filesystem or detect_filesystem(destination))
    warnings: list[str] = []
    blocking_reason = None

    if normalized in FAT32_FILESYSTEMS:
        oversized = [relative for _source, relative, size in plan if size > FAT32_MAX_FILE_BYTES]
        if oversized and not compressed:
            blocking_reason = (
                f"The destination uses FAT32 and cannot store {len(oversized)} selected "
                "file(s) larger than 4 GB. Choose an exFAT, APFS, NTFS, or other suitable destination."
            )
        elif compressed and sum(size for _source, _relative, size in plan) > FAT32_MAX_FILE_BYTES:
            warnings.append(
                "The destination uses FAT32. The ZIP may exceed FAT32's 4 GB file-size limit."
            )

    if normalized in WINDOWS_STYLE_FILESYSTEMS:
        incompatible = [
            relative
            for _source, relative, _size in plan
            if any(_has_windows_incompatible_name(part) for part in relative.parts)
        ]
        if incompatible:
            warnings.append(
                f"{len(incompatible)} selected file(s) use names that may not be supported by "
                f"{display_filesystem(normalized)}."
            )

    long_components = [
        relative
        for _source, relative, _size in plan
        if any(len(part.encode("utf-8")) > 255 for part in relative.parts)
    ]
    if long_components:
        warnings.append(
            f"{len(long_components)} selected file(s) contain a name longer than 255 bytes "
            "and may not copy to this destination."
        )

    return DestinationCompatibility(
        filesystem=normalized,
        warnings=tuple(dict.fromkeys(warnings)),
        blocking_reason=blocking_reason,
    )


def normalize_filesystem(filesystem: str | None) -> str | None:
    if not filesystem:
        return None
    value = filesystem.strip().lower()
    aliases = {
        "msdos_fat_32": "fat32",
        "ms-dos (fat32)": "fat32",
        "msdos": "fat32",
        "vfat": "fat32",
        "apfs": "apfs",
        "hfs+": "hfs",
        "hfsplus": "hfs",
    }
    return aliases.get(value, value)


def display_filesystem(filesystem: str | None) -> str:
    names = {
        "fat32": "FAT32",
        "exfat": "exFAT",
        "ntfs": "NTFS",
        "apfs": "APFS",
        "hfs": "HFS+",
    }
    return names.get(filesystem or "", (filesystem or "this filesystem").upper())


def detect_filesystem(path: Path) -> str | None:
    candidate = _nearest_existing_path(path.expanduser())
    system = platform.system().lower()
    try:
        if system == "darwin":
            raw = subprocess.check_output(
                ["diskutil", "info", "-plist", str(candidate)],
                stderr=subprocess.DEVNULL,
            )
            payload = plistlib.loads(raw)
            return payload.get("FilesystemType") or payload.get("TypeBundle")
        if system == "linux":
            output = subprocess.check_output(
                ["findmnt", "-n", "-o", "FSTYPE", "--target", str(candidate)],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            return output.strip() or None
        if system == "windows":
            drive = candidate.drive.rstrip(":\\/")
            if not drive:
                return None
            command = [
                "powershell",
                "-NoProfile",
                "-Command",
                (
                    f"Get-Volume -DriveLetter '{drive}' | "
                    "Select-Object -ExpandProperty FileSystem | ConvertTo-Json"
                ),
            ]
            output = subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL)
            value = json.loads(output)
            return value if isinstance(value, str) else None
    except (OSError, subprocess.CalledProcessError, plistlib.InvalidFileException, json.JSONDecodeError):
        return None
    return None


def _nearest_existing_path(path: Path) -> Path:
    candidate = path
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    return candidate


def _has_windows_incompatible_name(name: str) -> bool:
    base_name = name.split(".", 1)[0].upper()
    return (
        any(char in WINDOWS_INVALID_FILENAME_CHARS or ord(char) < 32 for char in name)
        or name.endswith((" ", "."))
        or base_name in WINDOWS_RESERVED_NAMES
    )
