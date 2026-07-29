from pathlib import Path
import unittest

from drive_rescue.core.compatibility import (
    FAT32_MAX_FILE_BYTES,
    inspect_destination_compatibility,
    normalize_filesystem,
)


class DestinationCompatibilityTests(unittest.TestCase):
    def test_normalizes_common_fat32_names(self):
        self.assertEqual(normalize_filesystem("MSDOS"), "fat32")
        self.assertEqual(normalize_filesystem("vfat"), "fat32")

    def test_fat32_rejects_an_individual_file_over_four_gb(self):
        result = inspect_destination_compatibility(
            Path("/destination"),
            [(Path("/source/film.mov"), Path("film.mov"), FAT32_MAX_FILE_BYTES + 1)],
            compressed=False,
            filesystem="fat32",
        )

        self.assertIsNotNone(result.blocking_reason)
        self.assertIn("larger than 4 GB", result.blocking_reason)

    def test_large_zip_on_fat32_gets_warning(self):
        result = inspect_destination_compatibility(
            Path("/destination"),
            [(Path("/source/film.mov"), Path("film.mov"), FAT32_MAX_FILE_BYTES + 1)],
            compressed=True,
            filesystem="fat32",
        )

        self.assertIsNone(result.blocking_reason)
        self.assertTrue(any("ZIP may exceed" in warning for warning in result.warnings))

    def test_windows_style_filename_gets_warning(self):
        result = inspect_destination_compatibility(
            Path("/destination"),
            [(Path("/source"), Path("scene:final.mov"), 100)],
            compressed=False,
            filesystem="exfat",
        )

        self.assertTrue(any("names" in warning for warning in result.warnings))

    def test_windows_reserved_filename_gets_warning(self):
        result = inspect_destination_compatibility(
            Path("/destination"),
            [(Path("/source"), Path("CON.txt"), 100)],
            compressed=False,
            filesystem="ntfs",
        )

        self.assertTrue(result.warnings)


if __name__ == "__main__":
    unittest.main()
