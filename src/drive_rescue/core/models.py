from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class DriveInfo:
    name: str
    mount_path: Path | None
    device_id: str | None = None
    volume_uuid: str | None = None
    filesystem: str | None = None
    content_type: str | None = None
    partition_scheme: str | None = None
    size_bytes: int | None = None
    free_bytes: int | None = None
    is_external: bool | None = None
    is_removable: bool | None = None
    is_writable: bool | None = None
    is_time_machine: bool = False
    is_encrypted: bool | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)
    guidance: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ExtractionOptions:
    source: Path
    destination: Path
    dry_run: bool = False
    include_hidden: bool = True
    overwrite: bool = False
    conflict_policy: str = "skip"
    scope: str = "all"
    compress: bool = False
    selected_paths: frozenset[Path] | None = None
    progress_callback: Callable[["ExtractionProgress"], None] | None = None
    cancel_check: Callable[[], bool] | None = None
    enforce_capacity: bool = True
    verify_copies: bool = False
    resume: bool = False
    manifest_path: Path | None = None
    destination_filesystem: str | None = None


@dataclass(frozen=True)
class ExtractionProgress:
    phase: str
    current_path: Path | None
    files_completed: int
    files_total: int
    bytes_completed: int
    bytes_total: int
    current_size: int = 0
    message: str | None = None
    item_status: str | None = None


@dataclass(frozen=True)
class PreviewItem:
    path: Path
    size: int
    status: str = "new"


@dataclass
class ExtractionReport:
    source: Path
    destination: Path
    dry_run: bool
    scope: str = "all"
    compressed: bool = False
    verify_copies: bool = False
    resume: bool = False
    archive_path: Path | None = None
    manifest_path: Path | None = None
    report_path: Path | None = None
    destination_filesystem: str | None = None
    interruption_reason: str | None = None
    status: str = "running"
    files_seen: int = 0
    files_matched: int = 0
    files_filtered: int = 0
    files_copied: int = 0
    files_skipped: int = 0
    files_failed: int = 0
    files_protected: int = 0
    files_verified: int = 0
    files_verification_failed: int = 0
    files_resumed: int = 0
    files_already_recovered: int = 0
    files_existing_destination: int = 0
    files_renamed: int = 0
    files_replaced: int = 0
    bytes_planned: int = 0
    bytes_copied: int = 0
    failures: list[str] = field(default_factory=list)
    failure_details_omitted: int = 0
    protected_categories: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    sha256_by_path: dict[str, str] = field(default_factory=dict)
    diagnostic_path: Path | None = None
