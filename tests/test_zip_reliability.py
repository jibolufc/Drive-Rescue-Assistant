import hashlib
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from drive_rescue.core.extractor import ExtractionCancelled, SourceDisconnectedError, extract_files
from drive_rescue.core.models import ExtractionOptions


class ZipReliabilityTests(unittest.TestCase):
    def test_verified_zip_contains_the_original_data(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            destination = Path(tmp) / "destination"
            source.mkdir()
            data = b"a recoverable file"
            (source / "document.txt").write_bytes(data)
            report = extract_files(ExtractionOptions(
                source=source, destination=destination, compress=True,
                verify_copies=True,
            ))
            self.assertEqual(report.files_verified, 1)
            self.assertEqual(report.sha256_by_path["document.txt"], hashlib.sha256(data).hexdigest())
            with zipfile.ZipFile(report.archive_path) as archive:
                self.assertEqual(archive.read("document.txt"), data)

    def test_cancelled_zip_resumes_completed_entries(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            (source / "one.txt").write_text("one")
            (source / "two.txt").write_text("two")
            cancelled = False

            def progress(event):
                nonlocal cancelled
                if event.phase == "copying" and event.files_completed == 1:
                    cancelled = True

            options = dict(source=source, destination=destination, compress=True,
                           verify_copies=True, resume=True, manifest_path=root / "manifest.json")
            with self.assertRaises(ExtractionCancelled):
                extract_files(ExtractionOptions(**options, progress_callback=progress,
                                                cancel_check=lambda: cancelled))
            self.assertTrue((destination / "source-recovered.zip.partial").exists())
            report = extract_files(ExtractionOptions(**options))
            self.assertEqual(report.status, "complete")
            self.assertEqual(report.files_resumed, 1)
            with zipfile.ZipFile(report.archive_path) as archive:
                self.assertEqual(archive.read("one.txt"), b"one")
                self.assertEqual(archive.read("two.txt"), b"two")
                self.assertEqual(len(archive.namelist()), 2)

    def test_untrusted_partial_is_preserved(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "one.txt").write_text("one")
            partial = destination / "source-recovered.zip.partial"
            partial.write_bytes(b"not a zip")
            with self.assertRaisesRegex(ValueError, "kept unchanged"):
                extract_files(ExtractionOptions(source=source, destination=destination,
                              compress=True, resume=True, manifest_path=root / "manifest.json"))
            self.assertEqual(partial.read_bytes(), b"not a zip")

    def test_existing_partial_is_not_deleted_when_resume_disabled(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "one.txt").write_text("one")
            partial = destination / "source-recovered.zip.partial"
            partial.write_bytes(b"previous recovery")
            with self.assertRaises(FileExistsError):
                extract_files(ExtractionOptions(source=source, destination=destination, compress=True))
            self.assertEqual(partial.read_bytes(), b"previous recovery")

    def test_cancel_during_verification_can_resume(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            (source / "one.txt").write_text("one")
            options = dict(source=source, destination=destination, compress=True,
                           verify_copies=True, resume=True, manifest_path=root / "manifest.json")

            def cancel_verification(_archive, _name, _options, report):
                raise ExtractionCancelled(report)

            with patch("drive_rescue.core.extractor._zip_entry_digest", side_effect=cancel_verification):
                with self.assertRaises(ExtractionCancelled):
                    extract_files(ExtractionOptions(**options))
            report = extract_files(ExtractionOptions(**options))
            self.assertEqual(report.files_resumed, 1)
            with zipfile.ZipFile(report.archive_path) as archive:
                self.assertEqual(archive.read("one.txt"), b"one")

    def test_changed_source_does_not_overwrite_partial_zip(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            original = source / "one.txt"
            original.write_text("one")
            options = dict(source=source, destination=destination, compress=True,
                           resume=True, manifest_path=root / "manifest.json")

            def cancel_verification(_archive, _name, _options, report):
                raise ExtractionCancelled(report)

            with patch("drive_rescue.core.extractor._zip_entry_digest", side_effect=cancel_verification):
                with self.assertRaises(ExtractionCancelled):
                    extract_files(ExtractionOptions(**options))
            partial = destination / "source-recovered.zip.partial"
            old_contents = partial.read_bytes()
            original.write_text("changed")
            with self.assertRaisesRegex(ValueError, "changed"):
                extract_files(ExtractionOptions(**options))
            self.assertEqual(partial.read_bytes(), old_contents)

    def test_corrupt_entry_is_not_resumed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            (source / "one.txt").write_text("one")
            options = dict(source=source, destination=destination, compress=True,
                           resume=True, manifest_path=root / "manifest.json")

            def cancel_verification(_archive, _name, _options, report):
                raise ExtractionCancelled(report)

            with patch("drive_rescue.core.extractor._zip_entry_digest", side_effect=cancel_verification):
                with self.assertRaises(ExtractionCancelled):
                    extract_files(ExtractionOptions(**options))
            partial = destination / "source-recovered.zip.partial"
            with zipfile.ZipFile(partial, "w") as archive:
                archive.writestr("one.txt", "bad")
            old_contents = partial.read_bytes()
            with self.assertRaisesRegex(ValueError, "do not match"):
                extract_files(ExtractionOptions(**options))
            self.assertEqual(partial.read_bytes(), old_contents)

    def test_source_disconnect_keeps_resumable_partial(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            (source / "one.txt").write_text("one")
            (source / "two.txt").write_text("two")
            disconnected = False

            def progress(event):
                nonlocal disconnected
                if event.phase == "copying" and event.files_completed == 1:
                    disconnected = True

            def check_drive(_path, _device, report, *, source):
                if source and disconnected:
                    raise SourceDisconnectedError(report)

            options = dict(source=source, destination=destination, compress=True,
                           resume=True, manifest_path=root / "manifest.json")
            with patch("drive_rescue.core.extractor._raise_if_drive_changed", side_effect=check_drive):
                with self.assertRaises(SourceDisconnectedError):
                    extract_files(ExtractionOptions(**options, progress_callback=progress))
            report = extract_files(ExtractionOptions(**options))
            self.assertEqual(report.files_resumed, 1)
            with zipfile.ZipFile(report.archive_path) as archive:
                self.assertEqual(set(archive.namelist()), {"one.txt", "two.txt"})
