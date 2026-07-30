from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest
from unittest.mock import patch

from drive_rescue.core.extractor import extract_files, preview_items
from drive_rescue.core.models import ExtractionOptions
from synthetic_corpus import create_synthetic_drive_corpus


class SyntheticDriveCorpusTests(unittest.TestCase):
    def test_corpus_preview_exposes_new_and_conflicting_files(self):
        with TemporaryDirectory() as tmp:
            corpus = create_synthetic_drive_corpus(Path(tmp))

            items = preview_items(
                corpus.source,
                corpus.destination,
                include_hidden=False,
                manifest_path=corpus.manifest_path,
            )
            statuses = {item.path: item.status for item in items}

            self.assertEqual(statuses[corpus.conflict_relative_path], "destination_exists")
            self.assertEqual(
                statuses[corpus.malformed_media_relative_path],
                "new",
            )
            self.assertNotIn(Path(".hidden-metadata"), statuses)

    def test_malformed_file_is_copied_byte_for_byte_and_verified(self):
        with TemporaryDirectory() as tmp:
            corpus = create_synthetic_drive_corpus(Path(tmp))
            selected = frozenset({corpus.malformed_media_relative_path})

            report = extract_files(
                ExtractionOptions(
                    source=corpus.source,
                    destination=corpus.destination,
                    selected_paths=selected,
                    verify_copies=True,
                    manifest_path=corpus.manifest_path,
                )
            )

            source_data = (corpus.source / corpus.malformed_media_relative_path).read_bytes()
            recovered_data = (corpus.destination / corpus.malformed_media_relative_path).read_bytes()
            self.assertEqual(recovered_data, source_data)
            self.assertEqual(report.files_verified, 1)

    def test_simulated_unreadable_file_does_not_stop_other_recovery(self):
        with TemporaryDirectory() as tmp:
            corpus = create_synthetic_drive_corpus(Path(tmp))
            readable = Path("Documents/production-notes.txt")
            selected = frozenset({readable, corpus.unreadable_relative_path})
            real_copy = shutil.copy2

            def copy_with_simulated_damage(source_path, destination_path):
                if Path(source_path).name == corpus.unreadable_relative_path.name:
                    raise OSError("simulated unreadable sector")
                return real_copy(source_path, destination_path)

            with patch(
                "drive_rescue.core.extractor.shutil.copy2",
                side_effect=copy_with_simulated_damage,
            ):
                report = extract_files(
                    ExtractionOptions(
                        source=corpus.source,
                        destination=corpus.destination,
                        selected_paths=selected,
                        manifest_path=corpus.manifest_path,
                    )
                )

            self.assertEqual(report.status, "complete_with_errors")
            self.assertEqual(report.files_copied, 1)
            self.assertEqual(report.files_failed, 1)
            self.assertTrue((corpus.destination / readable).is_file())


if __name__ == "__main__":
    unittest.main()
