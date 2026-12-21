from __future__ import annotations

import hashlib
import os
import platform
import shutil
import time
import zipfile
from pathlib import Path

from .compatibility import inspect_destination_compatibility
from .manifest import ManifestEntry, RecoveryManifest
from .models import ExtractionOptions, ExtractionProgress, ExtractionReport, PreviewItem

SCOPE_EXTENSIONS = {
    "documents": {
        ".csv",
        ".doc",
        ".docx",
        ".key",
        ".md",
        ".numbers",
        ".odp",
        ".ods",
        ".odt",
        ".pages",
        ".pdf",
        ".ppt",
        ".pptx",
        ".rtf",
        ".txt",
        ".xls",
        ".xlsx",
    },
    "photos": {".arw", ".bmp", ".cr2", ".dng", ".gif", ".heic", ".jpeg", ".jpg", ".nef", ".png", ".raw", ".tif", ".tiff", ".webp"},
    "videos": {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg", ".webm", ".wmv"},
    "audio": {".aac", ".aiff", ".flac", ".m4a", ".mp3", ".ogg", ".wav", ".wma"},
    "archives": {".7z", ".bz2", ".dmg", ".gz", ".iso", ".rar", ".tar", ".tgz", ".xz", ".zip"},
}

FAILURE_DETAIL_LIMIT = 100


class ExtractionCancelled(Exception):
    def __init__(self, report: ExtractionReport):
        super().__init__("Extraction cancelled.")
        self.report = report


class InsufficientSpaceError(OSError):
    def __init__(self, required_bytes: int, available_bytes: int):
        self.required_bytes = required_bytes
        self.available_bytes = available_bytes
        super().__init__(
            f"The destination needs {required_bytes} bytes, but only {available_bytes} bytes are available."
        )


class SourceDisconnectedError(OSError):
    def __init__(self, report: ExtractionReport):
        self.report = report
        report.status = "source_disconnected"
        report.interruption_reason = "source_disconnected"
        super().__init__(
            "The source drive was disconnected. Reconnect the same drive, then resume "
            "the extraction; completed files are recorded in the local manifest."
        )


class DestinationDisconnectedError(OSError):
    def __init__(self, report: ExtractionReport):
        self.report = report
        report.status = "destination_disconnected"
        report.interruption_reason = "destination_disconnected"
        super().__init__(
            "The destination drive was disconnected or changed. Reconnect the same destination, "
            "then resume; completed files are recorded in the local manifest."
        )


class DestinationCompatibilityError(OSError):
    def __init__(self, report: ExtractionReport, message: str):
        self.report = report
        report.status = "destination_incompatible"
        super().__init__(message)


def extract_files(options: ExtractionOptions) -> ExtractionReport:
    source = options.source.expanduser().resolve()
    destination = options.destination.expanduser().resolve()
    report = ExtractionReport(
        source=source,
        destination=destination,
        dry_run=options.dry_run,
        scope=options.scope,
        compressed=options.compress,
        verify_copies=options.verify_copies,
        resume=options.resume,
        manifest_path=options.manifest_path,
    )

    if not source.exists():
        raise FileNotFoundError(f"Source does not exist: {source}")
    if not source.is_dir():
        raise NotADirectoryError(f"Source must be a directory: {source}")
    _preflight_source_access(source)
    if destination == source or source in destination.parents:
        raise ValueError("Destination must be outside the source folder.")

    if options.scope != "all" and options.scope not in SCOPE_EXTENSIONS:
        raise ValueError(f"Unknown extraction scope: {options.scope}")
    conflict_policy = _effective_conflict_policy(options)
    if conflict_policy not in {"skip", "rename", "replace"}:
        raise ValueError(f"Unknown conflict policy: {conflict_policy}")
    if options.resume and options.compress and options.manifest_path is None and not options.dry_run:
        raise ValueError("ZIP resume requires a recovery manifest.")

    source_device = source.stat().st_dev
    destination_device = _preflight_destination_access(destination)
    if destination_device == source_device:
        report.warnings.append(
            "Source and destination are on the same storage device. "
            "Another physical drive is safer for rescue and protects against device failure."
        )
    _emit_progress(options, report, "scanning", None, 0, 0)
    plan = _build_plan(source, options, report)
    _raise_if_drive_changed(source, source_device, report, source=True)
    recovery_manifest = (
        RecoveryManifest.load(options.manifest_path, source)
        if options.manifest_path is not None
        else None
    )
    preview_statuses = _classify_plan(plan, destination, recovery_manifest, options.compress)
    report.files_already_recovered = sum(
        status == "already_recovered" for status in preview_statuses.values()
    )
    report.files_existing_destination = sum(
        status == "destination_exists" for status in preview_statuses.values()
    )
    compatibility = inspect_destination_compatibility(
        destination,
        plan,
        options.compress,
        options.destination_filesystem,
    )
    report.destination_filesystem = compatibility.filesystem
    report.warnings.extend(compatibility.warnings)
    if compatibility.blocking_reason and not options.dry_run:
        raise DestinationCompatibilityError(report, compatibility.blocking_reason)
    _emit_progress(options, report, "planned", None, 0, 0)
    for warning in report.warnings:
        _emit_progress(options, report, "destination_warning", None, 0, 0, message=warning)

    if options.dry_run:
        bytes_previewed = 0
        for index, (_source_path, relative_path, size) in enumerate(plan, start=1):
            bytes_previewed += size
            _emit_progress(
                options,
                report,
                "preview_item",
                relative_path,
                index,
                bytes_previewed,
                current_size=size,
                item_status=preview_statuses.get(relative_path, "new"),
            )
        report.status = "preview"
        return report

    if options.enforce_capacity:
        available = available_capacity(destination)
        required = required_destination_bytes(report.bytes_planned, options.compress)
        if available is not None and required > available:
            report.status = "insufficient_space"
            raise InsufficientSpaceError(required, available)

    if _missing_external_mount_destination(destination):
        raise DestinationDisconnectedError(report)
    destination.mkdir(parents=True, exist_ok=True)
    destination_device = destination.stat().st_dev
    archive: zipfile.ZipFile | None = None
    temporary_archive: Path | None = None
    final_archive: Path | None = None
    resumed_zip_entries: set[str] = set()
    owns_temporary_archive = False
    try:
        if options.compress:
            final_archive = _archive_path(source, destination)
            if final_archive.exists():
                if conflict_policy == "skip":
                    raise FileExistsError(
                        f"Archive already exists: {final_archive}. Choose rename or replace."
                    )
                if conflict_policy == "rename":
                    final_archive = _unique_destination_path(final_archive)
                    report.files_renamed += 1
                else:
                    report.files_replaced += 1
            report.archive_path = final_archive
            temporary_archive = final_archive.with_suffix(final_archive.suffix + ".partial")
            if options.resume and temporary_archive.exists():
                resumed_zip_entries = _validate_partial_zip(temporary_archive, plan, recovery_manifest, options, report)
                mode = "a"
            else:
                if temporary_archive.exists():
                    raise FileExistsError(
                        f"A partial ZIP already exists: {temporary_archive}. "
                        "Enable resume or choose another destination."
                    )
                mode = "w"
            archive = zipfile.ZipFile(temporary_archive, mode=mode, compression=zipfile.ZIP_DEFLATED)
            owns_temporary_archive = True

        manifest = recovery_manifest
        if manifest is not None and options.manifest_path is not None:
            manifest.write(options.manifest_path)
        _copy_plan(
            plan,
            destination,
            options,
            report,
            archive,
            manifest,
            source_device,
            destination_device,
            resumed_zip_entries,
        )
        if archive is not None:
            archive.close()
            archive = None
        if temporary_archive is not None and final_archive is not None:
            temporary_archive.replace(final_archive)
        report.status = (
            "complete_with_errors"
            if report.files_failed or report.files_verification_failed
            else "complete_with_protected_items"
            if report.files_protected
            else "complete"
        )
        _emit_progress(
            options,
            report,
            "complete",
            None,
            report.files_copied + report.files_skipped + report.files_failed + report.files_protected,
            report.bytes_copied,
        )
    except ExtractionCancelled:
        report.status = "cancelled"
        raise
    except (SourceDisconnectedError, DestinationDisconnectedError):
        raise
    finally:
        if archive is not None:
            archive.close()
        if report.status not in {"complete", "complete_with_errors", "complete_with_protected_items"} and temporary_archive is not None:
            if owns_temporary_archive and not options.resume:
                temporary_archive.unlink(missing_ok=True)

    return report


def _zip_entry_digest(
    archive: zipfile.ZipFile, name: str, options: ExtractionOptions, report: ExtractionReport
) -> str:
    digest = hashlib.sha256()
    with archive.open(name) as entry:
        while True:
            _raise_if_cancelled(options, report)
            data = entry.read(1024 * 1024)
            if not data:
                break
            digest.update(data)
    return digest.hexdigest()


def _validate_partial_zip(
    path: Path,
    plan: list[tuple[Path, Path, int]],
    manifest: RecoveryManifest | None,
    options: ExtractionOptions,
    report: ExtractionReport,
) -> set[str]:
    planned = {relative.as_posix(): source for source, relative, _size in plan}
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Partial ZIP contains duplicate entries.")
            for name in names:
                entry = manifest.entries.get(name) if manifest else None
                source = planned.get(name)
                if (
                    source is None or entry is None
                    or entry.status not in {"pending", "copied", "verified"} or not entry.sha256
                ):
                    raise ValueError("Partial ZIP does not match the current recovery manifest and selection.")
                stat = source.stat()
                if stat.st_size != entry.source_size or stat.st_mtime_ns != entry.source_mtime_ns:
                    raise ValueError("A source file in the partial ZIP has changed.")
                if (
                    _zip_entry_digest(archive, name, options, report) != entry.sha256
                    or _sha256_file(source, options, report) != entry.sha256
                ):
                    raise ValueError("Partial ZIP contents do not match the source.")
                if entry.status == "pending":
                    entry.status = "verified" if options.verify_copies else "copied"
            if manifest is not None and options.manifest_path is not None:
                manifest.write(options.manifest_path)
            return set(names)
    except (OSError, zipfile.BadZipFile, EOFError) as exc:
        raise ValueError("The partial ZIP cannot be validated; it has been kept unchanged.") from exc


def _build_plan(
    source: Path,
    options: ExtractionOptions,
    report: ExtractionReport,
) -> list[tuple[Path, Path, int]]:
    plan: list[tuple[Path, Path, int]] = []
    last_progress_at = time.monotonic()
    for root, dirs, files in os_walk_safe(source, report):
        _raise_if_cancelled(options, report)
        root_path = Path(root)
        if not options.include_hidden:
            dirs[:] = [name for name in dirs if not name.startswith(".")]
            files = [name for name in files if not name.startswith(".")]

        for file_name in files:
            _raise_if_cancelled(options, report)
            src_file = root_path / file_name
            rel_path = src_file.relative_to(source)
            report.files_seen += 1
            try:
                if not _matches_scope(src_file, options.scope):
                    report.files_filtered += 1
                elif options.selected_paths is not None and rel_path not in options.selected_paths:
                    report.files_filtered += 1
                else:
                    size = src_file.stat().st_size
                    report.files_matched += 1
                    report.bytes_planned += size
                    plan.append((src_file, rel_path, size))
            except OSError as exc:
                _record_os_error(report, src_file, exc)
            now = time.monotonic()
            if report.files_seen == 1 or now - last_progress_at >= 0.5:
                _emit_progress(
                    options,
                    report,
                    "scanning",
                    rel_path,
                    report.files_seen,
                    report.bytes_planned,
                )
                last_progress_at = now
    return plan


def _copy_plan(
    plan: list[tuple[Path, Path, int]],
    destination: Path,
    options: ExtractionOptions,
    report: ExtractionReport,
    archive: zipfile.ZipFile | None,
    manifest: RecoveryManifest | None,
    source_device: int,
    destination_device: int,
    resumed_zip_entries: set[str],
) -> None:
    files_completed = 0
    for src_file, rel_path, size in plan:
        _raise_if_cancelled(options, report)
        _raise_if_drive_changed(report.source, source_device, report, source=True)
        _raise_if_drive_changed(destination, destination_device, report, source=False)
        _emit_progress(options, report, "copying", rel_path, files_completed, report.bytes_copied)
        _raise_if_cancelled(options, report)

        try:
            if not src_file.exists():
                raise OSError("The source file is no longer available.")
            if archive is not None:
                name = rel_path.as_posix()
                if name in resumed_zip_entries:
                    report.files_skipped += 1
                    report.files_resumed += 1
                    if options.verify_copies:
                        report.files_verified += 1
                        report.sha256_by_path[name] = manifest.entries[name].sha256
                    files_completed += 1
                    _emit_progress(options, report, "resumed", rel_path, files_completed, report.bytes_copied)
                    continue
                source_stat = src_file.stat()
                digest = _sha256_file(src_file, options, report) if options.verify_copies or options.resume else None
                if manifest is not None and options.manifest_path is not None and options.resume:
                    manifest.entries[name] = ManifestEntry(
                        source_stat.st_size, source_stat.st_mtime_ns, "pending", digest, name
                    )
                    manifest.write(options.manifest_path)
                archive.write(src_file, name)
                if digest is not None:
                    _emit_progress(options, report, "verifying", rel_path, files_completed, report.bytes_copied)
                    if _zip_entry_digest(archive, name, options, report) != digest:
                        raise OSError("SHA-256 verification failed for ZIP entry.")
                    if options.verify_copies:
                        report.files_verified += 1
                        report.sha256_by_path[name] = digest
                if manifest is not None and options.manifest_path is not None and options.resume:
                    manifest.entries[name] = ManifestEntry(
                        source_stat.st_size, source_stat.st_mtime_ns,
                        "verified" if options.verify_copies else "copied", digest, name,
                    )
                    manifest.write(options.manifest_path)
            else:
                dest_file = destination / rel_path
                source_stat = src_file.stat()
                resume_file = _manifest_destination(destination, rel_path, manifest)
                if (
                    options.resume
                    and manifest is not None
                    and _can_resume_file(
                        rel_path,
                        resume_file,
                        source_stat.st_size,
                        source_stat.st_mtime_ns,
                        manifest,
                        options,
                        report,
                    )
                ):
                    report.files_skipped += 1
                    report.files_resumed += 1
                    files_completed += 1
                    _emit_progress(options, report, "resumed", rel_path, files_completed, report.bytes_copied)
                    continue
                if dest_file.exists():
                    conflict_policy = _effective_conflict_policy(options)
                    if conflict_policy == "skip":
                        report.files_skipped += 1
                        files_completed += 1
                        _emit_progress(options, report, "copying", rel_path, files_completed, report.bytes_copied)
                        continue
                    if conflict_policy == "rename":
                        dest_file = _unique_destination_path(dest_file)
                        report.files_renamed += 1
                    else:
                        report.files_replaced += 1

                dest_file.parent.mkdir(parents=True, exist_ok=True)
                partial_file = dest_file.with_name(dest_file.name + ".drive-rescue-partial")
                partial_file.unlink(missing_ok=True)
                try:
                    if options.verify_copies:
                        digest = _copy_and_verify(src_file, partial_file, options, report)
                        report.files_verified += 1
                        report.sha256_by_path[rel_path.as_posix()] = digest
                    else:
                        shutil.copy2(src_file, partial_file)
                    partial_file.replace(dest_file)
                    if manifest is not None and options.manifest_path is not None:
                        manifest.entries[rel_path.as_posix()] = ManifestEntry(
                            source_size=source_stat.st_size,
                            source_mtime_ns=source_stat.st_mtime_ns,
                            status="verified" if options.verify_copies else "copied",
                            sha256=digest if options.verify_copies else None,
                            destination_path=dest_file.relative_to(destination).as_posix(),
                        )
                        manifest.write(options.manifest_path)
                finally:
                    partial_file.unlink(missing_ok=True)

            report.files_copied += 1
            report.bytes_copied += size
        except OSError as exc:
            _raise_if_drive_changed(report.source, source_device, report, source=True)
            _raise_if_drive_changed(destination, destination_device, report, source=False)
            if archive is not None:
                raise
            _record_os_error(report, src_file, exc)
        files_completed += 1
        _emit_progress(options, report, "copying", rel_path, files_completed, report.bytes_copied)


def _can_resume_file(
    relative_path: Path,
    destination: Path,
    source_size: int,
    source_mtime_ns: int,
    manifest: RecoveryManifest,
    options: ExtractionOptions,
    report: ExtractionReport,
) -> bool:
    entry = manifest.entries.get(relative_path.as_posix())
    if entry is None or entry.status not in {"copied", "verified"}:
        return False
    if entry.source_size != source_size or entry.source_mtime_ns != source_mtime_ns:
        return False
    try:
        if not destination.is_file() or destination.stat().st_size != source_size:
            return False
        if options.verify_copies:
            if entry.sha256 is None:
                return False
            digest = _sha256_file(destination, options, report)
            if digest != entry.sha256:
                report.files_verification_failed += 1
                _append_failure_detail(
                    report,
                    f"{relative_path}: existing recovered file failed SHA-256 verification."
                )
                return False
            report.files_verified += 1
            report.sha256_by_path[relative_path.as_posix()] = digest
        return True
    except OSError:
        return False


def _manifest_destination(
    destination: Path,
    relative_path: Path,
    manifest: RecoveryManifest | None,
) -> Path:
    if manifest is None:
        return destination / relative_path
    entry = manifest.entries.get(relative_path.as_posix())
    stored = Path(entry.destination_path) if entry and entry.destination_path else relative_path
    if stored.is_absolute() or ".." in stored.parts:
        return destination / relative_path
    return destination / stored


def _classify_plan(
    plan: list[tuple[Path, Path, int]],
    destination: Path,
    manifest: RecoveryManifest | None,
    compressed: bool,
) -> dict[Path, str]:
    if compressed:
        return {relative_path: "new" for _source, relative_path, _size in plan}

    statuses: dict[Path, str] = {}
    for source_file, relative_path, size in plan:
        recovered_file = _manifest_destination(destination, relative_path, manifest)
        entry = manifest.entries.get(relative_path.as_posix()) if manifest is not None else None
        try:
            source_mtime_ns = source_file.stat().st_mtime_ns
            recovered_matches = (
                entry is not None
                and entry.status in {"copied", "verified"}
                and entry.source_size == size
                and entry.source_mtime_ns == source_mtime_ns
                and recovered_file.is_file()
                and recovered_file.stat().st_size == size
            )
        except OSError:
            recovered_matches = False

        if recovered_matches:
            statuses[relative_path] = "already_recovered"
        elif (destination / relative_path).exists():
            statuses[relative_path] = "destination_exists"
        else:
            statuses[relative_path] = "new"
    return statuses


def _effective_conflict_policy(options: ExtractionOptions) -> str:
    return "replace" if options.overwrite else options.conflict_policy


def _unique_destination_path(path: Path) -> Path:
    counter = 2
    while True:
        candidate = path.with_name(f"{path.stem} (Recovered {counter}){path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def _copy_and_verify(
    source: Path,
    destination: Path,
    options: ExtractionOptions,
    report: ExtractionReport,
) -> str:
    source_digest = hashlib.sha256()
    try:
        with source.open("rb") as source_handle, destination.open("wb") as destination_handle:
            while True:
                _raise_if_cancelled(options, report)
                chunk = source_handle.read(1024 * 1024)
                if not chunk:
                    break
                destination_handle.write(chunk)
                source_digest.update(chunk)
        shutil.copystat(source, destination)

        _emit_progress(
            options,
            report,
            "verifying",
            source.relative_to(report.source),
            report.files_copied,
            report.bytes_copied,
        )
        destination_digest = _sha256_file(destination, options, report)
        expected_digest = source_digest.hexdigest()
        if destination_digest != expected_digest:
            raise OSError("SHA-256 verification failed after copying.")
        return expected_digest
    except OSError:
        report.files_verification_failed += 1
        raise


def _sha256_file(path: Path, options: ExtractionOptions, report: ExtractionReport) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            _raise_if_cancelled(options, report)
            chunk = handle.read(1024 * 1024)
            if not chunk:
                return digest.hexdigest()
            digest.update(chunk)


def _raise_if_cancelled(options: ExtractionOptions, report: ExtractionReport) -> None:
    if options.cancel_check is not None and options.cancel_check():
        report.status = "cancelled"
        raise ExtractionCancelled(report)


def _raise_if_drive_changed(
    path: Path,
    expected_device: int,
    report: ExtractionReport,
    *,
    source: bool,
) -> None:
    try:
        available = path.is_dir() and path.stat().st_dev == expected_device
    except OSError:
        available = False
    if available:
        return
    if source:
        raise SourceDisconnectedError(report)
    raise DestinationDisconnectedError(report)


def _missing_external_mount_destination(destination: Path) -> bool:
    if destination.exists():
        return False
    system = platform.system().lower()
    parts = destination.parts
    if system == "darwin" and len(parts) >= 3 and parts[:2] == ("/", "Volumes"):
        return not Path(*parts[:3]).exists()
    if system == "linux":
        prefixes = (("/", "media"), ("/", "mnt"), ("/", "run", "media"))
        for prefix in prefixes:
            if parts[: len(prefix)] == prefix and len(parts) > len(prefix):
                mount_root = Path(*parts[: len(prefix) + 1])
                return not mount_root.exists()
    if system == "windows" and destination.drive:
        return not Path(destination.anchor).exists()
    return False


def _emit_progress(
    options: ExtractionOptions,
    report: ExtractionReport,
    phase: str,
    current_path: Path | None,
    files_completed: int,
    bytes_completed: int,
    current_size: int = 0,
    message: str | None = None,
    item_status: str | None = None,
) -> None:
    if options.progress_callback is None:
        return
    options.progress_callback(
        ExtractionProgress(
            phase=phase,
            current_path=current_path,
            files_completed=files_completed,
            files_total=0 if phase == "scanning" else report.files_matched,
            bytes_completed=bytes_completed,
            bytes_total=0 if phase == "scanning" else report.bytes_planned,
            current_size=current_size,
            message=message,
            item_status=item_status,
        )
    )


def os_walk_safe(source: Path, report: ExtractionReport):
    def on_error(exc: OSError) -> None:
        path = Path(exc.filename) if exc.filename else source
        _record_os_error(report, path, exc)

    yield from os.walk(source, onerror=on_error)


def _preflight_source_access(source: Path) -> None:
    with os.scandir(source) as entries:
        next(entries, None)


def _record_os_error(report: ExtractionReport, path: Path, exc: OSError) -> None:
    if isinstance(exc, PermissionError):
        report.files_protected += 1
        category = _protected_category(path)
        report.protected_categories[category] = report.protected_categories.get(category, 0) + 1
        return
    report.files_failed += 1
    _append_failure_detail(report, f"{path}: {exc}")


def _append_failure_detail(report: ExtractionReport, detail: str) -> None:
    if len(report.failures) < FAILURE_DETAIL_LIMIT:
        report.failures.append(detail)
    else:
        report.failure_details_omitted += 1


def _protected_category(path: Path) -> str:
    text = path.as_posix()
    if "/.Spotlight-V100" in text:
        return "Spotlight metadata"
    if "/.DocumentRevisions-V100" in text:
        return "Document revision metadata"
    if "/Backups.backupdb/" in text and "/." in text:
        return "Time Machine metadata"
    if "/Library/" in text or "/private/" in text:
        return "Protected system data"
    return "Other protected locations"


def _matches_scope(path: Path, scope: str) -> bool:
    if scope == "all":
        return True
    return path.suffix.lower() in SCOPE_EXTENSIONS[scope]


def preview_paths(source: Path, scope: str = "all", include_hidden: bool = True) -> list[tuple[Path, int]]:
    """Return readable matching files as relative paths and byte sizes."""
    source = source.expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"Source does not exist: {source}")
    if not source.is_dir():
        raise NotADirectoryError(f"Source must be a directory: {source}")
    if scope != "all" and scope not in SCOPE_EXTENSIONS:
        raise ValueError(f"Unknown extraction scope: {scope}")

    matches: list[tuple[Path, int]] = []
    report = ExtractionReport(source=source, destination=source, dry_run=True, scope=scope)
    for root, dirs, files in os_walk_safe(source, report):
        root_path = Path(root)
        if not include_hidden:
            dirs[:] = [name for name in dirs if not name.startswith(".")]
            files = [name for name in files if not name.startswith(".")]
        for file_name in files:
            path = root_path / file_name
            if not _matches_scope(path, scope):
                continue
            try:
                matches.append((path.relative_to(source), path.stat().st_size))
            except OSError:
                continue
    return matches


