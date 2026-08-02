from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .models import DriveInfo


TIME_MACHINE_MARKERS = (
    "Backups.backupdb",
    ".backupbundle",
    "com.apple.TimeMachine.localsnapshots",
)


def looks_like_time_machine(path: Path | None) -> bool:
    if path is None:
        return False
    try:
        if (path / "Backups.backupdb").exists():
            return True
        if any(child.name.endswith(".backupbundle") for child in path.iterdir()):
            return True
    except OSError:
        return False
    return False


def diagnose_drive(drive: DriveInfo) -> list[str]:
    messages: list[str] = []
    filesystem = (drive.filesystem or "").lower()
    content_type = (drive.content_type or "").lower()
    partition_scheme = (drive.partition_scheme or "").lower()

    if drive.mount_path is None:
        messages.append("Drive is visible but not mounted; extraction is unavailable until it is mounted.")
        if not filesystem:
            messages.append(
                "The filesystem could not be confirmed while this partition is unmounted. "
                "Do not repair, erase, or format it before preserving any readable data."
            )
        if "linux" in content_type or "raid" in content_type:
            messages.append(
                "This looks like a Linux or NAS data partition. macOS may not be able to mount it; "
                "use a compatible read-only environment or a future disk-image workflow instead."
            )
    if drive.is_writable is False:
        messages.append("Drive appears read-only; extraction may work, but deletion or modification should be avoided.")
    if filesystem == "ntfs":
        messages.append("NTFS is commonly read-only on macOS without extra drivers.")
    if filesystem in {"hfs", "hfs+", "hfsplus"}:
        if drive.mount_path is None:
            messages.append(
                "This legacy HFS+ volume is not mounted. If First Aid reports invalid extent "
                "entries, recover readable data before attempting repair or erase."
            )
        else:
            messages.append(
                "HFS+ is an older Mac format and can still be readable. Preview and copy needed "
                "files before using repair tools."
            )
    if "apple_partition" in partition_scheme or partition_scheme in {"apm", "apple partition map"}:
        messages.append(
            "Apple Partition Map is a legacy Mac layout. Small Apple driver partitions can be "
            "normal on older drives and do not by themselves prove corruption."
        )
    if drive.is_time_machine:
        if filesystem in {"hfs", "hfs+", "hfsplus"}:
            messages.append(
                "Legacy HFS+ Time Machine backup detected. Copy accessible files out without "
                "renaming, deleting, or repairing the backup structure first."
            )
        elif filesystem == "apfs":
            messages.append(
                "APFS Time Machine backup detected. macOS may protect some snapshot items; "
                "Drive Rescue copies only files the system allows it to read."
            )
        else:
            messages.append(
                "Time Machine-style backup detected. Copy readable files out instead of modifying "
                "the backup."
            )
        messages.append(
            "Drive Rescue does not rebuild Time Machine snapshots or bypass macOS permissions."
        )
    if drive.is_encrypted:
        messages.append("Drive appears encrypted; locked content may need to be unlocked outside this tool.")
    messages.extend(drive.warnings)

    if not messages:
        messages.append("No obvious safety warnings detected.")

    return list(dict.fromkeys(messages))


def with_guidance(drive: DriveInfo) -> DriveInfo:
    return replace(drive, guidance=tuple(diagnose_drive(drive)))
