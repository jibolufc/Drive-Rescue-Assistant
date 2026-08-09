from __future__ import annotations

import ctypes
import re
from pathlib import Path

from drive_rescue.core.models import DriveInfo
from drive_rescue.core.safety import looks_like_time_machine, with_guidance
from .base import inspect_path


DRIVE_REMOVABLE = 2
DRIVE_FIXED = 3
DRIVE_REMOTE = 4
DRIVE_CDROM = 5
DRIVE_RAMDISK = 6

def _windows_root(path: Path | str) -> str | None:
    match = re.match(r"^([A-Za-z]):", str(path))
    return f"{match.group(1).upper()}:\\" if match else None


def _logical_drive_roots() -> list[str]:
    """Return mounted Windows drive roots without starting a shell process."""
    try:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    except (AttributeError, OSError):
        return []
    return [
        f"{chr(ord('A') + index)}:\\"
        for index in range(26)
        if bitmask & (1 << index)
    ]


def _volume_metadata(root: str) -> tuple[str | None, str | None, int | None, int | None]:
    """Read label, filesystem, total bytes, and free bytes using Kernel32."""
    try:
        kernel32 = ctypes.windll.kernel32
        label = ctypes.create_unicode_buffer(261)
        filesystem = ctypes.create_unicode_buffer(261)
        serial_number = ctypes.c_ulong()
        maximum_component_length = ctypes.c_ulong()
        filesystem_flags = ctypes.c_ulong()
        if not kernel32.GetVolumeInformationW(
            root,
            label,
            len(label),
            ctypes.byref(serial_number),
            ctypes.byref(maximum_component_length),
            ctypes.byref(filesystem_flags),
            filesystem,
            len(filesystem),
        ):
            return None, None, None, None

        total_bytes = ctypes.c_ulonglong()
        total_free_bytes = ctypes.c_ulonglong()
        if not kernel32.GetDiskFreeSpaceExW(
            root,
            None,
            ctypes.byref(total_bytes),
            ctypes.byref(total_free_bytes),
        ):
            return label.value or None, filesystem.value or None, None, None
        return label.value or None, filesystem.value or None, total_bytes.value, total_free_bytes.value
    except (AttributeError, OSError):
        return None, None, None, None


def _drive_type(root: str) -> int:
    try:
        return int(ctypes.windll.kernel32.GetDriveTypeW(root))
    except (AttributeError, OSError):
        return 0


def filesystem_for_path(path: Path | str) -> str | None:
    """Return a Windows filesystem name without invoking PowerShell or Terminal."""
    root = _windows_root(path)
    if root is None:
        return None
    _label, filesystem, _total, _free = _volume_metadata(root)
    return filesystem


def scan_drives() -> list[DriveInfo]:
    drives: list[DriveInfo] = []
    for root in _logical_drive_roots():
        drive_type = _drive_type(root)
        if drive_type == 0:
            continue
        label, filesystem, size_bytes, free_bytes = _volume_metadata(root)
        path = Path(root)
        drives.append(with_guidance(
            DriveInfo(
                name=label or root.rstrip("\\"),
                mount_path=path,
                device_id=root.rstrip("\\"),
                filesystem=filesystem,
                size_bytes=size_bytes,
                free_bytes=free_bytes,
                is_external=drive_type in (DRIVE_REMOVABLE, DRIVE_FIXED),
                is_removable=drive_type == DRIVE_REMOVABLE,
                is_writable=None,
                is_time_machine=looks_like_time_machine(path),
            )
        ))
    return drives


def inspect_drive(target: str) -> DriveInfo:
    path = Path(target)
    if path.exists():
        return inspect_path(path)
    raise FileNotFoundError(f"Drive or mount path not found: {target}")