def preview_items(
    source: Path,
    destination: Path,
    scope: str = "all",
    include_hidden: bool = True,
    manifest_path: Path | None = None,
    compressed: bool = False,
) -> list[PreviewItem]:
    events: list[ExtractionProgress] = []
    extract_files(
        ExtractionOptions(
            source=source,
            destination=destination,
            dry_run=True,
            include_hidden=include_hidden,
            scope=scope,
            compress=compressed,
            progress_callback=events.append,
            manifest_path=manifest_path,
        )
    )
    return [
        PreviewItem(
            path=event.current_path,
            size=event.current_size,
            status=event.item_status or "new",
        )
        for event in events
        if event.phase == "preview_item" and event.current_path is not None
    ]


def _archive_path(source: Path, destination: Path) -> Path:
    safe_name = "".join(char if char.isalnum() or char in ("-", "_") else "-" for char in source.name).strip("-")
    return destination / f"{safe_name or 'drive-rescue'}-recovered.zip"


def required_destination_bytes(bytes_planned: int, compressed: bool) -> int:
    if not compressed:
        return bytes_planned
    overhead = max(1024 * 1024, bytes_planned // 100)
    return bytes_planned + overhead


def available_capacity(destination: Path) -> int | None:
    candidate = destination.expanduser()
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    try:
        return shutil.disk_usage(candidate).free
    except OSError:
        return None


def _preflight_destination_access(destination: Path) -> int:
    candidate = destination
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    if not candidate.exists():
        raise FileNotFoundError(f"Destination parent does not exist: {destination}")
    if not candidate.is_dir():
        raise NotADirectoryError(f"Destination parent must be a directory: {candidate}")
    if not os.access(candidate, os.W_OK):
        raise PermissionError(
            "The destination is read-only or not writable. Choose a writable folder or drive."
        )
    return candidate.stat().st_dev
