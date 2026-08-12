import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from drive_rescue.core.models import DriveInfo
from drive_rescue.gui import choose_directory, drive_list_label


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

    @patch("drive_rescue.gui.subprocess.run")
    @patch("drive_rescue.gui.shutil.which", return_value="/usr/bin/zenity")
    @patch("drive_rescue.gui.platform.system", return_value="Linux")
    def test_linux_directory_chooser_uses_native_picker(
        self,
        _system: object,
        _which: object,
        run: object,
    ):
        run.return_value = CompletedProcess([], 0, "/media/tester/USB DRIVE\n")

        selected = choose_directory("Choose a source drive or folder", parent=object())

        self.assertEqual(selected, "/media/tester/USB DRIVE")
        self.assertIn("zenity", run.call_args.args[0])

    @patch("drive_rescue.gui.filedialog.askdirectory", return_value="/home/tester/Recovered")
    @patch("drive_rescue.gui.shutil.which", return_value=None)
    @patch("drive_rescue.gui.platform.system", return_value="Linux")
    def test_linux_falls_back_to_a_parented_tk_picker_when_native_picker_is_unavailable(
        self,
        _system: object,
        _which: object,
        askdirectory: object,
    ):
        parent = object()

        selected = choose_directory("Choose an extraction destination", parent=parent)

        self.assertEqual(selected, "/home/tester/Recovered")
        self.assertEqual(askdirectory.call_args.kwargs["parent"], parent)


if __name__ == "__main__":
    unittest.main()
