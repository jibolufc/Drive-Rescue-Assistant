from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import unittest
from unittest.mock import patch

from drive_rescue.core.extractor import (
    DestinationCompatibilityError,
    DestinationDisconnectedError,
    ExtractionCancelled,
    InsufficientSpaceError,
    SourceDisconnectedError,
    _append_failure_detail,
    _record_os_error,
    extract_files,
    preview_items,
    preview_paths,
)
from drive_rescue.core.manifest import RecoveryManifest
from drive_rescue.core.models import ExtractionOptions
from drive_rescue.core.reporter import write_report


class ExtractorTests(unittest.TestCase):
    def test_destination_preflight_rejects_read_only_location(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            destination = Path(tmp) / "destination"
            source.mkdir()

            with patch("drive_rescue.core.extractor.os.access", return_value=False):
                with self.assertRaisesRegex(PermissionError, "read-only or not writable"):
                    extract_files(
                        ExtractionOptions(
                            source=source,
                            destination=destination,
                            dry_run=True,
                        )
                    )

    def test_same_device_transfer_is_reported_as_a_warning(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            destination = Path(tmp) / "destination"
            source.mkdir()

            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    dry_run=True,
                )
            )

            self.assertTrue(any("same storage device" in warning for warning in report.warnings))

    def test_source_permission_preflight_stops_before_scan(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            destination = Path(tmp) / "destination"
            source.mkdir()

            with patch(
                "drive_rescue.core.extractor.os.scandir",
                side_effect=PermissionError(1, "Operation not permitted", str(source)),
            ):
                with self.assertRaises(PermissionError):
                    extract_files(
                        ExtractionOptions(
                            source=source,
                            destination=destination,
                            dry_run=True,
                        )
                    )

            self.assertFalse(destination.exists())

    def test_permission_errors_are_counted_as_protected_not_unreadable(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=Path(tmp) / "destination",
                    dry_run=True,
                )
            )

            protected_path = source / ".Spotlight-V100" / "Store-V2"
            _record_os_error(
                report,
                protected_path,
                PermissionError(13, "Permission denied", str(protected_path)),
            )

            self.assertEqual(report.files_protected, 1)
            self.assertEqual(report.files_failed, 0)
            self.assertEqual(report.protected_categories, {"Spotlight metadata": 1})

    def test_failure_details_are_bounded(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=Path(tmp) / "destination",
                    dry_run=True,
                )
            )

            for index in range(105):
                _append_failure_detail(report, f"failure {index}")

            self.assertEqual(len(report.failures), 100)
            self.assertEqual(report.failure_details_omitted, 5)

    def test_safe_diagnostic_excludes_private_paths_and_hashes(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "private-source-name"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "private-film-name.mov").write_bytes(b"film")
            report = extract_files(
                ExtractionOptions(source=source, destination=destination, verify_copies=True)
            )
            report_path = write_report(report, destination / "Drive Rescue Reports")

            self.assertTrue(report_path.is_file())
            self.assertIsNotNone(report.diagnostic_path)
            diagnostic_text = report.diagnostic_path.read_text(encoding="utf-8")
            diagnostic = json.loads(diagnostic_text)
            self.assertEqual(diagnostic["schema"], "drive-rescue-diagnostic-v1")
            self.assertEqual(diagnostic["counts"]["files_verified"], 1)
            self.assertNotIn(str(source), diagnostic_text)
            self.assertNotIn("private-film-name.mov", diagnostic_text)
            self.assertNotIn("sha256", diagnostic_text.lower())

    def test_preview_marks_matching_manifest_copy_as_already_recovered(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            manifest_path = tmp_path / "reports" / "manifest.json"
            source.mkdir()
            (source / "scene.mov").write_text("scene", encoding="utf-8")

            extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    resume=True,
                    manifest_path=manifest_path,
                )
            )
            events = []
            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    dry_run=True,
                    manifest_path=manifest_path,
                    progress_callback=events.append,
                )
            )

            item = next(event for event in events if event.phase == "preview_item")
            self.assertEqual(item.item_status, "already_recovered")
            self.assertEqual(report.files_already_recovered, 1)
            self.assertEqual(report.files_existing_destination, 0)

    def test_preview_does_not_claim_recovery_without_matching_manifest(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "same.txt").write_text("source", encoding="utf-8")
            (destination / "same.txt").write_text("other!", encoding="utf-8")

            items = preview_items(source, destination)

            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].status, "destination_exists")

    def test_changed_source_is_destination_exists_not_already_recovered(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            manifest_path = tmp_path / "reports" / "manifest.json"
            source.mkdir()
            source_file = source / "notes.txt"
            source_file.write_text("first", encoding="utf-8")
            extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    manifest_path=manifest_path,
                )
            )
            source_file.write_text("changed content", encoding="utf-8")

            items = preview_items(
                source,
                destination,
                manifest_path=manifest_path,
            )

            self.assertEqual(items[0].status, "destination_exists")

    def test_source_disconnect_preserves_manifest_and_resumes_after_reconnect(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            detached_source = tmp_path / "source-detached"
            destination = tmp_path / "destination"
            manifest_path = tmp_path / "reports" / "manifest.json"
            source.mkdir()
            (source / "one.txt").write_text("one", encoding="utf-8")
            (source / "two.txt").write_text("two", encoding="utf-8")
            disconnected = False

            def disconnect_after_first_copy(progress):
                nonlocal disconnected
                if progress.phase == "copying" and progress.files_completed == 1 and not disconnected:
                    source.rename(detached_source)
                    disconnected = True

            with self.assertRaises(SourceDisconnectedError) as context:
                extract_files(
                    ExtractionOptions(
                        source=source,
                        destination=destination,
                        resume=True,
                        manifest_path=manifest_path,
                        progress_callback=disconnect_after_first_copy,
                    )
                )

            self.assertEqual(context.exception.report.status, "source_disconnected")
            self.assertEqual(context.exception.report.files_copied, 1)
            self.assertTrue(manifest_path.is_file())

            detached_source.rename(source)
            resumed = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    resume=True,
                    manifest_path=manifest_path,
                )
            )

            self.assertEqual(resumed.files_resumed, 1)
            self.assertEqual(resumed.files_copied, 1)
            self.assertEqual(
                {path.name for path in destination.glob("*.txt")},
                {"one.txt", "two.txt"},
            )

    def test_destination_disconnect_stops_before_path_can_be_recreated(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            detached_destination = tmp_path / "destination-detached"
            manifest_path = destination / "Drive Rescue Reports" / "manifest.json"
            source.mkdir()
            destination.mkdir()
            (source / "one.txt").write_text("one", encoding="utf-8")
            (source / "two.txt").write_text("two", encoding="utf-8")
            disconnected = False

            def disconnect_after_first_copy(progress):
                nonlocal disconnected
                if progress.phase == "copying" and progress.files_completed == 1 and not disconnected:
                    destination.rename(detached_destination)
                    disconnected = True

            with self.assertRaises(DestinationDisconnectedError) as context:
                extract_files(
                    ExtractionOptions(
                        source=source,
                        destination=destination,
                        resume=True,
                        manifest_path=manifest_path,
                        progress_callback=disconnect_after_first_copy,
                    )
                )

            self.assertEqual(context.exception.report.status, "destination_disconnected")
            self.assertFalse(destination.exists())
            self.assertEqual(len(list(detached_destination.glob("*.txt"))), 1)

            detached_destination.rename(destination)
            resumed = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    resume=True,
                    manifest_path=manifest_path,
                )
            )

            self.assertEqual(resumed.files_resumed, 1)
            self.assertEqual(resumed.files_copied, 1)

    def test_fat32_large_file_is_blocked_before_copy(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            with (source / "film.mov").open("wb") as handle:
                handle.truncate(4 * 1024 * 1024 * 1024)

            with self.assertRaises(DestinationCompatibilityError) as context:
                extract_files(
                    ExtractionOptions(
                        source=source,
                        destination=destination,
                        destination_filesystem="fat32",
                    )
                )

            self.assertIn("larger than 4 GB", str(context.exception))
            self.assertFalse(destination.exists())

    def test_dry_run_counts_files_without_copying(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "hello.txt").write_text("hello", encoding="utf-8")

            report = extract_files(ExtractionOptions(source=source, destination=destination, dry_run=True))

            self.assertEqual(report.files_seen, 1)
            self.assertEqual(report.files_matched, 1)
            self.assertEqual(report.files_copied, 0)
            self.assertEqual(report.bytes_planned, 5)
            self.assertFalse(destination.exists())

    def test_scope_filters_files(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "photo.jpg").write_text("photo", encoding="utf-8")
            (source / "notes.txt").write_text("notes", encoding="utf-8")

            report = extract_files(ExtractionOptions(source=source, destination=destination, dry_run=True, scope="photos"))

            self.assertEqual(report.files_seen, 2)
            self.assertEqual(report.files_matched, 1)
            self.assertEqual(report.files_filtered, 1)
            self.assertEqual(report.bytes_planned, 5)

    def test_compress_writes_zip(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "hello.txt").write_text("hello", encoding="utf-8")

            report = extract_files(ExtractionOptions(source=source, destination=destination, compress=True))

            self.assertEqual(report.files_copied, 1)
            self.assertTrue((destination / "source-recovered.zip").exists())

    def test_selected_paths_only_copy_selected_preview_files(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "keep.txt").write_text("keep", encoding="utf-8")
            (source / "skip.txt").write_text("skip", encoding="utf-8")

            preview = preview_paths(source, scope="documents")
            self.assertEqual({path for path, _size in preview}, {Path("keep.txt"), Path("skip.txt")})

            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    scope="documents",
                    selected_paths=frozenset({Path("keep.txt")}),
                )
            )

            self.assertEqual(report.files_copied, 1)
            self.assertTrue((destination / "keep.txt").exists())
            self.assertFalse((destination / "skip.txt").exists())

    def test_progress_reports_plan_and_completed_files(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "one.txt").write_text("one", encoding="utf-8")
            (source / "two.txt").write_text("two", encoding="utf-8")
            events = []

            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    progress_callback=events.append,
                )
            )

            self.assertEqual(report.status, "complete")
            self.assertEqual(events[0].phase, "scanning")
            self.assertEqual(events[0].files_total, 0)
            planned = next(event for event in events if event.phase == "planned")
            self.assertEqual(planned.files_total, 2)
            self.assertEqual(events[-1].phase, "complete")
            self.assertEqual(events[-1].files_completed, 2)
            self.assertEqual(events[-1].bytes_completed, 6)

    def test_scan_progress_reports_checked_files_before_total_is_known(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "one.txt").write_text("one", encoding="utf-8")
            events = []

            extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    dry_run=True,
                    progress_callback=events.append,
                )
            )

            scanning = [event for event in events if event.phase == "scanning"]
            self.assertGreaterEqual(len(scanning), 2)
            self.assertEqual(scanning[0].files_completed, 0)
            self.assertEqual(scanning[-1].files_completed, 1)
            self.assertEqual(scanning[-1].files_total, 0)

    def test_dry_run_progress_lists_preview_items(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "one.txt").write_text("one", encoding="utf-8")
            events = []

            extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    dry_run=True,
                    progress_callback=events.append,
                )
            )

            preview_items = [event for event in events if event.phase == "preview_item"]
            self.assertEqual(len(preview_items), 1)
            self.assertEqual(preview_items[0].current_path, Path("one.txt"))
            self.assertEqual(preview_items[0].current_size, 3)

    def test_low_space_stops_before_destination_is_created(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "large.bin").write_bytes(b"12345")

            with patch("drive_rescue.core.extractor.available_capacity", return_value=4):
                with self.assertRaises(InsufficientSpaceError):
                    extract_files(ExtractionOptions(source=source, destination=destination))

            self.assertFalse(destination.exists())

    def test_destination_inside_source_is_rejected(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            (source / "keep.txt").write_text("keep", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "outside the source"):
                extract_files(ExtractionOptions(source=source, destination=source / "recovered"))

            self.assertFalse((source / "recovered").exists())

    def test_cancelled_zip_removes_partial_archive(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "one.txt").write_text("one", encoding="utf-8")
            cancel_requested = False

            def progress(event):
                nonlocal cancel_requested
                if event.phase == "copying":
                    cancel_requested = True

            with self.assertRaises(ExtractionCancelled) as context:
                extract_files(
                    ExtractionOptions(
                        source=source,
                        destination=destination,
                        compress=True,
                        progress_callback=progress,
                        cancel_check=lambda: cancel_requested,
                    )
                )

            self.assertEqual(context.exception.report.status, "cancelled")
            self.assertFalse((destination / "source-recovered.zip").exists())
            self.assertFalse((destination / "source-recovered.zip.partial").exists())

    def test_copy_error_is_recorded_without_stopping_other_files(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "bad.txt").write_text("bad", encoding="utf-8")
            (source / "good.txt").write_text("good", encoding="utf-8")
            real_copy = __import__("shutil").copy2

            def copy_with_one_failure(source_path, destination_path):
                if Path(source_path).name == "bad.txt":
                    raise OSError("simulated unreadable file")
                return real_copy(source_path, destination_path)

            with patch("drive_rescue.core.extractor.shutil.copy2", side_effect=copy_with_one_failure):
                report = extract_files(ExtractionOptions(source=source, destination=destination))

            self.assertEqual(report.status, "complete_with_errors")
            self.assertEqual(report.files_copied, 1)
            self.assertEqual(report.files_failed, 1)
            self.assertTrue((destination / "good.txt").exists())
            self.assertFalse((destination / "bad.txt").exists())

    def test_sha256_verification_records_verified_copy(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            payload = b"verified rescue data"
            (source / "keep.bin").write_bytes(payload)

            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    verify_copies=True,
                )
            )

            self.assertEqual(report.files_copied, 1)
            self.assertEqual(report.files_verified, 1)
            self.assertEqual(report.files_verification_failed, 0)
            self.assertEqual(
                report.sha256_by_path,
                {"keep.bin": hashlib.sha256(payload).hexdigest()},
            )
            self.assertEqual((destination / "keep.bin").read_bytes(), payload)
            report_path = write_report(report, destination / "Drive Rescue Reports")
            report_payload = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report_payload["files_verified"], 1)
            self.assertEqual(
                report_payload["sha256_by_path"]["keep.bin"],
                hashlib.sha256(payload).hexdigest(),
            )

    def test_sha256_verification_is_rejected_for_zip_output(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            (source / "keep.txt").write_text("keep", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "folder extraction only"):
                extract_files(
                    ExtractionOptions(
                        source=source,
                        destination=destination,
                        compress=True,
                        verify_copies=True,
                    )
                )

            self.assertFalse(destination.exists())

    def test_manifest_resumes_completed_folder_copies(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            manifest_path = tmp_path / "reports" / "manifest.json"
            source.mkdir()
            (source / "one.txt").write_text("one", encoding="utf-8")
            (source / "two.txt").write_text("two", encoding="utf-8")

            first = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    resume=True,
                    manifest_path=manifest_path,
                )
            )
            second = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    resume=True,
                    manifest_path=manifest_path,
                )
            )

            self.assertEqual(first.files_copied, 2)
            self.assertEqual(second.files_copied, 0)
            self.assertEqual(second.files_resumed, 2)
            self.assertEqual(second.files_skipped, 2)
            manifest = RecoveryManifest.load(manifest_path, source.resolve())
            self.assertEqual(set(manifest.entries), {"one.txt", "two.txt"})

    def test_cancelled_folder_extraction_resumes_from_atomic_manifest(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            manifest_path = tmp_path / "reports" / "manifest.json"
            source.mkdir()
            (source / "one.txt").write_text("one", encoding="utf-8")
            (source / "two.txt").write_text("two", encoding="utf-8")
            cancel_requested = False

            def progress(event):
                nonlocal cancel_requested
                if event.phase == "copying" and event.files_completed == 1:
                    cancel_requested = True

            with self.assertRaises(ExtractionCancelled):
                extract_files(
                    ExtractionOptions(
                        source=source,
                        destination=destination,
                        resume=True,
                        manifest_path=manifest_path,
                        progress_callback=progress,
                        cancel_check=lambda: cancel_requested,
                    )
                )

            resumed = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    resume=True,
                    manifest_path=manifest_path,
                )
            )

            self.assertEqual(resumed.files_resumed, 1)
            self.assertEqual(resumed.files_copied, 1)
            self.assertEqual({path.name for path in destination.glob("*.txt")}, {"one.txt", "two.txt"})

    def test_verified_resume_reports_changed_destination(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            manifest_path = tmp_path / "reports" / "manifest.json"
            source.mkdir()
            (source / "keep.txt").write_text("good", encoding="utf-8")
            options = ExtractionOptions(
                source=source,
                destination=destination,
                verify_copies=True,
                resume=True,
                manifest_path=manifest_path,
            )

            extract_files(options)
            (destination / "keep.txt").write_text("bad!", encoding="utf-8")
            report = extract_files(options)

            self.assertEqual(report.files_resumed, 0)
            self.assertEqual(report.files_verification_failed, 1)
            self.assertEqual(report.files_failed, 0)
            self.assertEqual(report.files_skipped, 1)
            self.assertEqual(report.status, "complete_with_errors")

    def test_conflict_skip_is_safe_default(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "same.txt").write_text("source", encoding="utf-8")
            (destination / "same.txt").write_text("existing", encoding="utf-8")

            report = extract_files(ExtractionOptions(source=source, destination=destination))

            self.assertEqual(report.files_skipped, 1)
            self.assertEqual(report.files_copied, 0)
            self.assertEqual((destination / "same.txt").read_text(encoding="utf-8"), "existing")

    def test_conflict_rename_keeps_both_and_resumes_renamed_copy(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            manifest_path = tmp_path / "reports" / "manifest.json"
            source.mkdir()
            destination.mkdir()
            (source / "same.txt").write_text("source", encoding="utf-8")
            (destination / "same.txt").write_text("existing", encoding="utf-8")
            options = ExtractionOptions(
                source=source,
                destination=destination,
                conflict_policy="rename",
                resume=True,
                manifest_path=manifest_path,
            )

            first = extract_files(options)
            second = extract_files(options)

            self.assertEqual(first.files_renamed, 1)
            self.assertEqual((destination / "same.txt").read_text(encoding="utf-8"), "existing")
            self.assertEqual(
                (destination / "same (Recovered 2).txt").read_text(encoding="utf-8"),
                "source",
            )
            self.assertEqual(second.files_resumed, 1)
            self.assertEqual(second.files_copied, 0)

    def test_conflict_replace_requires_explicit_policy(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "same.txt").write_text("source", encoding="utf-8")
            (destination / "same.txt").write_text("existing", encoding="utf-8")

            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    conflict_policy="replace",
                )
            )

            self.assertEqual(report.files_replaced, 1)
            self.assertEqual(report.files_copied, 1)
            self.assertEqual((destination / "same.txt").read_text(encoding="utf-8"), "source")

    def test_conflict_rename_uses_new_archive_name(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            destination = tmp_path / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "keep.txt").write_text("keep", encoding="utf-8")
            (destination / "source-recovered.zip").write_text("existing", encoding="utf-8")

            report = extract_files(
                ExtractionOptions(
                    source=source,
                    destination=destination,
                    compress=True,
                    conflict_policy="rename",
                )
            )

            self.assertEqual(
                report.archive_path,
                destination.resolve() / "source-recovered (Recovered 2).zip",
            )
            self.assertEqual(report.files_renamed, 1)
            self.assertTrue(report.archive_path.is_file())


if __name__ == "__main__":
    unittest.main()
