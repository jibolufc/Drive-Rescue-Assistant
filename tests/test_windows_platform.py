import unittest
from unittest.mock import patch

from drive_rescue.platforms import windows


class WindowsPlatformTests(unittest.TestCase):
    def test_scan_drives_uses_native_volume_metadata_without_starting_a_shell(self):
        with (
            patch("drive_rescue.platforms.windows._logical_drive_roots", return_value=["D:\\"]),
            patch("drive_rescue.platforms.windows._drive_type", return_value=windows.DRIVE_REMOVABLE),
            patch(
                "drive_rescue.platforms.windows._volume_metadata",
                return_value=("Test drive", "exFAT", 1000, 500),
            ),
        ):
            drives = windows.scan_drives()

        self.assertEqual(len(drives), 1)
        self.assertEqual(str(drives[0].mount_path), "D:\\")
        self.assertEqual(drives[0].filesystem, "exFAT")
        self.assertTrue(drives[0].is_removable)

    def test_scan_drives_returns_no_drives_when_windows_apis_are_unavailable(self):
        with patch("drive_rescue.platforms.windows._logical_drive_roots", return_value=[]):
            self.assertEqual(windows.scan_drives(), [])

    def test_filesystem_for_path_uses_native_volume_metadata(self):
        with patch(
            "drive_rescue.platforms.windows._volume_metadata",
            return_value=("DRA", "NTFS", 1000, 500),
        ):
            self.assertEqual(windows.filesystem_for_path("D:\\Recovered"), "NTFS")


if __name__ == "__main__":
    unittest.main()
