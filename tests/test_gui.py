import unittest
from pathlib import Path

from drive_rescue.core.models import DriveInfo
from drive_rescue.gui import drive_list_label


class DesktopDriveListTests(unittest.TestCase):
    def test_external_mounted_drive_has_a_clear_sidebar_label(self):
        drive = DriveInfo(
            name="USB DRIVE",
            mount_path=Path("/media/tester/USB DRIVE"),
            is_external=True,
            is_removable=True,
        )

        self.assertEqual(
            drive_list_label(drive),
            "External: USB DRIVE  -  /media/tester/USB DRIVE",
        )

    def test_unmounted_drive_is_labelled_as_internal_when_not_removable(self):
        drive = DriveInfo(name="system", mount_path=None, is_external=False, is_removable=False)

        self.assertEqual(drive_list_label(drive), "Internal: system  -  Not mounted")


if __name__ == "__main__":
    unittest.main()
