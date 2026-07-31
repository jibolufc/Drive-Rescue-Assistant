from __future__ import annotations

import json
import platform
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .models import ExtractionReport


def write_report(report: ExtractionReport, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = output_dir / f"drive-rescue-report-{stamp}.json"
    diagnostic_path = output_dir / f"drive-rescue-diagnostic-{stamp}.json"
    report.report_path = path
    report.diagnostic_path = diagnostic_path
    diagnostic_payload = {
        "schema": "drive-rescue-diagnostic-v1",
        "created_at_utc": stamp,
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "operation": {
            "status": report.status,
            "dry_run": report.dry_run,
            "scope": report.scope,
            "compressed": report.compressed,
            "verify_copies": report.verify_copies,
            "resume": report.resume,
            "destination_filesystem": report.destination_filesystem,
            "interruption_reason": report.interruption_reason,
        },
        "counts": {
            "files_seen": report.files_seen,
            "files_matched": report.files_matched,
            "files_filtered": report.files_filtered,
            "files_copied": report.files_copied,
            "files_skipped": report.files_skipped,
            "files_failed": report.files_failed,
            "files_protected": report.files_protected,
            "files_verified": report.files_verified,
            "files_verification_failed": report.files_verification_failed,
            "failure_details_omitted": report.failure_details_omitted,
        },
        "bytes": {
            "planned": report.bytes_planned,
            "copied": report.bytes_copied,
        },
        "protected_categories": report.protected_categories,
        "warning_count": len(report.warnings),
    }
    diagnostic_path.write_text(json.dumps(diagnostic_payload, indent=2), encoding="utf-8")
    payload = asdict(report)
    payload["source"] = str(report.source)
    payload["destination"] = str(report.destination)
    payload["archive_path"] = str(report.archive_path) if report.archive_path else None
    payload["manifest_path"] = str(report.manifest_path) if report.manifest_path else None
    payload["report_path"] = str(path)
    payload["diagnostic_path"] = str(diagnostic_path)
    payload["created_at_utc"] = stamp
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path
